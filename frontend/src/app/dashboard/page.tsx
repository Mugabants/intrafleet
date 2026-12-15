"use client";
import Link from "next/link";
import { useMemo } from "react";
import FleetMap from "@/components/FleetMap";
import { useOpsTheme } from "@/lib/ops/theme";
import { Donut } from "@/components/ops/charts";
import { IconChevron } from "@/components/ops/icons";
import { BarRow, KpiStrip, PageHeader, Panel, Pill, SampleBadge, Table, Td, fmtDate, fmtTime, fmtUsd } from "@/components/ops/ui";
import { STATUS_COLOR, STATUS_LABEL } from "@/lib/format";
import type { VehicleStatus } from "@/lib/api";
import { POLL_MS, useLiveFleet, useOps } from "@/lib/ops/useOps";
import { useTrails } from "@/lib/useTrails";

const STATES: VehicleStatus[] = ["moving", "idling", "parked", "offline"];

function More({ href, children }: { href: string; children: string }) {
  return (
    <Link href={href} className="inline-flex items-center gap-0.5 text-[12.5px] font-semibold text-ops-blue hover:text-ops-blue2">
      {children}
      <IconChevron size={14} />
    </Link>
  );
}

export default function Overview() {
  const mapTheme = useOpsTheme();
  const live = useLiveFleet();
  const ops = useOps();
  const vehicles = useMemo(() => live.data ?? [], [live.data]);
  const trails = useTrails(live.data);
  const k = ops.kpis;

  const counts = STATES.map((s) => ({ s, n: vehicles.filter((v) => v.status === s).length }));
  const openHigh = ops.alerts.filter((a) => a.severity === "High" && a.status !== "Resolved");
  const inProgress = ops.trips.filter((t) => t.status === "In progress");
  const delayed = inProgress.filter((t) => t.delayMin > 10);
  const completed = ops.trips.filter((t) => t.status === "Completed");
  const late = completed.filter((t) => t.delayMin > 10);
  const attention = ops.maintenance.filter((m) => m.state !== "Available");
  const exceptions = openHigh.length + delayed.length + attention.filter((m) => m.state === "Overdue").length;

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Fleet operations / Overview"
        title="Fleet control desk"
        sub={
          <>
            {fmtDate(ops.now)} · {vehicles.length} vehicles · {exceptions === 0 ? "No exceptions open." : `${exceptions} exception${exceptions > 1 ? "s" : ""} need attention.`}
          </>
        }
        actions={<SampleBadge what="Sample KPIs" />}
      />

      <KpiStrip kpis={[k.availability, k.onTime, k.deliverySuccess, k.utilization, k.idle, k.costPerKm]} />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Panel
          eyebrow="Live situational map"
          title="Fleet position"
          sub={`${vehicles.filter((v) => v.lat !== null).length} vehicles with a position · updates every ${Math.round(POLL_MS / 1000)} s`}
          actions={<More href="/dashboard/live">Open live fleet</More>}
          flush
        >
          <FleetMap key={mapTheme} theme={mapTheme} accent={mapTheme === "dark" ? "#7fa1ff" : undefined} className="h-[360px] w-full overflow-hidden rounded-b-lg" vehicles={vehicles} trails={trails} glideMs={POLL_MS} scrollZoom={false} />
        </Panel>

        <Panel eyebrow="Fleet composition" title="Current operating state">
          <div className="flex items-center gap-5">
            <Donut parts={counts.map(({ s, n }) => ({ label: STATUS_LABEL[s], value: n, color: STATUS_COLOR[s] }))} center={String(vehicles.length)} sub="vehicles" />
            <ul className="flex-1 space-y-2">
              {counts.map(({ s, n }) => (
                <li key={s} className="flex items-center gap-2 text-[13px]">
                  <span className="h-2.5 w-2.5 rounded-sm" style={{ background: STATUS_COLOR[s] }} aria-hidden />
                  <span className="flex-1 text-ops-ink2">{STATUS_LABEL[s]}</span>
                  <span className="tnum font-semibold text-ops-ink">{n}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="mt-5 space-y-3 border-t border-ops-soft pt-4">
            <p className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-ops-faint">Routes today</p>
            <div className="grid grid-cols-3 gap-2 text-center">
              {[
                { l: "In progress", n: inProgress.length, tone: "text-ops-blue" },
                { l: "On time", n: completed.length - late.length, tone: "text-ops-green" },
                { l: "Delayed", n: delayed.length + late.length, tone: "text-ops-coral" },
              ].map((x) => (
                <div key={x.l} className="rounded-md bg-ops-canvas px-2 py-2">
                  <p className={`tnum text-[20px] font-semibold ${x.tone}`}>{x.n}</p>
                  <p className="text-[11px] text-ops-muted">{x.l}</p>
                </div>
              ))}
            </div>
            <More href="/dashboard/routes">All routes</More>
          </div>
        </Panel>
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Panel eyebrow="Exception-first work queue" title="Items needing the control room" actions={<More href="/dashboard/reports#alerts">All alerts</More>} flush>
          <Table head={["Severity", "Event", "Vehicle", "Time", "Status"]} minWidth={560}>
            {[...openHigh, ...ops.alerts.filter((a) => a.severity === "Low" && a.status === "Open")].slice(0, 6).map((a) => (
              <tr key={a.id}>
                <Td>
                  <Pill tone={a.severity === "High" ? "bad" : "watch"}>{a.severity}</Pill>
                </Td>
                <Td wrap>
                  <p className="font-semibold text-ops-ink">{a.type}</p>
                  <p className="text-[12px] text-ops-muted">{a.detail}</p>
                </Td>
                <Td mono>{a.registration}</Td>
                <Td mono>{fmtTime(a.time)}</Td>
                <Td>
                  <Pill tone={a.status === "Open" ? "bad" : "neutral"}>{a.status}</Pill>
                </Td>
              </tr>
            ))}
          </Table>
        </Panel>

        <div className="space-y-5">
          <Panel eyebrow="Maintenance" title="Vehicles needing attention" actions={<More href="/dashboard/maintenance">Details</More>}>
            {attention.length === 0 ? (
              <p className="text-[13px] text-ops-muted">Every vehicle is serviced and on the road.</p>
            ) : (
              <ul className="space-y-2.5">
                {attention.map((m) => (
                  <li key={m.vehicleId} className="flex items-center justify-between gap-2 text-[13px]">
                    <span className="min-w-0">
                      <span className="tnum font-semibold text-ops-ink">{m.registration}</span>
                      <span className="ml-1.5 text-ops-muted">{m.name}</span>
                    </span>
                    <Pill tone={m.state === "Overdue" ? "bad" : m.state === "In workshop" ? "info" : "watch"}>{m.state}</Pill>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          <Panel eyebrow="Expenses, month to date" title={`${fmtUsd(ops.expensesTotal)} of ${fmtUsd(ops.budgetTotal)} budget`} actions={<More href="/dashboard/reports#expenses">Breakdown</More>}>
            <BarRow
              label="Spend vs budget"
              value={ops.expensesTotal}
              max={Math.max(ops.expensesTotal, ops.budgetTotal) * 1.1}
              refValue={ops.budgetTotal}
              valueText={`${k.budget.actual.toFixed(1)}%`}
              tone={k.budget.actual <= 100 ? "good" : "bad"}
              sub="Bar shows spend; the mark shows budget to date."
            />
          </Panel>
        </div>
      </div>
    </div>
  );
}
