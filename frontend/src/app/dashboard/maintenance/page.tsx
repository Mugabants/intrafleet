"use client";
import Link from "next/link";
import { useState } from "react";
import { C } from "@/components/ops/charts";
import { BarRow, Empty, KpiStrip, PageHeader, Panel, Pill, Segmented, Table, Td, fmtNum, type Tone } from "@/components/ops/ui";
import type { Kpi } from "@/lib/ops/demoOps";
import { useFleetRecords, type ServiceRow, type ServiceState } from "@/lib/ops/fleetRecords";
import { label, money, shortDate, useCanEdit } from "@/lib/records";

const STATE_TONE: Record<ServiceState, Tone> = { Available: "good", "Due soon": "watch", Overdue: "bad", "In workshop": "info", "No schedule": "neutral" };
const VIEWS = ["All", "Available", "Due soon", "Overdue", "In workshop", "No schedule"] as const;
type View = (typeof VIEWS)[number];
const ORDER: Record<ServiceState, number> = { Overdue: 0, "In workshop": 1, "Due soon": 2, Available: 3, "No schedule": 4 };

function DueCell({ r }: { r: ServiceRow }) {
  if (r.kmLeft == null && r.daysLeft == null) return <span className="text-ops-faint">—</span>;
  const over = (r.kmLeft ?? 0) < 0 || (r.daysLeft ?? 0) < 0;
  const parts = [
    r.kmLeft != null && (r.kmLeft < 0 ? `${fmtNum(-r.kmLeft)} km over` : `${fmtNum(r.kmLeft)} km`),
    r.daysLeft != null && (r.daysLeft < 0 ? `${-r.daysLeft} days late` : `${r.daysLeft} days`),
  ].filter(Boolean);
  return (
    <div className="w-40">
      <p className={`tnum text-[12.5px] font-semibold ${over ? "text-ops-coral" : "text-ops-ink"}`}>{parts.join(" · ")}</p>
      {r.used != null && (
        <div className="mt-1 h-[5px] rounded-full bg-ops-soft" aria-hidden>
          <div className="h-full rounded-full" style={{ width: `${Math.min(100, Math.max(0, r.used) * 100)}%`, background: r.used > 1 ? C.coral : r.used > 0.9 ? C.amber : C.green }} />
        </div>
      )}
    </div>
  );
}

export default function MaintenancePage() {
  const rec = useFleetRecords();
  const canEdit = useCanEdit();
  const [view, setView] = useState<View>("All");
  const m = rec.service;
  const count = (s: ServiceState) => m.filter((x) => x.state === s).length;
  const scheduled = m.filter((x) => x.state !== "No schedule");
  const onTime = scheduled.filter((x) => x.state !== "Overdue").length;
  const available = m.filter((x) => x.state !== "In workshop" && x.state !== "Overdue").length;
  const kpis: Kpi[] = [
    { id: "availability", label: "Fleet available", actual: m.length ? Math.round((available / m.length) * 1000) / 10 : 0, target: 95, unit: "%", better: "higher", decimals: 1, note: `${available} of ${m.length} vehicles not overdue or in the workshop` },
    scheduled.length
      ? { id: "serviced", label: "Serviced on schedule", actual: Math.round((onTime / scheduled.length) * 1000) / 10, target: 100, unit: "%", better: "higher", decimals: 1, note: `${count("Overdue")} overdue · ${count("No schedule")} with no next service recorded` }
      : { id: "serviced", label: "Vehicles with a service plan", actual: 0, target: 100, unit: "%", better: "higher", decimals: 1, note: "Log a completed service with the next due km or date" },
    { id: "workshop", label: "Off the road", actual: m.length ? Math.round((count("In workshop") / m.length) * 1000) / 10 : 0, target: 5, unit: "%", better: "lower", decimals: 1, note: `${count("In workshop")} vehicle${count("In workshop") === 1 ? "" : "s"} in the workshop` },
  ];
  const rows = m.filter((x) => view === "All" || x.state === view).sort((a, b) => ORDER[a.state] - ORDER[b.state] || (a.kmLeft ?? 1e9) - (b.kmLeft ?? 1e9));
  const workshop = m.filter((x) => x.state === "In workshop");

  // spend over the last 90 days, kept per currency
  const since = Date.now() - 90 * 86_400_000;
  const recent = rec.maintenance.filter((j) => j.cost != null && j.currency && new Date(`${j.performed_on}T00:00:00`).getTime() >= since);
  const currencies = [...new Set(recent.map((j) => j.currency!))];
  const spend = currencies.map((cur) => {
    const byVehicle = new Map<string, number>();
    for (const j of recent.filter((x) => x.currency === cur)) byVehicle.set(j.registration ?? "?", (byVehicle.get(j.registration ?? "?") ?? 0) + j.cost!);
    return { cur, rows: [...byVehicle.entries()].sort((a, b) => b[1] - a[1]), total: [...byVehicle.values()].reduce((s, x) => s + x, 0) };
  });

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Asset health / Maintenance"
        title="Maintenance and availability"
        sub="Service status comes from each vehicle's odometer and the next service recorded on its last completed job."
        actions={
          <Link href="/dashboard/records?tab=maintenance" className="inline-flex min-h-[36px] items-center rounded-md border border-ops-line bg-ops-panel px-3 text-[13px] font-semibold text-ops-ink hover:bg-ops-canvas">
            {canEdit ? "Log maintenance" : "Maintenance log"}
          </Link>
        }
      />
      {rec.loading ? (
        <Empty>Loading maintenance…</Empty>
      ) : (
        <>
          <KpiStrip kpis={kpis} />

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {(["Available", "Due soon", "Overdue", "In workshop", "No schedule"] as const).map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => setView(view === s ? "All" : s)}
                aria-pressed={view === s}
                className={`rounded-lg border bg-ops-panel px-4 py-3 text-left transition-colors ${view === s ? "border-ops-blue ring-1 ring-ops-blue" : "border-ops-line hover:border-ops-strong"}`}
              >
                <p className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-ops-muted">{s === "Due soon" ? "Due for service" : s}</p>
                <p className="tnum mt-1 text-[24px] font-semibold text-ops-ink">
                  {count(s)}
                  <span className="ml-1 text-[12px] font-medium text-ops-muted">vehicle{count(s) === 1 ? "" : "s"}</span>
                </p>
              </button>
            ))}
          </div>

          <div className="grid gap-5 2xl:grid-cols-[minmax(0,1fr)_360px]">
            <Panel
              eyebrow="Service schedule"
              title="Vehicles by next service"
              sub="Due soon means within 1,000 km or 14 days."
              actions={<Segmented label="Show vehicles" value={view} options={VIEWS} onChange={setView} />}
              flush
            >
              {rows.length === 0 ? (
                <Empty>{m.length === 0 ? "No vehicles yet." : "No vehicles in this group."}</Empty>
              ) : (
                <Table head={["Vehicle", "Odometer", "Next service", "Left", "Status", "Last service"]} minWidth={820}>
                  {rows.map((r) => (
                    <tr key={r.vehicle.id}>
                      <Td>
                        <span className="tnum block font-semibold text-ops-ink">{r.vehicle.registration}</span>
                        <span className="block text-[12px] text-ops-muted">{r.vehicle.name}</span>
                      </Td>
                      <Td mono>{r.odometerKm != null ? `${fmtNum(r.odometerKm)} km` : "—"}</Td>
                      <Td mono>{[r.nextDueKm != null && `${fmtNum(r.nextDueKm)} km`, r.nextDueOn && shortDate(r.nextDueOn)].filter(Boolean).join(" · ") || "—"}</Td>
                      <Td><DueCell r={r} /></Td>
                      <Td><Pill tone={STATE_TONE[r.state]}>{r.state}</Pill></Td>
                      <Td>{r.lastService ? `${shortDate(r.lastService.performed_on)} · ${label(r.lastService.kind)}` : <span className="text-ops-faint">None recorded</span>}</Td>
                    </tr>
                  ))}
                </Table>
              )}
            </Panel>

            <div className="grid content-start gap-5 md:grid-cols-2 2xl:grid-cols-1">
              <Panel eyebrow="In the workshop" title={`${workshop.length} vehicle${workshop.length === 1 ? "" : "s"} off the road`}>
                {workshop.length === 0 ? (
                  <p className="text-[13px] text-ops-muted">No vehicle is in the workshop.</p>
                ) : (
                  <ul className="space-y-3">
                    {workshop.map((w) => (
                      <li key={w.vehicle.id} className="rounded-md border border-ops-line p-3">
                        <p className="flex items-center justify-between">
                          <span className="tnum font-semibold text-ops-ink">{w.vehicle.registration}</span>
                          <Pill tone="info">In workshop</Pill>
                        </p>
                        <p className="mt-1 text-[13px] text-ops-ink2">{w.openJob?.description ?? "Marked as in the workshop"}</p>
                        {w.openJob && (
                          <p className="mt-1 text-[12px] text-ops-muted">
                            Since {shortDate(w.openJob.performed_on)}
                            {w.openJob.workshop && ` · ${w.openJob.workshop}`}
                          </p>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </Panel>
              <Panel eyebrow="Maintenance spend, last 90 days" title={spend.length ? spend.map((s) => money(s.total, s.cur)).join(" + ") : "No costs recorded"}>
                {spend.length === 0 ? (
                  <p className="text-[13px] text-ops-muted">Add costs to maintenance jobs to see spend per vehicle.</p>
                ) : (
                  <div className="space-y-4">
                    {spend.map((s) => (
                      <div key={s.cur} className="space-y-3">
                        {spend.length > 1 && <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ops-faint">{s.cur}</p>}
                        {s.rows.map(([reg, amount]) => (
                          <BarRow key={reg} label={<span className="tnum">{reg}</span>} value={amount} max={s.rows[0]![1]} valueText={money(amount, s.cur)} />
                        ))}
                      </div>
                    ))}
                  </div>
                )}
              </Panel>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
