"use client";
import { C } from "@/components/ops/charts";
import { useState } from "react";
import { BarRow, KpiStrip, PageHeader, Panel, Pill, SampleBadge, Segmented, Table, Td, fmtDate, fmtNum, fmtTime, type Tone } from "@/components/ops/ui";
import type { Kpi, ServiceState } from "@/lib/ops/demoOps";
import { useOps } from "@/lib/ops/useOps";

const STATE_TONE: Record<ServiceState, Tone> = { Available: "good", "Due soon": "watch", Overdue: "bad", "In workshop": "info" };
const VIEWS = ["All", "Available", "Due soon", "Overdue", "In workshop"] as const;
type View = (typeof VIEWS)[number];
const KIND_LABEL = { heavy: "Heavy", light: "Light", bike: "Motorcycle" } as const;

export default function MaintenancePage() {
  const ops = useOps();
  const [view, setView] = useState<View>("All");
  const m = ops.maintenance;
  const count = (s: ServiceState) => m.filter((x) => x.state === s).length;
  const withinInterval = m.filter((x) => x.state !== "Overdue").length;
  const kpis: Kpi[] = [
    ops.kpis.availability,
    { id: "serviced", label: "Serviced on schedule", actual: m.length ? Math.round((withinInterval / m.length) * 1000) / 10 : 0, target: 100, unit: "%", better: "higher", decimals: 1, note: `${count("Overdue")} overdue, ${count("Due soon")} due within 10% of interval` },
    ops.kpis.downtime,
  ];
  const rows = m.filter((x) => view === "All" || x.state === view).sort((a, b) => a.kmToService - b.kmToService);
  const workshop = m.filter((x) => x.workshop);
  const maxDown = Math.max(...m.map((x) => x.downtimeHoursMtd), 1);

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Asset health / Maintenance"
        title="Maintenance and availability"
        sub="A vehicle counts as available when it is maintained: within its service interval and not in the workshop."
        actions={<SampleBadge what="Sample service records" />}
      />
      <KpiStrip kpis={kpis} />

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {(["Available", "Due soon", "Overdue", "In workshop"] as const).map((s) => (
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
        <Panel eyebrow="Service schedule" title="Vehicles by distance to next service" actions={<Segmented label="Show vehicles" value={view} options={VIEWS} onChange={setView} />} flush>
          <Table head={["Vehicle", "Type", "Odometer", "Next service at", "Distance left", "Status", "Last service"]} minWidth={820}>
            {rows.map((r) => {
              const used = Math.min(1.15, (r.intervalKm - r.kmToService) / r.intervalKm);
              return (
                <tr key={r.vehicleId}>
                  <Td>
                    <span className="tnum block font-semibold text-ops-ink">{r.registration}</span>
                    <span className="block text-[12px] text-ops-muted">{r.name}</span>
                  </Td>
                  <Td>{KIND_LABEL[r.kind]}</Td>
                  <Td mono>{fmtNum(r.odometerKm)} km</Td>
                  <Td mono>{fmtNum(r.nextDueKm)} km</Td>
                  <Td>
                    <div className="w-36">
                      <p className={`tnum text-[12.5px] font-semibold ${r.kmToService < 0 ? "text-ops-coral" : "text-ops-ink"}`}>
                        {r.kmToService < 0 ? `${fmtNum(-r.kmToService)} km over` : `${fmtNum(r.kmToService)} km`}
                      </p>
                      <div className="mt-1 h-[5px] rounded-full bg-ops-soft" aria-hidden>
                        <div
                          className="h-full rounded-full"
                          style={{ width: `${Math.min(100, used * 100)}%`, background: r.kmToService < 0 ? C.coral : used > 0.9 ? C.amber : C.green }}
                        />
                      </div>
                    </div>
                  </Td>
                  <Td>
                    <Pill tone={STATE_TONE[r.state]}>{r.state}</Pill>
                  </Td>
                  <Td>{fmtDate(r.lastService)}</Td>
                </tr>
              );
            })}
          </Table>
        </Panel>

        <div className="grid content-start gap-5 md:grid-cols-2 2xl:grid-cols-1">
          <Panel eyebrow="In the workshop" title={`${workshop.length} vehicle${workshop.length === 1 ? "" : "s"} off the road`}>
            {workshop.length === 0 ? (
              <p className="text-[13px] text-ops-muted">No vehicle is in the workshop.</p>
            ) : (
              <ul className="space-y-3">
                {workshop.map((w) => (
                  <li key={w.vehicleId} className="rounded-md border border-ops-line p-3">
                    <p className="flex items-center justify-between">
                      <span className="tnum font-semibold text-ops-ink">{w.registration}</span>
                      <Pill tone="info">In workshop</Pill>
                    </p>
                    <p className="mt-1 text-[13px] text-ops-ink2">{w.workshop!.reason}</p>
                    <p className="mt-1 text-[12px] text-ops-muted">
                      In since {fmtDate(w.workshop!.since)} {fmtTime(w.workshop!.since)} · expected back {fmtDate(w.workshop!.eta)}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          <Panel eyebrow="Downtime, month to date" title={`${ops.kpis.downtime.actual} h of ${ops.kpis.downtime.target} h allowance`}>
            <div className="space-y-3">
              {m
                .slice()
                .sort((a, b) => b.downtimeHoursMtd - a.downtimeHoursMtd)
                .map((r) => (
                  <BarRow
                    key={r.vehicleId}
                    label={<span className="tnum">{r.registration}</span>}
                    value={r.downtimeHoursMtd}
                    max={maxDown}
                    valueText={`${r.downtimeHoursMtd} h`}
                    tone={r.state === "In workshop" ? "info" : r.downtimeHoursMtd > 12 ? "watch" : "neutral"}
                  />
                ))}
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
