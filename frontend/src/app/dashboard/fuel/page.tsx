"use client";
import { BarChart, LineChart, C } from "@/components/ops/charts";
import { BarRow, KpiStrip, PageHeader, Panel, SampleBadge, Segmented, fmtDay, fmtNum, fmtUsd } from "@/components/ops/ui";
import { FUEL_PRICE_USD, type Kpi } from "@/lib/ops/demoOps";
import { useFuelSummary, useOps } from "@/lib/ops/useOps";
import { useState } from "react";

const RANGES = ["7 days", "14 days", "30 days"] as const;
type Range = (typeof RANGES)[number];

export default function FuelPage() {
  const ops = useOps();
  const purchases = useFuelSummary(30);
  const [range, setRange] = useState<Range>("14 days");
  const n = range === "7 days" ? 7 : range === "14 days" ? 14 : 30;
  const days = ops.fuelDays.slice(-n);
  const today = ops.fuelDays[ops.fuelDays.length - 1]!;
  const avg7 = ops.fuelDays.slice(-8, -1).reduce((s, f) => s + f.litres, 0) / 7;
  const fuelExp = ops.expenses.find((e) => e.category === "Fuel")!;
  const idle = days.reduce((s, f) => s + f.idleHours, 0);
  const idleL = days.reduce((s, f) => s + f.idleLitres, 0);
  const litres = days.reduce((s, f) => s + f.litres, 0);
  const km = days.reduce((s, f) => s + f.km, 0);

  const kpis: Kpi[] = [
    { id: "fuelBudget", label: "Fuel spend vs budget", actual: Math.round((fuelExp.actual / Math.max(fuelExp.budget, 1)) * 1000) / 10, target: 100, unit: "%", better: "lower", decimals: 1, note: `${fmtUsd(fuelExp.actual)} of ${fmtUsd(fuelExp.budget)}, month to date` },
    ops.kpis.costPerKm,
    ops.kpis.idle,
  ];

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Energy / Fuel"
        title="Fuel and energy"
        sub={`Fuel used each day, what the fleet costs to run, and how much fuel burns while vehicles stand idling. Sample costs assume diesel at ${fmtUsd(FUEL_PRICE_USD, 2)} a litre.`}
        actions={
          <>
            <Segmented label="Period" value={range} options={RANGES} onChange={setRange} />
            <SampleBadge what="Sample consumption" />
          </>
        }
      />
      <KpiStrip kpis={kpis} />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Panel eyebrow="Fuel used per day" title={`${fmtNum(today.litres, 0)} L today · 7-day average ${fmtNum(avg7, 0)} L`}>
          <BarChart
            ariaLabel={`Litres of fuel used per day over the last ${n} days`}
            labels={days.map((d) => fmtDay(d.date))}
            values={days.map((d) => d.litres)}
            format={(v) => `${fmtNum(v)} L`}
            target={{ value: Math.round(avg7), label: "7-day avg" }}
          />
        </Panel>
        <Panel eyebrow={`Last ${n} days`} title="Consumption summary">
          <dl className="grid grid-cols-2 gap-4">
            {[
              ["Fuel used", `${fmtNum(litres)} L`],
              ["Distance", `${fmtNum(km)} km`],
              ["Fleet average", `${km ? fmtNum((litres / km) * 100, 1) : "—"} L/100 km`],
              ["Fuel cost", fmtUsd(litres * FUEL_PRICE_USD)],
            ].map(([k, v]) => (
              <div key={k}>
                <dt className="text-[11px] text-ops-muted">{k}</dt>
                <dd className="tnum text-[17px] font-semibold text-ops-ink">{v}</dd>
              </div>
            ))}
          </dl>
        </Panel>
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel eyebrow="Operating cost" title="Cost per km, all expenses">
          <LineChart
            ariaLabel={`Operating cost in US dollars per km per day, with the ${fmtUsd(ops.kpis.costPerKm.target, 2)} target`}
            labels={days.map((d) => fmtDay(d.date))}
            series={[{ name: "Cost per km", color: C.blue, values: ops.trends.slice(-n).map((t) => t.costPerKm) }]}
            target={{ value: ops.kpis.costPerKm.target, label: `Target ${fmtUsd(ops.kpis.costPerKm.target, 2)}` }}
            format={(v) => `$${v.toFixed(2)}`}
          />
        </Panel>
        <Panel eyebrow="Idle exposure" title={`${fmtNum(idle, 1)} idle hours · ${fmtNum(idleL)} L burned standing still`} sub={`About ${fmtUsd(idleL * FUEL_PRICE_USD)} of fuel over ${n} days with engines running and wheels still.`}>
          <LineChart
            ariaLabel="Share of engine-on time spent idling, per day, with the 12% target"
            labels={days.map((d) => fmtDay(d.date))}
            series={[{ name: "Idle share", color: C.amber, values: ops.trends.slice(-n).map((t) => t.idlePct) }]}
            target={{ value: ops.kpis.idle.target, label: `Target ≤ ${ops.kpis.idle.target}%` }}
            format={(v) => `${v.toFixed(0)}%`}
            yMin={0}
          />
        </Panel>
      </div>

      <Panel
        eyebrow="Recorded purchases (real data)"
        title="Fuel bought in the last 30 days"
        sub="From fuel purchases recorded in Intrafleet, not from the sample above. Totals are kept per currency."
      >
        {purchases.isLoading ? (
          <p className="text-[13px] text-ops-muted">Loading…</p>
        ) : !purchases.data || purchases.data.by_currency.length === 0 ? (
          <p className="text-[13px] text-ops-muted">No fuel purchases recorded yet. Once your team records refuels, they show here.</p>
        ) : (
          <div className="space-y-3">
            {purchases.data.by_currency.map((c) => (
              <BarRow
                key={c.currency}
                label={`${c.currency} · ${c.refuels} refuel${c.refuels === 1 ? "" : "s"}`}
                value={c.litres}
                max={Math.max(...purchases.data!.by_currency.map((x) => x.litres))}
                valueText={`${fmtNum(c.litres)} L${c.cost != null ? ` · ${c.currency} ${fmtNum(c.cost, 2)}` : ""}`}
              />
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}
