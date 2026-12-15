"use client";
// Figures worked out from the records the team enters (Records page), for the Drivers, Maintenance and Fuel
// pages, the sidebar badges and search. Nothing here is generated.
import { useMemo } from "react";
import type { LiveVehicle } from "@/lib/api";
import type { Kpi } from "@/lib/ops/demoOps";
import {
  label, useDrivers, useExpenses, useFuelLog, useMaintenance, useVehicles,
  type DriverRec, type ExpenseRec, type FuelRec, type MaintRec, type VehicleRec,
} from "@/lib/records";

const DAY = 86_400_000;
export const SOON_DAYS = 30;

export type Compliance = "Compliant" | "Expiring soon" | "Non-compliant" | "Not recorded";

const startOfToday = () => {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  return d;
};
export const dateOnly = (iso: string) => new Date(`${iso}T00:00:00`);

/** Licence state from the expiry date on file. */
export function licenceCompliance(d: DriverRec, today = startOfToday()): Compliance {
  if (!d.licence_expiry) return "Not recorded";
  const days = (dateOnly(d.licence_expiry).getTime() - today.getTime()) / DAY;
  return days < 0 ? "Non-compliant" : days <= SOON_DAYS ? "Expiring soon" : "Compliant";
}

export type ServiceState = "Available" | "Due soon" | "Overdue" | "In workshop" | "No schedule";
export type ServiceRow = {
  vehicle: VehicleRec;
  state: ServiceState;
  odometerKm: number | null;
  nextDueKm: number | null;
  nextDueOn: string | null;
  kmLeft: number | null;
  daysLeft: number | null;
  /** share of the service interval used (0..1+), when the last job recorded both odometer and next-due km */
  used: number | null;
  lastService: MaintRec | null;
  openJob: MaintRec | null;
};

const DUE_SOON_KM = 1000;
const DUE_SOON_DAYS = 14;

export function serviceRows(vehicles: VehicleRec[], jobs: MaintRec[], today = startOfToday()): ServiceRow[] {
  return vehicles.map((v) => {
    const mine = jobs.filter((j) => j.vehicle_id === v.id); // newest first from the API
    const openJob = mine.find((j) => j.status === "in_workshop") ?? null;
    const lastService = mine.find((j) => j.status === "completed") ?? null;
    // the most recent completed job that set a next due point drives the schedule
    const plan = mine.find((j) => j.status === "completed" && (j.next_due_km != null || j.next_due_on)) ?? null;
    const odometerKm = v.odometer_km;
    const nextDueKm = plan?.next_due_km ?? null;
    const nextDueOn = plan?.next_due_on ?? null;
    const kmLeft = nextDueKm != null && odometerKm != null ? nextDueKm - odometerKm : null;
    const daysLeft = nextDueOn ? Math.round((dateOnly(nextDueOn).getTime() - today.getTime()) / DAY) : null;
    const used =
      nextDueKm != null && plan?.odometer_km != null && odometerKm != null && nextDueKm > plan.odometer_km
        ? (odometerKm - plan.odometer_km) / (nextDueKm - plan.odometer_km)
        : null;
    let state: ServiceState;
    if (openJob || v.status === "in_workshop") state = "In workshop";
    else if (!plan) state = "No schedule";
    else if ((kmLeft != null && kmLeft < 0) || (daysLeft != null && daysLeft < 0)) state = "Overdue";
    else if ((kmLeft != null && kmLeft <= DUE_SOON_KM) || (daysLeft != null && daysLeft <= DUE_SOON_DAYS)) state = "Due soon";
    else state = "Available";
    return { vehicle: v, state, odometerKm, nextDueKm, nextDueOn, kmLeft, daysLeft, used, lastService, openJob };
  });
}

export type Efficiency = { vehicle: VehicleRec; litres: number; km: number; lPer100: number | null };

/** Fill-to-fill fuel use: litres bought after the first odometer reading, over the km between first and last
 * reading. Needs at least two refuels with odometer readings. */
export function fuelEfficiency(vehicles: VehicleRec[], fuel: FuelRec[], since?: Date): Efficiency[] {
  return vehicles.map((v) => {
    const fills = fuel
      .filter((f) => f.vehicle_id === v.id && f.odometer_km != null && (!since || new Date(f.occurred_at) >= since))
      .sort((a, b) => a.odometer_km! - b.odometer_km!);
    if (fills.length < 2) return { vehicle: v, litres: 0, km: 0, lPer100: null };
    const km = fills[fills.length - 1]!.odometer_km! - fills[0]!.odometer_km!;
    const litres = fills.slice(1).reduce((s, f) => s + f.litres, 0);
    return { vehicle: v, litres, km, lPer100: km > 0 ? (litres / km) * 100 : null };
  });
}

/** Everything the record-backed pages need, from one set of cached queries. */
export function useFleetRecords() {
  const vehicles = useVehicles();
  const drivers = useDrivers();
  const maintenance = useMaintenance();
  const fuel = useFuelLog();
  const expenses = useExpenses();
  return useMemo(() => {
    const vs = vehicles.data ?? [];
    const ds = drivers.data ?? [];
    const driverByVehicle = new Map(ds.filter((d) => d.vehicle_id).map((d) => [d.vehicle_id!, d]));
    const service = serviceRows(vs, maintenance.data ?? []);
    return {
      loading: vehicles.isLoading || drivers.isLoading || maintenance.isLoading || fuel.isLoading,
      error: vehicles.error ?? drivers.error ?? maintenance.error ?? fuel.error,
      vehicles: vs,
      drivers: ds,
      driverByVehicle,
      maintenance: maintenance.data ?? [],
      fuel: fuel.data ?? [],
      expenses: expenses.data ?? [],
      service,
      nonCompliant: ds.filter((d) => d.employment_status === "active" && licenceCompliance(d) === "Non-compliant").length,
      workshopOrOverdue: service.filter((r) => r.state === "Overdue" || r.state === "In workshop").length,
    };
  }, [vehicles.data, drivers.data, maintenance.data, fuel.data, expenses.data, vehicles.isLoading, drivers.isLoading, maintenance.isLoading, fuel.isLoading, vehicles.error, drivers.error, maintenance.error, fuel.error]);
}

export type FleetRecords = ReturnType<typeof useFleetRecords>;

const pct = (a: number, b: number) => (b ? Math.round((a / b) * 1000) / 10 : 0);
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** The headline readings for Overview and Reports, all from records. */
export function fleetKpis(rec: Pick<FleetRecords, "vehicles" | "drivers" | "service" | "fuel">) {
  const m = rec.service;
  const n = m.length;
  const count = (st: ServiceState) => m.filter((x) => x.state === st).length;
  const available = m.filter((x) => x.state !== "In workshop" && x.state !== "Overdue").length;
  const scheduled = m.filter((x) => x.state !== "No schedule");
  const onTime = scheduled.filter((x) => x.state !== "Overdue").length;

  const active = rec.drivers.filter((d) => d.employment_status === "active");
  const lic = active.map((d) => licenceCompliance(d));
  const valid = lic.filter((c) => c === "Compliant" || c === "Expiring soon").length;
  const assigned = rec.vehicles.filter((v) => v.assigned_driver_id).length;

  const today = startOfToday();
  const docsOk = rec.vehicles.filter((v) =>
    [v.insurance_expiry, v.licence_expiry].every((d) => d != null && dateOnly(d) >= today),
  ).length;

  const eff = fuelEfficiency(rec.vehicles, rec.fuel, new Date(Date.now() - 90 * DAY)).filter((e) => e.lPer100 != null);
  const withBase = eff.filter((e) => e.vehicle.baseline_l_per_100km);
  const litres = withBase.reduce((s, e) => s + e.litres, 0);
  const km = withBase.reduce((s, e) => s + e.km, 0);
  // expected use weighted by each vehicle's distance, so a long-haul truck counts for more than a pool car
  const expected = km ? withBase.reduce((s, e) => s + e.vehicle.baseline_l_per_100km! * e.km, 0) / km : 0;

  const kpis = {
    availability: { id: "availability", label: "Fleet available", actual: pct(available, n), target: 95, unit: "%", better: "higher", decimals: 1, note: `${available} of ${n} vehicles not overdue or in the workshop` },
    onSchedule: scheduled.length
      ? { id: "serviced", label: "Serviced on schedule", actual: pct(onTime, scheduled.length), target: 100, unit: "%", better: "higher", decimals: 1, note: `${count("Overdue")} overdue · ${count("No schedule")} with no next service recorded` }
      : { id: "serviced", label: "Vehicles with a service plan", actual: 0, target: 100, unit: "%", better: "higher", decimals: 1, note: "Log a completed service with the next due km or date" },
    licences: { id: "licences", label: "Driver licences valid", actual: pct(valid, active.length), target: 100, unit: "%", better: "higher", decimals: 1, note: `${valid} of ${active.length} active drivers · ${lic.filter((c) => c === "Expiring soon").length} expire within ${SOON_DAYS} days` },
    assigned: { id: "assigned", label: "Vehicles with a driver", actual: pct(assigned, rec.vehicles.length), target: 100, unit: "%", better: "higher", decimals: 1, note: `${assigned} of ${rec.vehicles.length} vehicles` },
    documents: { id: "documents", label: "Vehicle papers valid", actual: pct(docsOk, rec.vehicles.length), target: 100, unit: "%", better: "higher", decimals: 1, note: `Insurance and licence in date on ${docsOk} of ${rec.vehicles.length} vehicles` },
    fuel: km
      ? { id: "fuel", label: "Fuel use vs expected", actual: Math.round(((litres / km) * 100) * 10) / 10, target: Math.round(expected * 10) / 10, unit: "L/100km", better: "lower", decimals: 1, note: `Fill-to-fill over 90 days, ${plural(withBase.length, "vehicle")}` }
      : { id: "fuel", label: "Vehicles with a fuel reading", actual: pct(eff.length, rec.vehicles.length), target: 100, unit: "%", better: "higher", decimals: 1, note: "Needs two refuels with odometer readings and an expected L/100 km" },
  } satisfies Record<string, Kpi>;
  return kpis as Record<keyof typeof kpis, Kpi>;
}

export type Severity = "High" | "Low";
export type FleetException = {
  id: string;
  severity: Severity;
  kind: string;
  subject: string;
  detail: string;
  /** when it happened or falls due, for sorting and display */
  when: Date | null;
  href: string;
};

const fmt = (d: Date) => d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
const OFFLINE_MIN = 60;

/** Things someone should act on, worked out from records (and tracker state when given). High = act now. */
export function fleetExceptions(rec: Pick<FleetRecords, "vehicles" | "drivers" | "service">, live: LiveVehicle[] = []): FleetException[] {
  const out: FleetException[] = [];
  const today = startOfToday();
  const days = (d: Date) => Math.round((d.getTime() - today.getTime()) / DAY);

  for (const r of rec.service) {
    const reg = r.vehicle.registration;
    if (r.state === "Overdue") {
      const parts = [r.kmLeft != null && r.kmLeft < 0 ? `${(-r.kmLeft).toLocaleString("en-US")} km over` : null, r.daysLeft != null && r.daysLeft < 0 ? plural(-r.daysLeft, "day") + " late" : null].filter(Boolean);
      out.push({ id: `svc-${r.vehicle.id}`, severity: "High", kind: "Service overdue", subject: reg, detail: parts.join(" · "), when: r.nextDueOn ? dateOnly(r.nextDueOn) : null, href: "/dashboard/maintenance" });
    } else if (r.state === "Due soon") {
      const parts = [r.kmLeft != null ? `${r.kmLeft.toLocaleString("en-US")} km left` : null, r.daysLeft != null ? `due ${fmt(dateOnly(r.nextDueOn!))}` : null].filter(Boolean);
      out.push({ id: `svc-${r.vehicle.id}`, severity: "Low", kind: "Service due soon", subject: reg, detail: parts.join(" · "), when: r.nextDueOn ? dateOnly(r.nextDueOn) : null, href: "/dashboard/maintenance" });
    } else if (r.state === "In workshop") {
      const since = r.openJob ? dateOnly(r.openJob.performed_on) : null;
      out.push({ id: `ws-${r.vehicle.id}`, severity: "Low", kind: "In the workshop", subject: reg, detail: [r.openJob?.description, since ? `since ${fmt(since)}` : null].filter(Boolean).join(" · "), when: since, href: "/dashboard/maintenance" });
    }
  }

  for (const v of rec.vehicles) {
    for (const [what, iso] of [["Insurance", v.insurance_expiry], ["Vehicle licence", v.licence_expiry]] as const) {
      if (!iso) continue;
      const d = dateOnly(iso);
      const left = days(d);
      if (left < 0) out.push({ id: `${what}-${v.id}`, severity: "High", kind: `${what} expired`, subject: v.registration, detail: `Expired ${fmt(d)}`, when: d, href: "/dashboard/records?tab=vehicles" });
      else if (left <= SOON_DAYS) out.push({ id: `${what}-${v.id}`, severity: "Low", kind: `${what} expiring`, subject: v.registration, detail: `Expires ${fmt(d)}, in ${plural(left, "day")}`, when: d, href: "/dashboard/records?tab=vehicles" });
    }
  }

  for (const d of rec.drivers.filter((x) => x.employment_status === "active")) {
    const c = licenceCompliance(d, today);
    const exp = d.licence_expiry ? dateOnly(d.licence_expiry) : null;
    if (c === "Non-compliant") out.push({ id: `lic-${d.id}`, severity: "High", kind: "Driver licence expired", subject: d.full_name, detail: `Expired ${fmt(exp!)}${d.vehicle_registration ? ` · drives ${d.vehicle_registration}` : ""}`, when: exp, href: "/dashboard/drivers" });
    else if (c === "Expiring soon") out.push({ id: `lic-${d.id}`, severity: "Low", kind: "Driver licence expiring", subject: d.full_name, detail: `Expires ${fmt(exp!)}, in ${plural(days(exp!), "day")}`, when: exp, href: "/dashboard/drivers" });
    else if (c === "Not recorded") out.push({ id: `lic-${d.id}`, severity: "Low", kind: "Licence expiry missing", subject: d.full_name, detail: "No licence expiry date on file", when: null, href: "/dashboard/records?tab=drivers" });
  }

  const now = Date.now();
  for (const v of live) {
    if (v.status !== "offline") continue;
    const last = v.last_device_update ? new Date(v.last_device_update) : null;
    if (last && now - last.getTime() < OFFLINE_MIN * 60_000) continue;
    out.push({ id: `off-${v.vehicle_id}`, severity: "High", kind: "Tracker offline", subject: v.registration, detail: last ? `Last report ${fmt(last)} ${last.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}` : "Has never reported", when: last, href: `/dashboard/live?v=${encodeURIComponent(v.vehicle_id)}` });
  }

  const rank = { High: 0, Low: 1 } as const;
  return out.sort((a, b) => rank[a.severity] - rank[b.severity] || (a.when?.getTime() ?? Infinity) - (b.when?.getTime() ?? Infinity));
}

export type SpendLine = { date: Date; category: string; amount: number; currency: string; registration: string | null };

/** Every recorded cost: priced refuels, maintenance jobs with a cost, and expenses. Never converted between currencies. */
export function spendLines(rec: { fuel: FuelRec[]; maintenance: MaintRec[]; expenses: ExpenseRec[] }): SpendLine[] {
  return [
    ...rec.fuel.filter((f) => f.total_cost != null).map((f) => ({ date: new Date(f.occurred_at), category: "Fuel", amount: f.total_cost!, currency: f.currency, registration: f.registration })),
    ...rec.maintenance.filter((j) => j.cost != null && j.currency).map((j) => ({ date: dateOnly(j.performed_on), category: "Maintenance", amount: j.cost!, currency: j.currency!, registration: j.registration })),
    ...rec.expenses.map((e) => ({ date: dateOnly(e.incurred_on), category: label(e.category), amount: e.amount, currency: e.currency, registration: e.registration })),
  ];
}

/** Totals per currency, with a breakdown by category (largest first). */
export function spendByCurrency(lines: SpendLine[]) {
  const cur = new Map<string, Map<string, number>>();
  for (const l of lines) {
    const m = cur.get(l.currency) ?? new Map<string, number>();
    m.set(l.category, (m.get(l.category) ?? 0) + l.amount);
    cur.set(l.currency, m);
  }
  return [...cur.entries()]
    .map(([currency, m]) => ({
      currency,
      total: [...m.values()].reduce((s, x) => s + x, 0),
      categories: [...m.entries()].map(([category, amount]) => ({ category, amount })).sort((a, b) => b.amount - a.amount),
    }))
    .sort((a, b) => b.total - a.total);
}

export const startOfMonth = (d = new Date(), back = 0) => new Date(d.getFullYear(), d.getMonth() - back, 1);
