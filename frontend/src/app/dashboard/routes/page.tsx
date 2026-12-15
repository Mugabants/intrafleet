"use client";
import { useState } from "react";
import { LineChart, C } from "@/components/ops/charts";
import { KpiStrip, PageHeader, Panel, Pill, SampleBadge, Segmented, Table, Td, fmtDay, fmtTime, type Tone } from "@/components/ops/ui";
import type { Kpi, Trip } from "@/lib/ops/demoOps";
import { useOps } from "@/lib/ops/useOps";

const VIEWS = ["All", "In progress", "On time", "Delayed", "Scheduled"] as const;
type View = (typeof VIEWS)[number];

const LATE_MIN = 10;

function tripState(t: Trip): { label: string; tone: Tone; group: Exclude<View, "All"> } {
  if (t.status === "Scheduled") return { label: "Scheduled", tone: "neutral", group: "Scheduled" };
  if (t.status === "In progress")
    return t.delayMin > LATE_MIN
      ? { label: `In progress · ${t.delayMin} min late`, tone: "bad", group: "Delayed" }
      : { label: "In progress · on time", tone: "info", group: "In progress" };
  return t.delayMin > LATE_MIN
    ? { label: `Arrived ${t.delayMin} min late`, tone: "watch", group: "Delayed" }
    : { label: "Arrived on time", tone: "good", group: "On time" };
}

export default function RoutesPage() {
  const ops = useOps();
  const [view, setView] = useState<View>("All");
  const states = ops.trips.map((t) => ({ t, s: tripState(t) }));
  const count = (g: Exclude<View, "All">) => states.filter((x) => x.s.group === g).length;
  const inProgress = ops.trips.filter((t) => t.status === "In progress");
  const onSchedule = inProgress.filter((t) => t.delayMin <= LATE_MIN).length;
  const late = ops.trips.filter((t) => t.status !== "Scheduled" && t.delayMin > LATE_MIN);
  const avgDelay = late.length ? Math.round(late.reduce((s, t) => s + t.delayMin, 0) / late.length) : 0;

  const kpis: Kpi[] = [
    ops.kpis.onTime,
    { id: "running", label: "In progress on schedule", actual: inProgress.length ? Math.round((onSchedule / inProgress.length) * 1000) / 10 : 100, target: 90, unit: "%", better: "higher", decimals: 1, note: `${onSchedule} of ${inProgress.length} trips under way` },
    ops.kpis.deliverySuccess,
    { id: "avgDelay", label: "Average delay when late", actual: avgDelay, target: 20, unit: "min", better: "lower", note: `${late.length} late trip${late.length === 1 ? "" : "s"} today` },
  ];
  const rows = states.filter((x) => view === "All" || x.s.group === view);
  const tr = ops.trends;

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Dispatch / Routes"
        title="Route control"
        sub={`${ops.trips.length} trips planned today · ${count("In progress")} running on time, ${count("Delayed")} delayed, ${count("Scheduled")} still to leave.`}
        actions={<SampleBadge what="Sample trips" />}
      />
      <KpiStrip kpis={kpis} cols={4} />

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {(["In progress", "On time", "Delayed", "Scheduled"] as const).map((g) => (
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

      <Panel eyebrow="Today's trips" title={view === "All" ? "All trips" : view} actions={<Segmented label="Show trips" value={view} options={VIEWS} onChange={setView} />} flush>
        <Table head={["Trip", "Vehicle", "Driver", "Route", "Departs", "Due", "Status", "Drops"]} minWidth={900}>
          {rows.map(({ t, s }) => (
            <tr key={t.id}>
              <Td mono>{t.id}</Td>
              <Td>
                <span className="tnum font-semibold">{t.registration}</span>
              </Td>
              <Td>{t.driver}</Td>
              <Td>
                <span className="text-ops-ink">{t.from}</span>
                <span className="px-1 text-ops-faint">→</span>
                <span className="text-ops-ink">{t.to}</span>
                <span className="tnum block text-[12px] text-ops-muted">{t.distanceKm} km</span>
              </Td>
              <Td mono>{fmtTime(t.departs)}</Td>
              <Td mono>{fmtTime(t.plannedArrival)}</Td>
              <Td>
                <Pill tone={s.tone}>{s.label}</Pill>
              </Td>
              <Td>
                <span className="tnum">
                  {t.delivered}/{t.stops}
                </span>
                {t.failed > 0 && <span className="ml-1 text-[12px] text-ops-coral">{t.failed} failed</span>}
              </Td>
            </tr>
          ))}
        </Table>
        {rows.length === 0 && <p className="px-4 py-6 text-center text-[13px] text-ops-muted">No trips in this group.</p>}
      </Panel>

      <Panel eyebrow="Last 30 days" title="On-time arrivals against target">
        <LineChart
          ariaLabel="On-time arrival percentage per day for the last 30 days, with the 92% target"
          labels={tr.map((p) => fmtDay(p.date))}
          series={[{ name: "On time", color: C.blue, values: tr.map((p) => p.onTime) }]}
          target={{ value: ops.kpis.onTime.target, label: `Target ${ops.kpis.onTime.target}%` }}
          format={(v) => `${v.toFixed(0)}%`}
          yMin={80}
          yMax={100}
        />
      </Panel>
    </div>
  );
}
