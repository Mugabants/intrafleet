"use client";
import Link from "next/link";
import { useMemo } from "react";
import FleetMap from "@/components/FleetMap";
import { useOpsTheme } from "@/lib/ops/theme";
import { Donut } from "@/components/ops/charts";
import { IconChevron } from "@/components/ops/icons";
import { BarRow, Empty, KpiStrip, PageHeader, Panel, Pill, Table, Td, fmtDate } from "@/components/ops/ui";
import { STATUS_COLOR, STATUS_LABEL } from "@/lib/format";
import type { VehicleStatus } from "@/lib/api";
import { fleetExceptions, fleetKpis, spendByCurrency, spendLines, startOfMonth, useFleetRecords } from "@/lib/ops/fleetRecords";
import { POLL_MS, useFleetTrails, useLiveFleet } from "@/lib/ops/useOps";
import { money } from "@/lib/records";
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
  const rec = useFleetRecords();
  const vehicles = useMemo(() => live.data ?? [], [live.data]);
  const trails = useTrails(live.data, undefined, useFleetTrails().data);

  const k = fleetKpis(rec);
  const exceptions = useMemo(() => fleetExceptions(rec, live.data ?? []), [rec, live.data]);
  const high = exceptions.filter((e) => e.severity === "High");
  const monthStart = startOfMonth();
  const month = spendByCurrency(spendLines(rec).filter((l) => l.date >= monthStart));

  const counts = STATES.map((s) => ({ s, n: vehicles.filter((v) => v.status === s).length }));
  const attention = rec.service.filter((m) => m.state !== "Available" && m.state !== "No schedule");
  const activeDrivers = rec.drivers.filter((d) => d.employment_status === "active").length;
  const unassigned = rec.vehicles.filter((v) => !v.assigned_driver_id).length;
  const workshop = rec.service.filter((m) => m.state === "In workshop").length;

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Fleet operations / Overview"
        title="Fleet control desk"
        sub={
          <>
            {fmtDate(new Date())} · {rec.vehicles.length} vehicles ·{" "}
            {rec.loading ? "checking records…" : high.length === 0 ? "Nothing urgent." : `${high.length} urgent item${high.length > 1 ? "s" : ""} need attention.`}
          </>
        }
      />

      <KpiStrip kpis={[k.availability, k.onSchedule, k.licences, k.assigned, k.documents, k.fuel]} />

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
            <p className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-ops-faint">People and vehicles</p>
            <div className="grid grid-cols-3 gap-2 text-center">
              {[
                { l: "Drivers active", n: activeDrivers, tone: "text-ops-blue" },
                { l: "No driver", n: unassigned, tone: unassigned ? "text-ops-amber" : "text-ops-green" },
                { l: "In workshop", n: workshop, tone: workshop ? "text-ops-coral" : "text-ops-green" },
              ].map((x) => (
                <div key={x.l} className="rounded-md bg-ops-canvas px-2 py-2">
                  <p className={`tnum text-[20px] font-semibold ${x.tone}`}>{x.n}</p>
                  <p className="text-[11px] text-ops-muted">{x.l}</p>
                </div>
              ))}
            </div>
            <More href="/dashboard/drivers">Drivers</More>
          </div>
        </Panel>
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Panel
          eyebrow="Exception-first work queue"
          title={exceptions.length ? `${high.length} urgent · ${exceptions.length - high.length} to watch` : "Nothing needs attention"}
          actions={<More href="/dashboard/reports#exceptions">All items</More>}
          flush
        >
          {exceptions.length === 0 ? (
            <Empty>{rec.loading ? "Checking records…" : "Services, licences, insurance and trackers are all in order."}</Empty>
          ) : (
            <Table head={["Severity", "Item", "Vehicle or driver", ""]} minWidth={560}>
              {exceptions.slice(0, 7).map((e) => (
                <tr key={e.id}>
                  <Td>
                    <Pill tone={e.severity === "High" ? "bad" : "watch"}>{e.severity === "High" ? "Urgent" : "Watch"}</Pill>
                  </Td>
                  <Td wrap>
                    <p className="font-semibold text-ops-ink">{e.kind}</p>
                    <p className="text-[12px] text-ops-muted">{e.detail}</p>
                  </Td>
                  <Td>{e.subject}</Td>
                  <Td className="text-right">
                    <More href={e.href}>Open</More>
                  </Td>
                </tr>
              ))}
            </Table>
          )}
        </Panel>

        <div className="space-y-5">
          <Panel eyebrow="Maintenance" title="Vehicles needing attention" actions={<More href="/dashboard/maintenance">Details</More>}>
            {attention.length === 0 ? (
              <p className="text-[13px] text-ops-muted">No vehicle is overdue, due soon or in the workshop.</p>
            ) : (
              <ul className="space-y-2.5">
                {attention.map((m) => (
                  <li key={m.vehicle.id} className="flex items-center justify-between gap-2 text-[13px]">
                    <span className="min-w-0">
                      <span className="tnum font-semibold text-ops-ink">{m.vehicle.registration}</span>
                      <span className="ml-1.5 text-ops-muted">{m.vehicle.name}</span>
                    </span>
                    <Pill tone={m.state === "Overdue" ? "bad" : m.state === "In workshop" ? "info" : "watch"}>{m.state}</Pill>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          <Panel
            eyebrow="Spend, month to date"
            title={month.length ? month.map((c) => money(c.total, c.currency)).join(" · ") : "Nothing recorded yet"}
            sub="Priced refuels, maintenance jobs and expenses recorded this month."
            actions={<More href="/dashboard/reports#spend">Breakdown</More>}
          >
            {month.length === 0 ? (
              <p className="text-[13px] text-ops-muted">Costs appear here as refuels, jobs and expenses are recorded.</p>
            ) : (
              <div className="space-y-3.5">
                {month[0]!.categories.slice(0, 4).map((c) => (
                  <BarRow
                    key={c.category}
                    label={c.category}
                    value={c.amount}
                    max={month[0]!.categories[0]!.amount * 1.08}
                    valueText={money(c.amount, month[0]!.currency)}
                    tone="info"
                  />
                ))}
              </div>
            )}
          </Panel>
        </div>
      </div>
    </div>
  );
}
