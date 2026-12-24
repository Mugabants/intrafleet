"use client";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import ReplayMap from "@/components/ReplayMap";
import { IconChevron, IconPause, IconPlay } from "@/components/ops/icons";
import { Segmented, fmtDate, fmtTime } from "@/components/ops/ui";
import { kmh } from "@/lib/format";
import { useOpsTheme } from "@/lib/ops/theme";
import { todayIso, useVehicles } from "@/lib/records";
import { driveTime, km, localDay, useReplay, type ReplayPoint } from "@/lib/usage";

const SPEEDS = ["10×", "30×", "60×", "120×"] as const;
type Speed = (typeof SPEEDS)[number];
const MAX_WAIT_S = 60; // longer pauses (parked between drives, no signal) are skipped
const NO_POINTS: ReplayPoint[] = [];
const time = (unix: number) => new Date(unix * 1000).toLocaleTimeString("en-GB");

/** Seconds into the playback at which each point is reached. */
function timeline(points: ReplayPoint[]) {
  const out = [0];
  for (let i = 1; i < points.length; i++) out.push(out[i - 1]! + Math.min(points[i]![3] - points[i - 1]![3], MAX_WAIT_S));
  return out;
}

/** The last point reached by `clock`. */
function indexAt(offsets: number[], clock: number) {
  let lo = 0;
  let hi = offsets.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (offsets[mid]! <= clock) lo = mid;
    else hi = mid - 1;
  }
  return lo;
}

/** Map and controls for one path. Given a new key for each path, so playback starts afresh. */
function Player({ label, points, busy, message }: { label: string; points: ReplayPoint[]; busy: boolean; message: string | null }) {
  const theme = useOpsTheme();
  const [clock, setClock] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<Speed>("30×");
  const [follow, setFollow] = useState(false);
  const offsets = useMemo(() => timeline(points), [points]);
  const total = offsets[offsets.length - 1]!;
  const rate = parseInt(speed, 10);

  const shown = useRef(points);
  useEffect(() => {
    if (shown.current === points) return;
    shown.current = points;
    setClock(0);
    setPlaying(false);
  }, [points]);

  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const step = Math.min((now - last) / 1000, 1) * rate; // back from another tab: carry on, don't leap ahead
      last = now;
      setClock((c) => Math.min(total, c + step));
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, rate, total]);
  useEffect(() => {
    if (playing && clock >= total) setPlaying(false);
  }, [playing, clock, total]);

  const has = points.length > 1;
  const i = indexAt(offsets, clock);
  const a = points[i];
  const b = points[i + 1];
  const span = b ? offsets[i + 1]! - offsets[i]! : 0;
  const f = a && b && span > 0 ? Math.min(1, (clock - offsets[i]!) / span) : 0;
  const at: [number, number] | null = !has || !a ? null : b ? [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f] : [a[0], a[1]];
  // the clock jumps over a long wait instead of racing through it
  const unix = !a ? 0 : b && b[3] - a[3] <= MAX_WAIT_S ? a[3] + (b[3] - a[3]) * f : a[3];

  function toggle() {
    if (!playing && clock >= total) setClock(0);
    setPlaying(!playing);
  }

  return (
    <>
      <div className="relative min-h-0 flex-1">
        <ReplayMap
          key={theme}
          theme={theme}
          accent={theme === "dark" ? "#7fa1ff" : "#2450c8"}
          className="h-full w-full"
          label={label}
          points={points}
          index={i}
          at={at}
          course={a?.[4] ?? 0}
          moving={(a?.[2] ?? 0) > 0}
          follow={follow}
        />
        {(busy || message) && (
          <div className="pointer-events-none absolute inset-x-0 top-3 flex justify-center px-3">
            <p role="status" className="rounded-md border border-ops-line bg-ops-panel px-3 py-2 text-[13px] text-ops-ink shadow-float">
              {busy ? "Loading the recorded path…" : message}
            </p>
          </div>
        )}
      </div>
      <div className="shrink-0 space-y-2 border-t border-ops-line bg-ops-panel px-4 py-3">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={toggle}
            disabled={!has}
            aria-label={playing ? "Pause" : "Play"}
            className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-ops-blue text-ops-onblue hover:bg-ops-blue2 disabled:opacity-40"
          >
            {playing ? <IconPause size={18} /> : <IconPlay size={18} />}
          </button>
          <input
            type="range"
            min={0}
            max={Math.max(1, Math.round(total))}
            step={1}
            value={Math.round(clock)}
            disabled={!has}
            onChange={(e) => setClock(Math.min(total, Number(e.target.value)))}
            aria-label="Position in the replay"
            aria-valuetext={has ? `${time(unix)}, ${kmh(a?.[2] ?? null)}` : undefined}
            className="h-9 min-w-0 flex-1 accent-ops-blue"
          />
        </div>
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <p className="tnum font-mono text-[13px] text-ops-ink">
            {has ? time(unix) : "--:--:--"} <span className="ml-3 font-semibold">{has ? kmh(a?.[2] ?? null) : "—"}</span>
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex cursor-pointer items-center gap-2 text-[12.5px] text-ops-muted">
              <input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} className="h-4 w-4 accent-ops-blue" />
              Follow vehicle
            </label>
            <Segmented label="Playback speed" value={speed} options={SPEEDS} onChange={setSpeed} />
          </div>
        </div>
      </div>
    </>
  );
}

function ReplayView() {
  const router = useRouter();
  const params = useSearchParams();
  const all = useVehicles();
  const vehicles = useMemo(() => (all.data ?? []).filter((v) => v.traccar_device_id != null), [all.data]);
  const wanted = params?.get("v");
  const vehicleId = wanted && vehicles.some((v) => v.id === wanted) ? wanted : vehicles[0]?.id ?? null;
  const day = params?.get("d") ?? null;
  const replay = useReplay(vehicleId, day);
  const r = replay.data;
  const [picked, setPicked] = useState<number | "all" | null>(null); // null = the last drive

  const go = (v: string, d: string | null) => {
    setPicked(null);
    router.replace(`/dashboard/replay?v=${v}${d ? `&d=${d}` : ""}`, { scroll: false });
  };
  const drives = r?.drives ?? [];
  const current = picked === "all" ? "all" : drives.length ? Math.min(picked ?? drives.length - 1, drives.length - 1) : null;
  const points = useMemo(() => {
    const list = r?.drives ?? [];
    return current === null || !list.length ? NO_POINTS : current === "all" ? list.flatMap((d) => d.points) : list[current]?.points ?? NO_POINTS;
  }, [r, current]);

  const shownDay = day ?? r?.day ?? null;
  const before = r && shownDay ? [...r.driven_days].reverse().find((d) => d < shownDay) : undefined;
  const after = r && shownDay ? r.driven_days.find((d) => d > shownDay) : undefined;
  const label = vehicles.find((v) => v.id === vehicleId)?.registration ?? "";
  const message = all.isLoading
    ? null
    : all.error || replay.error
      ? ((all.error ?? replay.error) as Error).message
      : !vehicleId
        ? "No vehicle has a tracker yet, so there is nothing to replay."
        : r && !drives.length
          ? `No driving recorded on ${fmtDate(localDay(r.day))}.`
          : null;
  const arrow = "grid h-9 w-9 shrink-0 place-items-center rounded-md border border-ops-line text-ops-ink2 hover:bg-ops-canvas disabled:opacity-35";
  const field = "h-9 w-full min-w-0 rounded-md border border-ops-line bg-ops-panel px-2.5 text-[13.5px] text-ops-ink";
  const row = (on: boolean) => `w-full px-4 py-2.5 text-left ${on ? "bg-ops-bluesoft/60 shadow-[inset_3px_0_0_rgb(var(--ops-blue))]" : "hover:bg-ops-canvas"}`;

  return (
    <div className="flex flex-col lg:h-[calc(100dvh-3.5rem)] lg:flex-row">
      <section aria-label="Replay" className="order-1 flex h-[68dvh] min-h-[380px] flex-col lg:order-2 lg:h-auto lg:min-h-0 lg:flex-1">
        <Player label={label} points={points} busy={all.isLoading || replay.isLoading} message={message} />
      </section>
      <aside className="order-2 flex min-h-0 flex-col border-ops-line bg-ops-panel lg:order-1 lg:w-80 lg:flex-none lg:border-r">
        <div className="space-y-3 border-b border-ops-line p-4">
          <h1 className="text-[14px] font-semibold text-ops-ink">Replay a drive</h1>
          <select aria-label="Vehicle" value={vehicleId ?? ""} onChange={(e) => go(e.target.value, null)} disabled={!vehicles.length} className={field}>
            {!vehicles.length && <option value="">No tracked vehicles</option>}
            {vehicles.map((v) => (
              <option key={v.id} value={v.id}>{v.registration}{v.name ? ` · ${v.name}` : ""}</option>
            ))}
          </select>
          <div className="flex items-center gap-2">
            <button type="button" className={arrow} disabled={!before || !vehicleId} onClick={() => go(vehicleId!, before!)} aria-label="Previous day driven" title="Previous day driven">
              <IconChevron size={16} className="rotate-180" />
            </button>
            <input type="date" aria-label="Day" value={shownDay ?? ""} max={todayIso()} disabled={!vehicleId} onChange={(e) => vehicleId && e.target.value && go(vehicleId, e.target.value)} className={field} />
            <button type="button" className={arrow} disabled={!after || !vehicleId} onClick={() => go(vehicleId!, after!)} aria-label="Next day driven" title="Next day driven">
              <IconChevron size={16} />
            </button>
          </div>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">
          {drives.length > 0 && (
            <ul className="divide-y divide-ops-soft">
              {drives.length > 1 && (
                <li>
                  <button type="button" aria-current={current === "all"} onClick={() => setPicked("all")} className={row(current === "all")}>
                    <span className="flex items-baseline justify-between gap-3">
                      <span className="text-[13.5px] font-semibold text-ops-ink">Whole day</span>
                      <span className="tnum text-[13px] font-semibold text-ops-ink">{km(drives.reduce((s, d) => s + d.distance_km, 0))}</span>
                    </span>
                    <span className="block text-[12px] text-ops-muted">{drives.length} drives</span>
                  </button>
                </li>
              )}
              {drives.map((d, n) => (
                <li key={d.start}>
                  <button type="button" aria-current={current === n} onClick={() => setPicked(n)} className={row(current === n)}>
                    <span className="flex items-baseline justify-between gap-3">
                      <span className="tnum text-[13.5px] font-semibold text-ops-ink">{fmtTime(new Date(d.start))} – {fmtTime(new Date(d.end))}</span>
                      <span className="tnum text-[13px] font-semibold text-ops-ink">{km(d.distance_km)}</span>
                    </span>
                    <span className="tnum block text-[12px] text-ops-muted">
                      {driveTime((new Date(d.end).getTime() - new Date(d.start).getTime()) / 1000)} · max {kmh(d.top_speed_kmh)} · average {kmh(d.average_speed_kmh)}
                    </span>
                  </button>
                </li>
              )).reverse()}
            </ul>
          )}
        </div>
      </aside>
    </div>
  );
}

export default function ReplayPage() {
  return (
    <Suspense>
      <ReplayView />
    </Suspense>
  );
}
