"use client";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { StatusDot } from "@/components/fleet";
import { IconAlert, IconCheck } from "@/components/ops/icons";
import { KpiStrip, PageHeader, Panel, Pill, SampleBadge, Segmented, Table, Td, fmtDate, type Tone } from "@/components/ops/ui";
import { STATUS_LABEL, kmh } from "@/lib/format";
import type { Compliance, Driver, Kpi } from "@/lib/ops/demoOps";
import { useLiveFleet, useOps } from "@/lib/ops/useOps";

const COMPLIANCE_TONE: Record<Compliance, Tone> = { Compliant: "good", "Expiring soon": "watch", "Non-compliant": "bad" };
const FILTERS = ["All", "On duty", "Needs attention", "Unassigned"] as const;
type Filter = (typeof FILTERS)[number];

const maskId = (value: string) => value.replace(/^(\d{2}-)\d{3}(\d{3})/, "$1•••$2");

/** National ID shown partly hidden until someone asks to see it. */
function IdNumber({ value }: { value: string }) {
  const [shown, setShown] = useState(false);
  const masked = maskId(value);
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="tnum font-mono text-[12px]">{shown ? value : masked}</span>
      <button type="button" onClick={() => setShown((s) => !s)} className="text-[11.5px] font-semibold text-ops-blue hover:underline">
        {shown ? "Hide" : "Show"}
      </button>
    </span>
  );
}

function DriverDetail({ d, vehicleLabel, live }: { d: Driver; vehicleLabel: string | null; live?: { status: string; speed: string; road: string | null } }) {
  const today = new Date();
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <span className="grid h-11 w-11 place-items-center rounded-full bg-ops-bluesoft text-[14px] font-bold text-ops-blue">
          {d.name.split(" ").map((w) => w[0]).join("")}
        </span>
        <div className="min-w-0">
          <p className="text-[16px] font-semibold text-ops-ink">{d.name}</p>
          <p className="text-[12.5px] text-ops-muted">
            {d.status} · {d.phone}
          </p>
        </div>
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-[13px]">
        <div>
          <dt className="text-[11px] text-ops-muted">Identity number</dt>
          <dd>
            <IdNumber value={d.idNumber} />
          </dd>
        </div>
        <div>
          <dt className="text-[11px] text-ops-muted">Licence</dt>
          <dd className="tnum font-mono text-[12px] text-ops-ink">{d.licenceNumber}</dd>
        </div>
        <div>
          <dt className="text-[11px] text-ops-muted">Licence class</dt>
          <dd className="text-ops-ink">{d.licenceClass}</dd>
        </div>
        <div>
          <dt className="text-[11px] text-ops-muted">Licence expiry</dt>
          <dd className={d.licenceExpiry < today ? "font-semibold text-ops-coral" : "text-ops-ink"}>{fmtDate(d.licenceExpiry)}</dd>
        </div>
        <div>
          <dt className="text-[11px] text-ops-muted">Vehicle assigned</dt>
          <dd className="font-semibold text-ops-ink">{vehicleLabel ?? "None"}</dd>
        </div>
        <div>
          <dt className="text-[11px] text-ops-muted">Hours this week</dt>
          <dd className="tnum text-ops-ink">{d.hoursThisWeek} h</dd>
        </div>
      </dl>
      {live && (
        <p className="rounded-md bg-ops-canvas px-3 py-2 text-[12.5px] text-ops-ink2">
          Vehicle now: <span className="font-semibold text-ops-ink">{live.status}</span> · {live.speed}
          {live.road && live.road !== "Unnamed road" && <> · on {live.road}</>}
        </p>
      )}
      <div>
        <div className="mb-2 flex items-center justify-between">
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ops-faint">Compliance</p>
          <Pill tone={COMPLIANCE_TONE[d.compliance]}>
            {d.compliance} · {d.compliancePct}%
          </Pill>
        </div>
        <ul className="divide-y divide-ops-soft rounded-md border border-ops-line">
          {d.checks.map((c) => {
            const soon = c.ok && c.expires && c.expires.getTime() - today.getTime() < 30 * 86_400_000;
            return (
              <li key={c.label} className="flex items-center gap-2.5 px-3 py-2 text-[13px]">
                <span className={c.ok ? (soon ? "text-ops-amber" : "text-ops-green") : "text-ops-coral"}>{c.ok && !soon ? <IconCheck size={16} /> : <IconAlert size={16} />}</span>
                <span className="flex-1 text-ops-ink">{c.label}</span>
                <span className={`text-[12px] ${c.ok ? (soon ? "text-ops-amber" : "text-ops-muted") : "font-semibold text-ops-coral"}`}>
                  {c.expires ? `${c.ok ? (soon ? "Expires" : "Valid to") : "Expired"} ${fmtDate(c.expires)}` : c.ok ? "Done" : "Missing"}
                </span>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}

function Drivers() {
  const ops = useOps();
  const live = useLiveFleet();
  const params = useSearchParams();
  const [filter, setFilter] = useState<Filter>("All");
  const [selected, setSelected] = useState<string | null>(params?.get("d") ?? ops.drivers[0]?.id ?? null);
  const fromSearch = params?.get("d") ?? null;
  useEffect(() => {
    if (fromSearch) setSelected(fromSearch);
  }, [fromSearch]);

  const vehicleById = useMemo(() => new Map(ops.vehicles.map((v) => [v.id, v])), [ops.vehicles]);
  const liveById = useMemo(() => new Map((live.data ?? []).map((v) => [v.vehicle_id, v])), [live.data]);
  const rows = ops.drivers.filter((d) =>
    filter === "All" ? true : filter === "On duty" ? d.status === "On duty" : filter === "Unassigned" ? !d.vehicleId : d.compliance !== "Compliant",
  );
  const sel = ops.drivers.find((d) => d.id === selected) ?? null;
  const selVehicle = sel?.vehicleId ? vehicleById.get(sel.vehicleId) : undefined;
  const selLive = sel?.vehicleId ? liveById.get(sel.vehicleId) : undefined;

  const onDuty = ops.drivers.filter((d) => d.status === "On duty").length;
  const avgSafety = Math.round(ops.drivers.reduce((s, d) => s + d.safetyScore, 0) / Math.max(ops.drivers.length, 1));
  const assignedPct = ops.vehicles.length ? (ops.vehicles.filter((v) => ops.driverOf.has(v.id)).length / ops.vehicles.length) * 100 : 0;
  const docsOk = ops.drivers.flatMap((d) => d.checks);
  const kpis: Kpi[] = [
    ops.kpis.compliance,
    { id: "assigned", label: "Driver assigned", actual: Math.round(assignedPct * 10) / 10, target: 100, unit: "%", better: "higher", decimals: 1, note: `${onDuty} drivers on duty` },
    { id: "docs", label: "Documents valid", actual: Math.round((docsOk.filter((c) => c.ok).length / Math.max(docsOk.length, 1)) * 1000) / 10, target: 100, unit: "%", better: "higher", decimals: 1, note: `${docsOk.filter((c) => !c.ok).length} expired or missing` },
    { id: "safety", label: "Safety score", actual: avgSafety, target: 85, unit: "count", better: "higher", note: "Out of 100, from speeding and harsh-driving events" },
  ];

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Workforce / Drivers"
        title="Drivers and compliance"
        sub="Who drives which vehicle, their identity and licence details, and whether their documents are in order."
        actions={<SampleBadge what="Sample driver records" />}
      />
      <KpiStrip kpis={kpis} cols={4} />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
        <Panel
          eyebrow="Driver roster"
          title={`${rows.length} driver${rows.length === 1 ? "" : "s"}`}
          actions={<Segmented label="Filter drivers" value={filter} options={FILTERS} onChange={setFilter} />}
          flush
        >
          <Table head={["Driver", "Identity number", "Licence", "Compliance", "Vehicle"]} minWidth={680}>
            {rows.map((d) => {
              const v = d.vehicleId ? vehicleById.get(d.vehicleId) : undefined;
              const isSel = d.id === selected;
              return (
                <tr key={d.id} className={isSel ? "bg-ops-bluesoft/50" : "hover:bg-ops-canvas/70"}>
                  <Td>
                    <button type="button" onClick={() => setSelected(d.id)} className="text-left">
                      <span className="block font-semibold text-ops-ink hover:text-ops-blue">{d.name}</span>
                      <span className={`block text-[12px] ${d.status === "On duty" ? "text-ops-blue" : "text-ops-muted"}`}>{d.status}</span>
                    </button>
                  </Td>
                  <Td mono>{maskId(d.idNumber)}</Td>
                  <Td>
                    <span className="block text-ops-ink">{d.licenceClass}</span>
                    <span className={`tnum block text-[12px] ${d.licenceExpiry < ops.now ? "font-semibold text-ops-coral" : "text-ops-muted"}`}>
                      {d.licenceExpiry < ops.now ? "Expired" : "Expires"} {fmtDate(d.licenceExpiry)}
                    </span>
                  </Td>
                  <Td>
                    <Pill tone={COMPLIANCE_TONE[d.compliance]}>{d.compliance}</Pill>
                  </Td>
                  <Td>{v ? <span className="tnum font-semibold">{v.registration}</span> : <span className="text-ops-faint">—</span>}</Td>
                </tr>
              );
            })}
          </Table>
        </Panel>

        <Panel eyebrow="Selected driver" title={sel ? sel.name : "No driver selected"}>
          {sel ? (
            <DriverDetail
              d={sel}
              vehicleLabel={selVehicle ? `${selVehicle.registration}${selVehicle.name ? ` · ${selVehicle.name}` : ""}` : null}
              live={selLive ? { status: STATUS_LABEL[selLive.status], speed: kmh(selLive.speed_kmh), road: selLive.road ?? null } : undefined}
            />
          ) : (
            <p className="text-[13px] text-ops-muted">Pick a driver in the roster.</p>
          )}
        </Panel>
      </div>

      <Panel eyebrow="Assignment" title="Vehicle and driver assigned" sub="Each vehicle with the driver responsible for it today, and what the vehicle is doing now." flush>
        <Table head={["Vehicle", "Driver", "Licence class", "Compliance", "Now", "Speed"]} minWidth={720}>
          {ops.vehicles.map((v) => {
            const d = ops.driverOf.get(v.id);
            const lv = liveById.get(v.id);
            return (
              <tr key={v.id}>
                <Td>
                  <span className="tnum block font-semibold text-ops-ink">{v.registration}</span>
                  <span className="block text-[12px] text-ops-muted">{v.name}</span>
                </Td>
                <Td>{d ? <button type="button" onClick={() => setSelected(d.id)} className="font-semibold text-ops-blue hover:underline">{d.name}</button> : <Pill tone="bad">Unassigned</Pill>}</Td>
                <Td>{d?.licenceClass ?? "—"}</Td>
                <Td>{d ? <Pill tone={COMPLIANCE_TONE[d.compliance]}>{d.compliance}</Pill> : "—"}</Td>
                <Td>
                  {lv ? (
                    <span className="inline-flex items-center gap-1.5">
                      <StatusDot status={lv.status} />
                      {STATUS_LABEL[lv.status]}
                    </span>
                  ) : (
                    "—"
                  )}
                </Td>
                <Td mono>{lv ? kmh(lv.speed_kmh) : "—"}</Td>
              </tr>
            );
          })}
        </Table>
      </Panel>
    </div>
  );
}

export default function DriversPage() {
  return (
    <Suspense>
      <Drivers />
    </Suspense>
  );
}
