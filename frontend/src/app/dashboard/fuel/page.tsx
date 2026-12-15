"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { BarChart, C, LineChart } from "@/components/ops/charts";
import { Empty, KpiStrip, PageHeader, Panel, Pill, SampleBadge, Segmented, Table, Td, fmtDay, fmtNum } from "@/components/ops/ui";
import type { Kpi } from "@/lib/ops/demoOps";
import { fuelEfficiency, useFleetRecords } from "@/lib/ops/fleetRecords";
import { useOps } from "@/lib/ops/useOps";
import { money } from "@/lib/records";

const RANGES = ["7 days", "14 days", "30 days", "90 days"] as const;
type Range = (typeof RANGES)[number];
const DAY = 86_400_000;

const dayKey = (d: Date) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;

export default function FuelPage() {
  const rec = useFleetRecords();
  const ops = useOps(); // idle figures need tracker telemetry, still sample
  const [range, setRange] = useState<Range>("30 days");
  const n = Number.parseInt(range, 10);

  const start = useMemo(() => {
    const d = new Date();
    d.setHours(0, 0, 0, 0);
    return new Date(d.getTime() - (n - 1) * DAY);
  }, [n]);
  const fills = rec.fuel.filter((f) => new Date(f.occurred_at) >= start);

  const days = useMemo(() => {
    const out = Array.from({ length: n }, (_, i) => ({ date: new Date(start.getTime() + i * DAY), litres: 0 }));
    const idx = new Map(out.map((d, i) => [dayKey(d.date), i]));
    for (const f of fills) {
      const i = idx.get(dayKey(new Date(f.occurred_at)));
      if (i != null) out[i]!.litres += f.litres;
    }
    return out;
  }, [fills, n, start]);

  const litres = fills.reduce((s, f) => s + f.litres, 0);
  const byCurrency = [...new Set(fills.map((f) => f.currency))].map((cur) => {
    const mine = fills.filter((f) => f.currency === cur);
    const priced = mine.filter((f) => f.total_cost != null);
    const cost = priced.reduce((s, f) => s + f.total_cost!, 0);
    const pricedLitres = priced.reduce((s, f) => s + f.litres, 0);
    return { cur, cost, perLitre: pricedLitres ? cost / pricedLitres : null, refuels: mine.length };
  });

  const eff = fuelEfficiency(rec.vehicles, rec.fuel, new Date(Date.now() - 90 * DAY));
  const measured = eff.filter((e) => e.lPer100 != null);
  const fleetL = measured.reduce((s, e) => s + e.litres, 0);
  const fleetKm = measured.reduce((s, e) => s + e.km, 0);
  const fleetAvg = fleetKm ? (fleetL / fleetKm) * 100 : null;
  const withBase = measured.filter((e) => e.vehicle.baseline_l_per_100km);
  const baseAvg = withBase.length ? withBase.reduce((s, e) => s + e.vehicle.baseline_l_per_100km!, 0) / withBase.length : null;
  const pct = (a: number, b: number) => (b ? Math.round((a / b) * 1000) / 10 : 0);

  const kpis: Kpi[] = [
    fleetAvg != null && baseAvg != null
      ? { id: "eff", label: "Fuel use vs expected", actual: Math.round(fleetAvg * 10) / 10, target: Math.round(baseAvg * 10) / 10, unit: "L/100km", better: "lower", decimals: 1, note: `Fill-to-fill over the last 90 days, ${measured.length} vehicle${measured.length === 1 ? "" : "s"}` }
      : { id: "eff", label: "Vehicles with a fuel reading", actual: pct(measured.length, rec.vehicles.length), target: 100, unit: "%", better: "higher", decimals: 1, note: "Needs two refuels with odometer readings per vehicle" },
    ...(fills.length === 0
      ? []
      : ([
    { id: "odo", label: "Refuels with odometer", actual: pct(fills.filter((f) => f.odometer_km != null).length, fills.length), target: 100, unit: "%", better: "higher", decimals: 1, note: "Odometer readings make fuel efficiency possible" },
    { id: "priced", label: "Refuels with a cost", actual: pct(fills.filter((f) => f.total_cost != null).length, fills.length), target: 100, unit: "%", better: "higher", decimals: 1, note: `${fills.length} refuels in the last ${n} days` },
        ] as Kpi[])),
  ];

  const idleDays = ops.fuelDays.slice(-Math.min(n, 30));
  const idleL = idleDays.reduce((s, f) => s + f.idleLitres, 0);

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Energy / Fuel"
        title="Fuel and energy"
        sub="Fuel bought, what it cost and how efficiently each vehicle uses it, from the refuels your team records."
        actions={
          <>
            <Segmented label="Period" value={range} options={RANGES} onChange={setRange} />
            <Link href="/dashboard/records?tab=fuel" className="inline-flex min-h-[36px] items-center rounded-md border border-ops-line bg-ops-panel px-3 text-[13px] font-semibold text-ops-ink hover:bg-ops-canvas">
              Record refuel
            </Link>
          </>
        }
      />
      {rec.loading ? (
        <Empty>Loading fuel records…</Empty>
      ) : (
        <>
          <KpiStrip kpis={kpis} cols={kpis.length === 1 ? 2 : 3} />

          <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
            <Panel eyebrow="Fuel bought per day" title={`${fmtNum(litres)} L over ${n} days`}>
              {fills.length === 0 ? (
                <Empty>No refuels recorded in this period.</Empty>
              ) : (
                <BarChart
                  ariaLabel={`Litres of fuel bought per day over the last ${n} days`}
                  labels={days.map((d) => fmtDay(d.date))}
                  values={days.map((d) => Math.round(d.litres))}
                  format={(v) => `${fmtNum(v)} L`}
                  highlightLast={false}
                />
              )}
            </Panel>
            <Panel eyebrow={`Last ${n} days`} title="Purchases">
              {byCurrency.length === 0 ? (
                <p className="text-[13px] text-ops-muted">Nothing recorded yet.</p>
              ) : (
                <dl className="grid grid-cols-2 gap-4">
                  <div>
                    <dt className="text-[11px] text-ops-muted">Fuel bought</dt>
                    <dd className="tnum text-[17px] font-semibold text-ops-ink">{fmtNum(litres)} L</dd>
                  </div>
                  <div>
                    <dt className="text-[11px] text-ops-muted">Refuels</dt>
                    <dd className="tnum text-[17px] font-semibold text-ops-ink">{fills.length}</dd>
                  </div>
                  {byCurrency.map((c) => (
                    <div key={c.cur} className="contents">
                      <div>
                        <dt className="text-[11px] text-ops-muted">Spent ({c.cur})</dt>
                        <dd className="tnum text-[17px] font-semibold text-ops-ink">{money(c.cost, c.cur)}</dd>
                      </div>
                      <div>
                        <dt className="text-[11px] text-ops-muted">Average price</dt>
                        <dd className="tnum text-[17px] font-semibold text-ops-ink">{c.perLitre != null ? `${c.perLitre.toFixed(3)}/L` : "—"}</dd>
                      </div>
                    </div>
                  ))}
                </dl>
              )}
            </Panel>
          </div>

          <Panel
            eyebrow="Efficiency by vehicle, last 90 days"
            title={fleetAvg != null ? `Fleet average ${fleetAvg.toFixed(1)} L/100 km` : "Fuel efficiency"}
            sub="Fill-to-fill: litres bought after the first odometer reading, over the distance between the first and last reading. A vehicle needs at least two refuels with odometer readings."
            flush
          >
            <Table head={["Vehicle", "Distance", "Fuel", "L/100 km", "Expected", "Against expected"]} minWidth={700}>
              {eff
                .slice()
                .sort((a, b) => (b.lPer100 ?? -1) - (a.lPer100 ?? -1))
                .map((e) => {
                  const base = e.vehicle.baseline_l_per_100km;
                  const diff = e.lPer100 != null && base ? ((e.lPer100 - base) / base) * 100 : null;
                  return (
                    <tr key={e.vehicle.id}>
                      <Td>
                        <span className="tnum block font-semibold text-ops-ink">{e.vehicle.registration}</span>
                        <span className="block text-[12px] text-ops-muted">{e.vehicle.name}</span>
                      </Td>
                      <Td mono>{e.km ? `${fmtNum(e.km)} km` : "—"}</Td>
                      <Td mono>{e.litres ? `${fmtNum(e.litres)} L` : "—"}</Td>
                      <Td mono>{e.lPer100 != null ? e.lPer100.toFixed(1) : <span className="font-sans text-ops-faint">Not enough readings</span>}</Td>
                      <Td mono>{base ? base.toFixed(1) : "—"}</Td>
                      <Td>
                        {diff == null ? (
                          "—"
                        ) : (
                          <Pill tone={diff > 15 ? "bad" : diff > 5 ? "watch" : "good"}>
                            {diff > 0 ? "+" : ""}
                            {diff.toFixed(0)}%
                          </Pill>
                        )}
                      </Td>
                    </tr>
                  );
                })}
            </Table>
          </Panel>

          <Panel
            eyebrow="Idle exposure"
            title={`About ${fmtNum(idleL)} L burned standing still`}
            sub="Engine-on time with the vehicle stopped. This needs ignition data from the trackers, so it is still sample data."
            actions={<SampleBadge what="Sample telemetry" />}
          >
            <LineChart
              ariaLabel="Share of engine-on time spent idling, per day, with the 12% target"
              labels={idleDays.map((d) => fmtDay(d.date))}
              series={[{ name: "Idle share", color: C.amber, values: ops.trends.slice(-idleDays.length).map((t) => t.idlePct) }]}
              target={{ value: ops.kpis.idle.target, label: `Target ≤ ${ops.kpis.idle.target}%` }}
              format={(v) => `${v.toFixed(0)}%`}
              yMin={0}
            />
          </Panel>
        </>
      )}
    </div>
  );
}
