"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { LineChart, C } from "@/components/ops/charts";
import { FinishSheet, TripActions, TripSheet, fmtWhen } from "@/components/records/TripsTab";
import { Button, Empty, KpiStrip, PageHeader, Panel, Pill, Segmented, Table, Td, fmtDay, fmtTime } from "@/components/ops/ui";
import type { Kpi } from "@/lib/ops/demoOps";
import { LATE_MIN, dayKey, deliveryRate, onTimeRate, startOfDay, tripView, type TripGroup } from "@/lib/ops/trips";
import { useCanEdit, useTrips, type TripRec } from "@/lib/records";

const DAY = 86_400_000;
const DAYS = ["Yesterday", "Today", "Tomorrow", "Next 7 days"] as const;
type Day = (typeof DAYS)[number];
const VIEWS = ["All", "In progress", "On time", "Delayed", "Scheduled", "Cancelled"] as const;
type View = (typeof VIEWS)[number];
const CARDS: Exclude<TripGroup, "Cancelled">[] = ["In progress", "On time", "Delayed", "Scheduled"];
const ON_TIME_TARGET = 92;
const DELIVERY_TARGET = 98;

function range(day: Day): [Date, Date] {
  const today = startOfDay();
  if (day === "Yesterday") return [new Date(today.getTime() - DAY), today];
  if (day === "Tomorrow") return [new Date(today.getTime() + DAY), new Date(today.getTime() + 2 * DAY)];
  if (day === "Next 7 days") return [today, new Date(today.getTime() + 7 * DAY)];
  return [today, new Date(today.getTime() + DAY)];
}

export default function RoutesPage() {
  const trips = useTrips();
  const canEdit = useCanEdit();
  const [day, setDay] = useState<Day>("Today");
  const [view, setView] = useState<View>("All");
  const [editing, setEditing] = useState<TripRec | "new" | null>(null);
  const [finishing, setFinishing] = useState<TripRec | null>(null);
  const all = useMemo(() => trips.data ?? [], [trips.data]);

  const [from, to] = range(day);
  // A trip still under way from an earlier day stays on today's board until it arrives.
  const inDay = all.filter((t) => {
    const dep = new Date(t.planned_departure);
    return (dep >= from && dep < to) || (day === "Today" && t.status === "in_progress" && dep < from);
  });
  const states = inDay.map((t) => ({ t, s: tripView(t) })).sort((a, b) => a.t.planned_departure.localeCompare(b.t.planned_departure));
  const count = (g: TripGroup) => states.filter((x) => x.s.group === g).length;
  const rows = states.filter((x) => view === "All" || x.s.group === view);

  const running = inDay.filter((t) => t.status === "in_progress");
  const runningOk = running.filter((t) => tripView(t).group === "In progress").length;
  const ot = onTimeRate(inDay);
  const dr = deliveryRate(inDay);
  const lateOnes = states.filter((x) => x.s.group === "Delayed" && x.t.status !== "scheduled");
  const avgDelay = lateOnes.length ? Math.round(lateOnes.reduce((s, x) => s + x.s.delayMin, 0) / lateOnes.length) : 0;
  const scope = day === "Next 7 days" ? "in the next 7 days" : day.toLowerCase();

  const kpis: Kpi[] = [
    { id: "ontime", label: "On-time arrivals", actual: ot.pct ?? 0, target: ON_TIME_TARGET, unit: "%", better: "higher", decimals: 1, note: ot.done ? `${ot.onTime} of ${ot.done} arrived within ${LATE_MIN} min of plan` : `No trips finished ${scope}` },
    { id: "running", label: "Under way on schedule", actual: running.length ? Math.round((runningOk / running.length) * 1000) / 10 : 100, target: 90, unit: "%", better: "higher", decimals: 1, note: `${runningOk} of ${running.length} trips under way` },
    { id: "delivery", label: "Delivery success", actual: dr.pct ?? 0, target: DELIVERY_TARGET, unit: "%", better: "higher", decimals: 1, note: dr.pct == null ? "No drops recorded yet" : `${dr.delivered} delivered, ${dr.failed} failed` },
    { id: "delay", label: "Average delay when late", actual: avgDelay, target: 20, unit: "min", better: "lower", note: `${lateOnes.length} late trip${lateOnes.length === 1 ? "" : "s"}` },
  ];

  // daily on-time rate over the last 30 days, only for days with finished trips
  const trend = useMemo(() => {
    const today = startOfDay();
    const out: { date: Date; pct: number }[] = [];
    for (let i = 29; i >= 0; i--) {
      const d = new Date(today.getTime() - i * DAY);
      const k = dayKey(d);
      const r = onTimeRate(all.filter((t) => t.actual_arrival && dayKey(new Date(t.actual_arrival)) === k));
      if (r.pct != null) out.push({ date: d, pct: r.pct });
    }
    return out;
  }, [all]);

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Dispatch / Routes"
        title="Route control"
        sub={trips.isLoading ? "Loading trips…" : `${inDay.length} trip${inDay.length === 1 ? "" : "s"} ${scope} · ${count("In progress")} under way on time, ${count("Delayed")} delayed, ${count("Scheduled")} still to leave.`}
        actions={
          <>
            <Segmented label="Day" value={day} options={DAYS} onChange={setDay} />
            {canEdit && (
              <Button variant="primary" onClick={() => setEditing("new")}>
                Plan trip
              </Button>
            )}
          </>
        }
      />
      <KpiStrip kpis={kpis} cols={4} />

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {CARDS.map((g) => (
          <button
            key={g}
            type="button"
            onClick={() => setView(view === g ? "All" : g)}
            aria-pressed={view === g}
            className={`rounded-lg border bg-ops-panel px-4 py-3 text-left transition-colors ${view === g ? "border-ops-blue ring-1 ring-ops-blue" : "border-ops-line hover:border-ops-strong"}`}
          >
            <p className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-ops-muted">{g}</p>
            <p className={`tnum mt-1 text-[24px] font-semibold ${g === "Delayed" ? "text-ops-coral" : g === "On time" ? "text-ops-green" : g === "In progress" ? "text-ops-blue" : "text-ops-ink"}`}>{count(g)}</p>
          </button>
        ))}
      </div>

      <Panel eyebrow={`Trips ${scope}`} title={view === "All" ? "All trips" : view} actions={<Segmented label="Show trips" value={view} options={VIEWS} onChange={setView} />} flush>
        {rows.length === 0 ? (
          <Empty>
            {trips.isLoading ? "Loading trips…" : inDay.length === 0 ? (
              <>
                No trips {scope}.{" "}
                {canEdit && (
                  <button type="button" className="font-semibold text-ops-blue hover:underline" onClick={() => setEditing("new")}>
                    Plan one
                  </button>
                )}
              </>
            ) : (
              "No trips in this group."
            )}
          </Empty>
        ) : (
          <Table head={["Vehicle", "Driver", "Route", "Departs", "Due", "Status", "Drops", ""]} minWidth={1040}>
            {rows.map(({ t, s }) => (
              <tr key={t.id}>
                <Td>
                  <span className="tnum font-semibold">{t.registration}</span>
                  {t.reference && <span className="block text-[12px] text-ops-muted">{t.reference}</span>}
                </Td>
                <Td>{t.driver_name ?? <span className="text-ops-faint">—</span>}</Td>
                <Td wrap>
                  <span className="text-ops-ink">{t.origin}</span>
                  <span className="px-1 text-ops-faint">→</span>
                  <span className="text-ops-ink">{t.destination}</span>
                  {(t.distance_km ?? t.planned_distance_km) != null && (
                    <span className="tnum block text-[12px] text-ops-muted">
                      {(t.distance_km ?? t.planned_distance_km)!.toLocaleString("en-US")} km{t.distance_km == null ? " planned" : ""}
                    </span>
                  )}
                </Td>
                <Td mono>
                  {day === "Today" || day === "Yesterday" || day === "Tomorrow" ? fmtTime(new Date(t.planned_departure)) : fmtWhen(t.planned_departure)}
                  {t.actual_departure && <span className="block text-[11.5px] text-ops-muted">left {fmtTime(new Date(t.actual_departure))}</span>}
                </Td>
                <Td mono>
                  {fmtTime(new Date(t.planned_arrival))}
                  {t.actual_arrival && <span className="block text-[11.5px] text-ops-muted">in {fmtTime(new Date(t.actual_arrival))}</span>}
                </Td>
                <Td>
                  <Pill tone={s.tone}>{s.label}</Pill>
                </Td>
                <Td>
                  {t.stops ? (
                    <>
                      <span className="tnum">
                        {t.delivered ?? "–"}/{t.stops}
                      </span>
                      {(t.failed ?? 0) > 0 && <span className="ml-1 text-[12px] text-ops-coral">{t.failed} failed</span>}
                    </>
                  ) : (
                    <span className="text-ops-faint">—</span>
                  )}
                </Td>
                <Td className="text-right">{canEdit && <TripActions trip={t} onEdit={() => setEditing(t)} onFinish={() => setFinishing(t)} />}</Td>
              </tr>
            ))}
          </Table>
        )}
      </Panel>

      <Panel
        eyebrow="Last 30 days"
        title="On-time arrivals against target"
        sub={`A trip is on time when it arrives within ${LATE_MIN} minutes of its planned arrival. Days without finished trips are left out.`}
        actions={
          <Link href="/dashboard/records?tab=trips" className="text-[12.5px] font-semibold text-ops-blue hover:text-ops-blue2">
            All trips
          </Link>
        }
      >
        {trend.length < 2 ? (
          <Empty>Needs finished trips on at least two days.</Empty>
        ) : (
          <LineChart
            ariaLabel={`On-time arrival percentage per day with finished trips, last 30 days, with the ${ON_TIME_TARGET}% target`}
            labels={trend.map((p) => fmtDay(p.date))}
            series={[{ name: "On time", color: C.blue, values: trend.map((p) => p.pct) }]}
            target={{ value: ON_TIME_TARGET, label: `Target ${ON_TIME_TARGET}%` }}
            format={(v) => `${v.toFixed(0)}%`}
            yMin={Math.min(50, ...trend.map((p) => Math.floor(p.pct / 10) * 10))}
            yMax={100}
          />
        )}
      </Panel>

      {editing && <TripSheet key={editing === "new" ? "new" : editing.id} editing={editing} onClose={() => setEditing(null)} />}
      {finishing && <FinishSheet key={finishing.id} trip={finishing} onClose={() => setFinishing(null)} />}
    </div>
  );
}

