"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { BarChart } from "@/components/ops/charts";
import { IconPlay } from "@/components/ops/icons";
import { Empty, PageHeader, Panel, Pill, Segmented, Table, Td, fmtDate, fmtDay, fmtTime } from "@/components/ops/ui";
import { ago, kmh } from "@/lib/format";
import { todayIso } from "@/lib/records";
import { FIRST_PERIOD_DAYS, driveTime, km, localDay, useUsage, type Usage } from "@/lib/usage";

const PERIODS = ["Today", "1 week", "2 weeks", "1 month", "All time", "Custom"] as const;
type Period = (typeof PERIODS)[number];
const DAYS: Partial<Record<Period, number>> = { Today: 1, "1 week": FIRST_PERIOD_DAYS, "2 weeks": 14, "1 month": 30 };
const DAY_MS = 86_400_000;
const MAX_BARS = 62;

/** One bar per day, quiet days included; long periods are grouped into weeks. */
function bars(u: Usage) {
  if (!u.start) return { labels: [], values: [], weekly: false };
  const first = localDay(u.start);
  const n = Math.round((localDay(u.end).getTime() - first.getTime()) / DAY_MS) + 1;
  const weekly = n > MAX_BARS;
  const size = weekly ? 7 : 1;
  const values: number[] = new Array(Math.ceil(n / size)).fill(0);
  for (const d of u.days) {
    const i = Math.floor(Math.round((localDay(d.day).getTime() - first.getTime()) / DAY_MS) / size);
    if (i >= 0 && i < values.length) values[i]! += d.distance_km;
  }
  const labels = values.map((_, i) => fmtDay(new Date(first.getFullYear(), first.getMonth(), first.getDate() + i * size)));
  return { labels, values, weekly };
}

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="min-w-0 bg-ops-panel px-4 py-3.5">
      <p className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-ops-muted">{label}</p>
      <p className="tnum mt-1.5 text-[26px] font-semibold leading-none tracking-[-0.02em] text-ops-ink">{value}</p>
      <p className="mt-1.5 truncate text-[12px] text-ops-muted" title={note}>{note || "\u00a0"}</p>
    </div>
  );
}

const when = (iso: string | null) => (iso ? `${fmtDay(new Date(iso))}, ${fmtTime(new Date(iso))}` : "");

function TopSpeed({ speed, at }: { speed: number | null; at: string | null }) {
  return (
    <>
      <span className="tnum block font-semibold text-ops-ink">{kmh(speed)}</span>
      {at && <span className="block text-[12px] text-ops-muted">{when(at)}</span>}
    </>
  );
}

export default function UsagePage() {
  const [period, setPeriod] = useState<Period>("1 week");
  const [from, setFrom] = useState(() => todayIso().slice(0, 8) + "01");
  const [to, setTo] = useState(todayIso);
  const badDates = period === "Custom" && (!from || !to || from > to);
  const query = period === "All time" ? "" : period === "Custom" ? `?start=${from}&end=${to}` : `?days=${DAYS[period]}`;
  const usage = useUsage(query, !badDates);
  const u = usage.data;

  const chart = useMemo(() => (u ? bars(u) : null), [u]);
  const vehicles = useMemo(() => [...(u?.vehicles ?? [])].sort((a, b) => b.distance_km - a.distance_km), [u]);
  const drivers = useMemo(() => [...(u?.drivers ?? [])].sort((a, b) => b.distance_km - a.distance_km), [u]);
  const fastest = vehicles.reduce<(typeof vehicles)[number] | null>((m, v) => ((v.top_speed_kmh ?? -1) > (m?.top_speed_kmh ?? -1) ? v : m), null);
  const seconds = vehicles.reduce((s, v) => s + v.moving_seconds, 0);
  const tracked = vehicles.some((v) => v.has_tracker);
  const range = !u?.start ? "" : u.start === u.end ? fmtDate(localDay(u.end)) : `${fmtDate(localDay(u.start))} to ${fmtDate(localDay(u.end))}`;
  const dateInput = "h-9 rounded-md border border-ops-line bg-ops-panel px-2.5 text-[13px] text-ops-ink";

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Tracking / Distance and speed"
        title="Distance and speed"
        sub="How far each vehicle went and how fast it was driven, from the trackers' recorded positions. It can differ from the odometer by a few percent."
      />
      <div className="flex flex-wrap items-center gap-3">
        <div className="max-w-full overflow-x-auto">
          <Segmented label="Period" value={period} options={PERIODS} onChange={setPeriod} />
        </div>
        {period === "Custom" && (
          <div className="flex flex-wrap items-center gap-2 text-[13px] text-ops-muted">
            <input type="date" aria-label="From" value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} className={dateInput} />
            to
            <input type="date" aria-label="To" value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} className={dateInput} />
          </div>
        )}
        <p className="text-[12.5px] text-ops-muted" role="status">
          {badDates ? "Pick a start date that is not after the end date." : usage.isPlaceholderData ? "Loading…" : `${range}${u?.updated_at ? ` · updated ${ago(u.updated_at)}` : ""}`}
        </p>
      </div>

      {usage.error && !u ? (
        <Panel><p role="alert" className="px-4 py-6 text-center text-[13px] text-ops-coral">{(usage.error as Error).message}</p></Panel>
      ) : !u || !chart ? (
        <Empty>Loading distances…</Empty>
      ) : (
        <div className={`space-y-5 transition-opacity ${usage.isPlaceholderData ? "opacity-60" : ""}`}>
          {tracked && !u.updated_at && (
            <p role="status" className="rounded-md border border-ops-blue/30 bg-ops-bluesoft px-3 py-2 text-[13px] text-ops-ink">
              Working through the recorded history. The first figures appear within a few minutes.
            </p>
          )}
          <div className="grid gap-px overflow-hidden rounded-lg border border-ops-line bg-ops-line sm:grid-cols-3">
            <Stat label="Distance travelled" value={km(u.distance_km)} note={`${vehicles.filter((v) => v.distance_km > 0).length} of ${vehicles.length} vehicles driven`} />
            <Stat label="Time driving" value={driveTime(seconds)} note="While moving, all vehicles together" />
            <Stat label="Highest speed" value={kmh(fastest?.top_speed_kmh ?? null)} note={fastest?.top_speed_at ? `${fastest.registration}, ${when(fastest.top_speed_at)}` : undefined} />
          </div>

          {chart.values.length > 1 && (
            <Panel eyebrow="All vehicles" title={chart.weekly ? "Distance per week" : "Distance per day"}>
              {u.distance_km > 0 ? (
                <BarChart labels={chart.labels} values={chart.values} format={(v) => `${v.toLocaleString("en-US", { maximumFractionDigits: v < 10 ? 1 : 0 })} km`} highlightLast={false} ariaLabel={`Kilometres travelled per ${chart.weekly ? "week" : "day"}, ${range}`} />
              ) : (
                <Empty>No driving recorded in this period.</Empty>
              )}
            </Panel>
          )}

          <Panel eyebrow="Vehicles" title="Distance and max speed by vehicle" flush>
            {vehicles.length === 0 ? (
              <Empty>No vehicles yet.</Empty>
            ) : (
              <Table head={["Vehicle", "Distance", "Max speed", "Average speed", "Time driving", ""]} minWidth={720}>
                {vehicles.map((v) => (
                  <tr key={v.vehicle_id}>
                    <Td>
                      <span className="tnum block font-semibold text-ops-ink">{v.registration}</span>
                      <span className="block text-[12px] text-ops-muted">{v.name}</span>
                    </Td>
                    <Td><span className="tnum font-semibold text-ops-ink">{km(v.distance_km)}</span></Td>
                    <Td><TopSpeed speed={v.top_speed_kmh} at={v.top_speed_at} /></Td>
                    <Td className="tnum">{kmh(v.average_speed_kmh)}</Td>
                    <Td className="tnum">{v.moving_seconds ? driveTime(v.moving_seconds) : "—"}</Td>
                    <Td className="text-right">
                      {v.removed ? (
                        <Pill>Removed</Pill>
                      ) : !v.has_tracker ? (
                        <Pill>No tracker</Pill>
                      ) : (
                        <Link href={`/dashboard/replay?v=${v.vehicle_id}`} className="inline-flex min-h-[32px] items-center gap-1.5 rounded-md px-2 text-[12.5px] font-semibold text-ops-blue hover:bg-ops-bluesoft">
                          <IconPlay size={14} /> Last drive
                        </Link>
                      )}
                    </Td>
                  </tr>
                ))}
              </Table>
            )}
          </Panel>

          <Panel
            eyebrow="Drivers"
            title="Average speed by driver"
            sub={`Average while the vehicle was moving; stops are left out. Driving counts for whoever was assigned to the vehicle at the time.${u.unassigned_km >= 0.1 ? ` ${km(u.unassigned_km)} was driven with no driver assigned.` : ""}`}
            flush
          >
            {drivers.length === 0 ? (
              <Empty>
                No drivers recorded yet.{" "}
                <Link href="/dashboard/records?tab=drivers" className="font-semibold text-ops-blue hover:underline">Add your drivers</Link> and assign them to vehicles to see their speeds.
              </Empty>
            ) : (
              <Table head={["Driver", "Average speed", "Max speed", "Distance", "Time driving"]} minWidth={640}>
                {drivers.map((d) => (
                  <tr key={d.driver_id}>
                    <Td>
                      <span className="font-semibold text-ops-ink">{d.name}</span> {d.removed && <Pill>Removed</Pill>}
                    </Td>
                    <Td><span className="tnum font-semibold text-ops-ink">{kmh(d.average_speed_kmh)}</span></Td>
                    <Td><TopSpeed speed={d.top_speed_kmh} at={d.top_speed_at} /></Td>
                    <Td className="tnum">{km(d.distance_km)}</Td>
                    <Td className="tnum">{d.moving_seconds ? driveTime(d.moving_seconds) : "—"}</Td>
                  </tr>
                ))}
              </Table>
            )}
          </Panel>
        </div>
      )}
    </div>
  );
}
