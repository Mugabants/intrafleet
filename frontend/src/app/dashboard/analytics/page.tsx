"use client";
import { LineChart, C } from "@/components/ops/charts";
import { BarRow, PageHeader, Panel, SampleBadge, fmtDay, fmtNum } from "@/components/ops/ui";
import { useOps } from "@/lib/ops/useOps";

export default function AnalyticsPage() {
  const ops = useOps();
  const t = ops.trends;
  const labels = t.map((p) => fmtDay(p.date));
  const first = t[0]!;
  const last = t[t.length - 1]!;
  const delta = (a: number, b: number, d = 1) => `${b - a >= 0 ? "+" : "−"}${fmtNum(Math.abs(b - a), d)}`;

  const distance = new Map<string, number>();
  for (const trip of ops.trips.filter((x) => x.status !== "Scheduled")) distance.set(trip.registration, (distance.get(trip.registration) ?? 0) + trip.distanceKm);
  const busiest = [...distance.entries()].sort((a, b) => b[1] - a[1]);
  const drivers = ops.drivers.slice().sort((a, b) => b.safetyScore - a.safetyScore);

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Insight / Analytics"
        title="Trends over 30 days"
        sub={`${fmtDay(first.date)} to ${fmtDay(last.date)}. Dashed lines are targets.`}
        actions={<SampleBadge what="Sample trends" />}
      />

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel eyebrow="Service" title={`On-time ${last.onTime}% (${delta(first.onTime, last.onTime)} pts) · delivery ${last.deliverySuccess}%`}>
          <LineChart
            ariaLabel="On-time arrivals and delivery success, percent per day, with the 92% on-time target"
            labels={labels}
            series={[
              { name: "On time", color: C.blue, values: t.map((p) => p.onTime) },
              { name: "Delivery success", color: C.green, values: t.map((p) => p.deliverySuccess) },
            ]}
            target={{ value: ops.kpis.onTime.target, label: `On-time target ${ops.kpis.onTime.target}%` }}
            format={(v) => `${v.toFixed(0)}%`}
            yMin={80}
            yMax={100}
          />
          <Legend items={[["On time", C.blue], ["Delivery success", C.green]]} />
        </Panel>
        <Panel eyebrow="Asset use" title={`Utilization ${last.utilization}% (${delta(first.utilization, last.utilization)} pts) · availability ${last.availability}%`}>
          <LineChart
            ariaLabel="Fleet utilization and availability, percent per day, with the 75% utilization target"
            labels={labels}
            series={[
              { name: "Utilization", color: C.blue, values: t.map((p) => p.utilization) },
              { name: "Availability", color: C.grey, values: t.map((p) => p.availability) },
            ]}
            target={{ value: ops.kpis.utilization.target, label: `Utilization target ${ops.kpis.utilization.target}%` }}
            format={(v) => `${v.toFixed(0)}%`}
            yMin={50}
            yMax={100}
          />
          <Legend items={[["Utilization", C.blue], ["Availability", C.grey]]} />
        </Panel>
        <Panel eyebrow="Cost" title={`Operating cost $${last.costPerKm.toFixed(2)}/km (${delta(first.costPerKm, last.costPerKm, 2)})`}>
          <LineChart
            ariaLabel="Operating cost per km per day, with target"
            labels={labels}
            series={[{ name: "Cost per km", color: C.blue, values: t.map((p) => p.costPerKm) }]}
            target={{ value: ops.kpis.costPerKm.target, label: `Target $${ops.kpis.costPerKm.target.toFixed(2)}` }}
            format={(v) => `$${v.toFixed(2)}`}
          />
        </Panel>
        <Panel eyebrow="Energy" title={`Idle share ${last.idlePct}% of engine time (${delta(first.idlePct, last.idlePct)} pts)`}>
          <LineChart
            ariaLabel="Share of engine-on time spent idling per day, with target"
            labels={labels}
            series={[{ name: "Idle share", color: C.amber, values: t.map((p) => p.idlePct) }]}
            target={{ value: ops.kpis.idle.target, label: `Target ≤ ${ops.kpis.idle.target}%` }}
            format={(v) => `${v.toFixed(0)}%`}
            yMin={0}
          />
        </Panel>
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel eyebrow="Drivers" title="Safety score ranking" sub="Out of 100. Target 85.">
          <div className="space-y-3">
            {drivers.map((d) => (
              <BarRow key={d.id} label={d.name} value={d.safetyScore} max={100} refValue={85} valueText={String(d.safetyScore)} tone={d.safetyScore >= 85 ? "good" : d.safetyScore >= 80 ? "watch" : "bad"} />
            ))}
          </div>
        </Panel>
        <Panel eyebrow="Vehicles" title="Distance driven today" sub="Trips under way or completed.">
          <div className="space-y-3">
            {busiest.map(([reg, km]) => (
              <BarRow key={reg} label={<span className="tnum">{reg}</span>} value={km} max={busiest[0]?.[1] ?? 1} valueText={`${fmtNum(km)} km`} />
            ))}
            {busiest.length === 0 && <p className="text-[13px] text-ops-muted">No trips under way yet today.</p>}
          </div>
        </Panel>
      </div>
    </div>
  );
}

function Legend({ items }: { items: [string, string][] }) {
  return (
    <ul className="mt-2 flex flex-wrap gap-4 text-[12px] text-ops-ink2">
      {items.map(([l, c]) => (
        <li key={l} className="flex items-center gap-1.5">
          <span className="h-[3px] w-4 rounded" style={{ background: c }} aria-hidden />
          {l}
        </li>
      ))}
    </ul>
  );
}
