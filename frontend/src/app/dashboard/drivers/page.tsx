"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { StatusDot, onRoadNow } from "@/components/fleet";
import { IconAlert, IconCheck } from "@/components/ops/icons";
import { Empty, KpiStrip, PageHeader, Panel, Pill, Segmented, Table, Td, type Tone } from "@/components/ops/ui";
import { STATUS_LABEL, kmh } from "@/lib/format";
import type { Kpi } from "@/lib/ops/demoOps";
import { SOON_DAYS, licenceCompliance, useFleetRecords, type Compliance } from "@/lib/ops/fleetRecords";
import { useLiveFleet } from "@/lib/ops/useOps";
import { driveTime, km, useUsage } from "@/lib/usage";
import { label, money, shortDate, useAssignments, type DriverRec, type FuelRec } from "@/lib/records";

const COMPLIANCE_TONE: Record<Compliance, Tone> = { Compliant: "good", "Expiring soon": "watch", "Non-compliant": "bad", "Not recorded": "neutral" };
const STATUS_TONE: Record<string, Tone> = { active: "good", on_leave: "watch", suspended: "bad" };
const FILTERS = ["All", "Active", "Needs attention", "Unassigned"] as const;
type Filter = (typeof FILTERS)[number];

function LicenceLine({ d }: { d: DriverRec }) {
  const c = licenceCompliance(d);
  if (!d.licence_expiry) return <span className="text-[12px] text-ops-muted">Expiry not recorded</span>;
  return (
    <span className={`tnum text-[12px] ${c === "Non-compliant" ? "font-semibold text-ops-coral" : c === "Expiring soon" ? "text-ops-amber" : "text-ops-muted"}`}>
      {c === "Non-compliant" ? "Expired" : "Expires"} {shortDate(d.licence_expiry)}
    </span>
  );
}

function DriverDetail({ d, vehicleLabel, live, fuel }: { d: DriverRec; vehicleLabel: string | null; live?: { status: string; speed: string; road: string | null; onRoad: boolean }; fuel: FuelRec[] }) {
  const history = useAssignments();
  const usage = useUsage("?days=30");
  const driving = usage.data?.drivers.find((x) => x.driver_id === d.id);
  const mine = (history.data ?? []).filter((a) => a.driver_id === d.id).slice(0, 5);
  const c = licenceCompliance(d);
  const checks = [
    { label: "Driving licence on file", ok: !!d.licence_number, note: d.licence_number ? d.licence_number : "Missing" },
    {
      label: "Licence in date",
      ok: c === "Compliant" || c === "Expiring soon",
      warn: c === "Expiring soon",
      note: d.licence_expiry ? `${c === "Non-compliant" ? "Expired" : "Valid to"} ${shortDate(d.licence_expiry)}` : "Expiry not recorded",
    },
    { label: "Contact number", ok: !!d.phone, note: d.phone ?? "Missing" },
  ];
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <span className="grid h-11 w-11 place-items-center rounded-full bg-ops-bluesoft text-[14px] font-bold text-ops-blue">
          {d.full_name.split(/\s+/).map((w) => w[0]).join("").slice(0, 2)}
        </span>
        <div className="min-w-0">
          <p className="text-[16px] font-semibold text-ops-ink">{d.full_name}</p>
          <p className="text-[12.5px] text-ops-muted">
            {label(d.employment_status)}
            {d.phone && ` · ${d.phone}`}
          </p>
        </div>
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-[13px]">
        <div>
          <dt className="text-[11px] text-ops-muted">Licence number</dt>
          <dd className="tnum font-mono text-[12px] text-ops-ink">{d.licence_number ?? "—"}</dd>
        </div>
        <div>
          <dt className="text-[11px] text-ops-muted">Licence expiry</dt>
          <dd><LicenceLine d={d} /></dd>
        </div>
        <div>
          <dt className="text-[11px] text-ops-muted">Vehicle assigned</dt>
          <dd className="font-semibold text-ops-ink">{vehicleLabel ?? "None"}</dd>
        </div>
        <div>
          <dt className="text-[11px] text-ops-muted">Email</dt>
          <dd className="truncate text-ops-ink">{d.email ?? "—"}</dd>
        </div>
      </dl>
      {live && (
        <p className="rounded-md bg-ops-canvas px-3 py-2 text-[12.5px] text-ops-ink2">
          Vehicle now: <span className="font-semibold text-ops-ink">{live.status}</span> · {live.speed}
          {live.road && live.road !== "Unnamed road" && <> · {live.onRoad ? "on" : "last road:"} {live.road}</>}
        </p>
      )}
      <div>
        <div className="mb-2 flex items-center justify-between">
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ops-faint">Driving, last 30 days</p>
          <Link href="/dashboard/usage" className="text-[12px] font-semibold text-ops-blue hover:underline">Other periods</Link>
        </div>
        {!driving?.moving_seconds ? (
          <p className="text-[12.5px] text-ops-muted">{usage.isLoading ? "Loading…" : usage.error ? "Couldn't load the figures." : "No driving recorded while assigned to a vehicle."}</p>
        ) : (
          <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-[13px]">
            {[
              ["Average speed", kmh(driving.average_speed_kmh)],
              ["Max speed", kmh(driving.top_speed_kmh)],
              ["Distance", km(driving.distance_km)],
              ["Time driving", driveTime(driving.moving_seconds)],
            ].map(([k, val]) => (
              <div key={k}>
                <dt className="text-[11px] text-ops-muted">{k}</dt>
                <dd className="tnum font-semibold text-ops-ink">{val}</dd>
              </div>
            ))}
          </dl>
        )}
      </div>
      <div>
        <div className="mb-2 flex items-center justify-between">
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ops-faint">Documents</p>
          <Pill tone={COMPLIANCE_TONE[c]}>{c}</Pill>
        </div>
        <ul className="divide-y divide-ops-soft rounded-md border border-ops-line">
          {checks.map((k) => (
            <li key={k.label} className="flex items-center gap-2.5 px-3 py-2 text-[13px]">
              <span className={k.ok ? (k.warn ? "text-ops-amber" : "text-ops-green") : "text-ops-coral"}>
                {k.ok && !k.warn ? <IconCheck size={16} /> : <IconAlert size={16} />}
              </span>
              <span className="flex-1 text-ops-ink">{k.label}</span>
              <span className={`text-[12px] ${k.ok ? (k.warn ? "text-ops-amber" : "text-ops-muted") : "font-semibold text-ops-coral"}`}>{k.note}</span>
            </li>
          ))}
        </ul>
      </div>
      <div>
        <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.08em] text-ops-faint">Recent vehicles</p>
        {mine.length === 0 ? (
          <p className="text-[12.5px] text-ops-muted">No assignments recorded.</p>
        ) : (
          <ul className="space-y-1 text-[12.5px]">
            {mine.map((a) => (
              <li key={a.id} className="flex justify-between gap-2">
                <span className="font-semibold text-ops-ink">{a.registration}</span>
                <span className="text-ops-muted">
                  {shortDate(a.started_at)} – {a.ended_at ? shortDate(a.ended_at) : "now"}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div>
        <p className="mb-2 text-[11px] font-semibold uppercase tracking-[0.08em] text-ops-faint">Refuels, last 30 days</p>
        {fuel.length === 0 ? (
          <p className="text-[12.5px] text-ops-muted">None recorded against this driver.</p>
        ) : (
          <p className="text-[12.5px] text-ops-ink2">
            {fuel.length} refuel{fuel.length === 1 ? "" : "s"} · {fuel.reduce((s, f) => s + f.litres, 0).toLocaleString("en-US", { maximumFractionDigits: 0 })} L ·{" "}
            {[...new Set(fuel.map((f) => f.currency))].map((cur) => money(fuel.filter((f) => f.currency === cur).reduce((s, f) => s + (f.total_cost ?? 0), 0), cur)).join(" + ")}
          </p>
        )}
      </div>
    </div>
  );
}

function Drivers() {
  const rec = useFleetRecords();
  const live = useLiveFleet();
  const params = useSearchParams();
  const [filter, setFilter] = useState<Filter>("All");
  const fromSearch = params?.get("d") ?? null;
  const [selected, setSelected] = useState<string | null>(fromSearch);
  useEffect(() => {
    if (fromSearch) setSelected(fromSearch);
  }, [fromSearch]);
  useEffect(() => {
    if (!selected && rec.drivers[0]) setSelected(rec.drivers[0].id);
  }, [selected, rec.drivers]);

  const vehicleById = useMemo(() => new Map(rec.vehicles.map((v) => [v.id, v])), [rec.vehicles]);
  const liveById = useMemo(() => new Map((live.data ?? []).map((v) => [v.vehicle_id, v])), [live.data]);
  const needsAttention = (d: DriverRec) => licenceCompliance(d) !== "Compliant" || !d.licence_number;
  const rows = rec.drivers.filter((d) =>
    filter === "All" ? true : filter === "Active" ? d.employment_status === "active" : filter === "Unassigned" ? !d.vehicle_id : needsAttention(d),
  );
  const sel = rec.drivers.find((d) => d.id === selected) ?? null;
  const selVehicle = sel?.vehicle_id ? vehicleById.get(sel.vehicle_id) : undefined;
  const selLive = sel?.vehicle_id ? liveById.get(sel.vehicle_id) : undefined;
  const monthAgo = Date.now() - 30 * 86_400_000;
  const selFuel = sel ? rec.fuel.filter((f) => f.driver_id === sel.id && new Date(f.occurred_at).getTime() >= monthAgo) : [];

  const active = rec.drivers.filter((d) => d.employment_status === "active");
  const assignedVehicles = rec.vehicles.filter((v) => v.assigned_driver_id).length;
  const valid = active.filter((d) => ["Compliant", "Expiring soon"].includes(licenceCompliance(d))).length;
  const expiringSoon = active.filter((d) => licenceCompliance(d) === "Expiring soon").length;
  const pct = (n: number, of: number) => (of ? Math.round((n / of) * 1000) / 10 : 0);
  const kpis: Kpi[] = [
    { id: "licences", label: "Licences valid", actual: pct(valid, active.length), target: 100, unit: "%", better: "higher", decimals: 1, note: `${valid} of ${active.length} active drivers · ${expiringSoon} expire within ${SOON_DAYS} days` },
    { id: "assigned", label: "Vehicles with a driver", actual: pct(assignedVehicles, rec.vehicles.length), target: 100, unit: "%", better: "higher", decimals: 1, note: `${assignedVehicles} of ${rec.vehicles.length} vehicles` },
    { id: "active", label: "Drivers available", actual: pct(active.length, rec.drivers.length), target: 100, unit: "%", better: "higher", decimals: 1, note: `${rec.drivers.length - active.length} on leave or suspended` },
  ];

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Workforce / Drivers"
        title="Drivers and compliance"
        sub="Who drives which vehicle, their licence details and whether their documents are in order. From the driver records your team keeps."
        actions={
          <Link href="/dashboard/records?tab=drivers" className="inline-flex min-h-[36px] items-center rounded-md border border-ops-line bg-ops-panel px-3 text-[13px] font-semibold text-ops-ink hover:bg-ops-canvas">
            Manage drivers
          </Link>
        }
      />
      {rec.loading ? (
        <Empty>Loading drivers…</Empty>
      ) : rec.drivers.length === 0 ? (
        <Panel>
          <Empty>
            No drivers recorded yet.{" "}
            <Link href="/dashboard/records?tab=drivers" className="font-semibold text-ops-blue hover:underline">
              Add your drivers
            </Link>{" "}
            to see their compliance here.
          </Empty>
        </Panel>
      ) : (
        <>
          <KpiStrip kpis={kpis} />
          <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
            <Panel
              eyebrow="Driver roster"
              title={`${rows.length} driver${rows.length === 1 ? "" : "s"}`}
              actions={<Segmented label="Filter drivers" value={filter} options={FILTERS} onChange={setFilter} />}
              flush
            >
              {rows.length === 0 ? (
                <Empty>No drivers match this filter.</Empty>
              ) : (
                <Table head={["Driver", "Licence", "Documents", "Status", "Vehicle"]} minWidth={640}>
                  {rows.map((d) => {
                    const isSel = d.id === selected;
                    return (
                      <tr key={d.id} className={isSel ? "bg-ops-bluesoft/50" : "hover:bg-ops-canvas/70"}>
                        <Td>
                          <button type="button" onClick={() => setSelected(d.id)} className="text-left">
                            <span className="block font-semibold text-ops-ink hover:text-ops-blue">{d.full_name}</span>
                            <span className="block text-[12px] text-ops-muted">{d.phone ?? "No phone"}</span>
                          </button>
                        </Td>
                        <Td>
                          <span className="tnum block font-mono text-[12px] text-ops-ink">{d.licence_number ?? "—"}</span>
                          <LicenceLine d={d} />
                        </Td>
                        <Td><Pill tone={COMPLIANCE_TONE[licenceCompliance(d)]}>{licenceCompliance(d)}</Pill></Td>
                        <Td><Pill tone={STATUS_TONE[d.employment_status] ?? "neutral"}>{label(d.employment_status)}</Pill></Td>
                        <Td>{d.vehicle_registration ? <span className="tnum font-semibold">{d.vehicle_registration}</span> : <span className="text-ops-faint">—</span>}</Td>
                      </tr>
                    );
                  })}
                </Table>
              )}
            </Panel>

            <Panel eyebrow="Selected driver" title={sel ? sel.full_name : "No driver selected"}>
              {sel ? (
                <DriverDetail
                  d={sel}
                  fuel={selFuel}
                  vehicleLabel={selVehicle ? `${selVehicle.registration}${selVehicle.name ? ` · ${selVehicle.name}` : ""}` : null}
                  live={selLive ? { status: STATUS_LABEL[selLive.status], speed: kmh(selLive.speed_kmh), road: selLive.road ?? null, onRoad: onRoadNow(selLive) } : undefined}
                />
              ) : (
                <p className="text-[13px] text-ops-muted">Pick a driver in the roster.</p>
              )}
            </Panel>
          </div>

          <Panel eyebrow="Assignment" title="Vehicle and driver assigned" sub="Each vehicle with the driver responsible for it, and what the vehicle is doing now." flush>
            <Table head={["Vehicle", "Driver", "Documents", "Now", "Speed"]} minWidth={640}>
              {rec.vehicles.map((v) => {
                const d = rec.driverByVehicle.get(v.id);
                const lv = liveById.get(v.id);
                return (
                  <tr key={v.id}>
                    <Td>
                      <span className="tnum block font-semibold text-ops-ink">{v.registration}</span>
                      <span className="block text-[12px] text-ops-muted">{v.name}</span>
                    </Td>
                    <Td>
                      {d ? (
                        <button type="button" onClick={() => setSelected(d.id)} className="font-semibold text-ops-blue hover:underline">
                          {d.full_name}
                        </button>
                      ) : (
                        <Pill tone="bad">Unassigned</Pill>
                      )}
                    </Td>
                    <Td>{d ? <Pill tone={COMPLIANCE_TONE[licenceCompliance(d)]}>{licenceCompliance(d)}</Pill> : "—"}</Td>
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
        </>
      )}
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
