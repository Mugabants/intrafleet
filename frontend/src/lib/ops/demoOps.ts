// SAMPLE operations data for the demo platform: drivers, trips, maintenance, fuel, alerts and expenses.
// Trackers report position, speed and ignition only. Everything in this file is generated, keyed to the
// real vehicle list (so registrations match the live map) and seeded by date, so figures stay the same
// through a day. Replace each section with real records as they are connected (DEVELOPMENT_CHECKLIST.md).

export type VehicleRef = { id: string; registration: string; name: string | null };
export type VehicleKind = "heavy" | "light" | "bike";

export type Kpi = {
  id: string;
  label: string;
  actual: number;
  target: number;
  unit: "%" | "USD/km" | "h" | "min" | "L/100km" | "count" | "USD";
  better: "higher" | "lower";
  decimals?: number;
  /** what the number counts, shown under the reading */
  note?: string;
};

export type Compliance = "Compliant" | "Expiring soon" | "Non-compliant";
export type DriverCheck = { label: string; ok: boolean; expires: Date | null };
export type Driver = {
  id: string;
  name: string;
  idNumber: string;
  phone: string;
  licenceNumber: string;
  licenceClass: string;
  licenceExpiry: Date;
  checks: DriverCheck[];
  compliance: Compliance;
  compliancePct: number;
  vehicleId: string | null;
  status: "On duty" | "Off duty" | "On leave";
  safetyScore: number;
  hoursThisWeek: number;
};

export type TripStatus = "Scheduled" | "In progress" | "Completed";
export type Trip = {
  id: string;
  vehicleId: string;
  registration: string;
  driver: string;
  from: string;
  to: string;
  departs: Date;
  plannedArrival: Date;
  arrived: Date | null;
  status: TripStatus;
  delayMin: number;
  stops: number;
  delivered: number;
  failed: number;
  distanceKm: number;
};

export type ServiceState = "Available" | "Due soon" | "Overdue" | "In workshop";
export type MaintenanceRow = {
  vehicleId: string;
  registration: string;
  name: string | null;
  kind: VehicleKind;
  odometerKm: number;
  intervalKm: number;
  nextDueKm: number;
  kmToService: number;
  state: ServiceState;
  workshop: { reason: string; since: Date; eta: Date } | null;
  downtimeHoursMtd: number;
  lastService: Date;
};

export type FuelDay = { date: Date; litres: number; km: number; cost: number; idleHours: number; idleLitres: number; engineHours: number };
export type Expense = { category: string; actual: number; budget: number };
export type Alert = {
  id: string;
  time: Date;
  severity: "High" | "Low";
  type: string;
  registration: string;
  detail: string;
  status: "Open" | "Acknowledged" | "Resolved";
};
export type TrendPoint = { date: Date; onTime: number; availability: number; utilization: number; deliverySuccess: number; costPerKm: number; idlePct: number };

export const FUEL_PRICE_USD = 1.55; // assumed diesel price per litre, for sample costs
const DAY = 86_400_000;

// ---------- deterministic randomness ----------
function hashStr(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return h >>> 0;
}
function rng(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const between = (r: () => number, lo: number, hi: number) => lo + (hi - lo) * r();
const pick = <T,>(r: () => number, xs: readonly T[]): T => xs[Math.floor(r() * xs.length)]!;
const round = (n: number, d = 0) => Math.round(n * 10 ** d) / 10 ** d;
const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate());

export function vehicleKind(v: VehicleRef): VehicleKind {
  const n = `${v.name ?? ""}`.toLowerCase();
  if (/truck|isuzu|tipper|lorry|horse|trailer/.test(n)) return "heavy";
  if (/bike|motor/.test(n)) return "bike";
  return "light";
}

const NAMES = [
  "Tendai Moyo", "Rudo Chikore", "Farai Ncube", "Tatenda Mutasa", "Nyasha Dube", "Blessing Sibanda",
  "Kudzai Mapfumo", "Tafadzwa Chirwa", "Chipo Ndlovu", "Simbarashe Gumbo", "Rumbidzai Mhlanga", "Tinashe Banda",
];
const PLACES = [
  "Msasa depot", "Workington", "Southerton", "Graniteside", "Borrowdale", "Avondale", "Belvedere",
  "Waterfalls", "Eastlea", "Mbare", "Chitungwiza", "Ruwa", "Norton", "Harare CBD",
];
const WORKSHOP_REASONS = ["Brake pads and discs", "Clutch replacement", "Scheduled 15,000 km service", "Suspension bushes", "Tyre replacement"];

function idNumber(r: () => number) {
  const district = pick(r, ["63", "08", "29", "42", "75"]);
  const digits = String(Math.floor(between(r, 100000, 999999)));
  const letter = pick(r, ["A", "D", "K", "M", "R", "S", "T", "W"]);
  return `${district}-${digits} ${letter} ${pick(r, ["03", "13", "27", "42", "50"])}`;
}

/** Everything the ops pages show, for one point in time. */
export function buildOps(vehicles: VehicleRef[], now: Date = new Date()) {
  const today = startOfDay(now);
  const dayKey = Math.floor(today.getTime() / DAY);
  const vs = vehicles.slice().sort((a, b) => a.registration.localeCompare(b.registration));
  const kinds = new Map(vs.map((v) => [v.id, vehicleKind(v)]));

  // ---------- drivers + assignment ----------
  const driverCount = Math.max(vs.length + 2, 6);
  const drivers: Driver[] = Array.from({ length: driverCount }, (_, i) => {
    const r = rng(hashStr(`driver-${i}`));
    const v = vs[i] ?? null;
    const kind = v ? kinds.get(v.id)! : "light";
    const licenceClass = kind === "heavy" ? "Class 1 (heavy)" : kind === "bike" ? "Class 3 (motorcycle)" : "Class 4 (light)";
    // expiry spread: most valid, a few expiring soon, one expired
    const licenceExpiry = new Date(today.getTime() + (i === 3 ? -12 : i === 6 ? 19 : between(r, 120, 1400)) * DAY);
    const ddcExpiry = new Date(today.getTime() + (i === 5 ? 24 : between(r, 60, 900)) * DAY);
    const medicalExpiry = new Date(today.getTime() + (i === 8 ? -40 : between(r, 45, 700)) * DAY);
    const checks: DriverCheck[] = [
      { label: "Driver's licence", ok: licenceExpiry > today, expires: licenceExpiry },
      { label: "Defensive driving certificate", ok: ddcExpiry > today, expires: ddcExpiry },
      ...(kind === "heavy" ? [{ label: "Medical certificate", ok: medicalExpiry > today, expires: medicalExpiry }] : []),
      { label: "Company induction", ok: i !== 9, expires: null },
    ];
    const passed = checks.filter((c) => c.ok).length;
    const soon = checks.some((c) => c.ok && c.expires && c.expires.getTime() - today.getTime() < 30 * DAY);
    return {
      id: `drv-${i + 1}`,
      name: NAMES[i % NAMES.length]!,
      idNumber: idNumber(r),
      phone: `+263 7${Math.floor(between(r, 1, 9))} ${Math.floor(between(r, 100, 999))} ${Math.floor(between(r, 1000, 9999))}`,
      licenceNumber: `${Math.floor(between(r, 100000, 999999))}${pick(r, ["A", "B", "C", "H"])}`,
      licenceClass,
      licenceExpiry,
      checks,
      compliance: passed < checks.length ? "Non-compliant" : soon ? "Expiring soon" : "Compliant",
      compliancePct: round((passed / checks.length) * 100),
      vehicleId: v?.id ?? null,
      status: v ? "On duty" : i % 2 ? "Off duty" : "On leave",
      safetyScore: Math.round(between(r, 72, 98)),
      hoursThisWeek: round(between(r, 22, 49), 1),
    };
  });
  const driverOf = new Map(drivers.filter((d) => d.vehicleId).map((d) => [d.vehicleId!, d]));

  // ---------- maintenance ----------
  const maintenance: MaintenanceRow[] = vs.map((v, i) => {
    const r = rng(hashStr(`maint-${v.id}`));
    const kind = kinds.get(v.id)!;
    const intervalKm = kind === "heavy" ? 15000 : kind === "bike" ? 5000 : 10000;
    const odometerKm = Math.round(between(r, 40000, 260000));
    // position in the service cycle decides the state; a couple of fixed cases keep every state visible
    const cycle = i === 2 ? 1.04 : i === 5 ? 0.93 : between(r, 0.1, 0.85);
    const lastServiceKm = odometerKm - Math.round(intervalKm * cycle);
    const nextDueKm = lastServiceKm + intervalKm;
    const kmToService = nextDueKm - odometerKm;
    const inWorkshop = i === vs.length - 2 && vs.length > 3;
    const state: ServiceState = inWorkshop ? "In workshop" : kmToService < 0 ? "Overdue" : kmToService < intervalKm * 0.1 ? "Due soon" : "Available";
    const since = new Date(now.getTime() - between(r, 6, 40) * 3600_000);
    return {
      vehicleId: v.id,
      registration: v.registration,
      name: v.name,
      kind,
      odometerKm,
      intervalKm,
      nextDueKm,
      kmToService,
      state,
      workshop: inWorkshop ? { reason: pick(r, WORKSHOP_REASONS), since, eta: new Date(since.getTime() + 52 * 3600_000) } : null,
      downtimeHoursMtd: round(inWorkshop ? (now.getTime() - since.getTime()) / 3600_000 + between(r, 0, 6) : between(r, 0, 3.5), 1),
      lastService: new Date(today.getTime() - between(r, 20, 140) * DAY),
    };
  });

  // ---------- trips today ----------
  const trips: Trip[] = [];
  vs.forEach((v, i) => {
    const m = maintenance[i]!;
    if (m.state === "In workshop") return;
    const r = rng(hashStr(`trips-${v.id}-${dayKey}`));
    const kind = kinds.get(v.id)!;
    const driver = driverOf.get(v.id)?.name ?? "Unassigned";
    // A rolling shift that started a few hours before now, so the demo always has trips under way.
    const hourStart = Math.floor(now.getTime() / 3600_000) * 3600_000;
    let t = hourStart - 3 * 3600_000 + between(r, 0, 1.6) * 3600_000;
    const n = kind === "heavy" ? 2 : 3;
    for (let k = 0; k < n; k++) {
      const durMin = kind === "heavy" ? between(r, 110, 200) : between(r, 45, 110);
      const departs = new Date(t);
      const plannedArrival = new Date(t + durMin * 60_000);
      const delayMin = r() < 0.12 ? Math.round(between(r, 12, 55)) : Math.round(between(r, -6, 8));
      const actualArrival = new Date(plannedArrival.getTime() + delayMin * 60_000);
      const status: TripStatus = now < departs ? "Scheduled" : now < actualArrival ? "In progress" : "Completed";
      const stops = kind === "heavy" ? Math.round(between(r, 2, 5)) : Math.round(between(r, 4, 11));
      const failed = status === "Completed" && r() < 0.25 ? 1 : 0;
      const from = k === 0 ? "Msasa depot" : trips[trips.length - 1]?.to ?? "Msasa depot";
      let to = pick(r, PLACES);
      if (to === from) to = "Harare CBD";
      // live delay so far for trips under way
      const runningLate = status === "In progress" && now > plannedArrival ? Math.round((now.getTime() - plannedArrival.getTime()) / 60_000) : 0;
      trips.push({
        id: `RT-${(hashStr(`${v.id}${dayKey}${k}`) % 9000) + 1000}`,
        vehicleId: v.id,
        registration: v.registration,
        driver,
        from,
        to,
        departs,
        plannedArrival,
        arrived: status === "Completed" ? actualArrival : null,
        status,
        delayMin: status === "Completed" ? delayMin : status === "In progress" ? Math.max(runningLate, delayMin > 10 ? delayMin : 0) : 0,
        stops,
        delivered: status === "Completed" ? stops - failed : status === "In progress" ? Math.floor(stops / 2) : 0,
        failed,
        distanceKm: Math.round(durMin * (kind === "heavy" ? 0.55 : 0.6)),
      });
      t = actualArrival.getTime() + between(r, 25, 70) * 60_000;
    }
  });
  trips.sort((a, b) => a.departs.getTime() - b.departs.getTime());

  // ---------- fuel: last 30 days ----------
  const fuelDays: FuelDay[] = Array.from({ length: 30 }, (_, d) => {
    const date = new Date(today.getTime() - (29 - d) * DAY);
    const r = rng(hashStr(`fuel-${Math.floor(date.getTime() / DAY)}`));
    let litres = 0, km = 0, idleHours = 0, idleLitres = 0, engineHours = 0;
    const weekend = date.getDay() === 0 || date.getDay() === 6;
    for (const v of vs) {
      const kind = kinds.get(v.id)!;
      if (r() < (weekend ? 0.55 : 0.1)) continue; // parked that day
      const dkm = kind === "heavy" ? between(r, 170, 320) : kind === "bike" ? between(r, 60, 120) : between(r, 90, 210);
      const per100 = kind === "heavy" ? between(r, 30, 36) : kind === "bike" ? between(r, 3, 4) : between(r, 10, 13);
      const idle = kind === "heavy" ? between(r, 0.4, 1.4) : between(r, 0.15, 0.75);
      const burn = kind === "heavy" ? 2.8 : kind === "bike" ? 0.3 : 0.9;
      km += dkm;
      litres += (dkm * per100) / 100 + idle * burn;
      idleHours += idle;
      idleLitres += idle * burn;
      engineHours += dkm / 38 + idle;
    }
    return { date, litres: round(litres, 1), km: Math.round(km), cost: round(litres * FUEL_PRICE_USD, 2), idleHours: round(idleHours, 1), idleLitres: round(idleLitres, 1), engineHours: round(engineHours, 1) };
  });

  // ---------- month to date ----------
  const monthStart = new Date(today.getFullYear(), today.getMonth(), 1);
  const daysInMonth = new Date(today.getFullYear(), today.getMonth() + 1, 0).getDate();
  const share = today.getDate() / daysInMonth;
  const mtd = fuelDays.filter((f) => f.date >= monthStart);
  const fuelMtd = mtd.reduce((s, f) => s + f.cost, 0);
  const kmMtd = mtd.reduce((s, f) => s + f.km, 0);
  const er = rng(hashStr(`exp-${today.getFullYear()}-${today.getMonth()}`));
  const scale = Math.max(vs.length, 1) / 8;
  const expenses: Expense[] = [
    { category: "Fuel", actual: round(fuelMtd), budget: round(fuelMtd * between(er, 0.92, 1.06)) },
    { category: "Maintenance & repairs", actual: round(between(er, 2600, 4200) * scale * share), budget: round(3400 * scale * share) },
    { category: "Tyres", actual: round(between(er, 600, 1500) * scale * share), budget: round(1100 * scale * share) },
    { category: "Tolls & permits", actual: round(between(er, 300, 520) * scale * share), budget: round(450 * scale * share) },
    { category: "Insurance", actual: round(1900 * scale * share), budget: round(1900 * scale * share) },
    { category: "Driver allowances", actual: round(between(er, 1300, 1800) * scale * share), budget: round(1600 * scale * share) },
  ];
  const expensesTotal = expenses.reduce((s, e) => s + e.actual, 0);
  const budgetTotal = expenses.reduce((s, e) => s + e.budget, 0);

  // ---------- alerts (last 24 h) ----------
  const ar = rng(hashStr(`alerts-${dayKey}`));
  const alertTemplates: { type: string; severity: "High" | "Low"; detail: (reg: string) => string }[] = [
    { type: "Speeding", severity: "High", detail: () => `${Math.round(between(ar, 102, 124))} km/h in an 80 km/h zone` },
    { type: "Harsh braking", severity: "Low", detail: () => "Deceleration above 0.45 g" },
    { type: "Excessive idling", severity: "Low", detail: () => `${Math.round(between(ar, 22, 58))} min idling with ignition on` },
    { type: "Geofence exit", severity: "High", detail: () => "Left the Harare operating area outside a planned trip" },
    { type: "Tracker offline", severity: "High", detail: () => "No report for over 3 hours" },
    { type: "Harsh cornering", severity: "Low", detail: () => "Lateral force above 0.4 g" },
    { type: "Unplanned movement", severity: "High", detail: () => "Ignition on with no trip planned" },
  ];
  const alerts: Alert[] = Array.from({ length: Math.min(12, vs.length + 4) }, (_, i) => {
    const tpl = pick(ar, alertTemplates);
    const v = pick(ar, vs.length ? vs : [{ id: "x", registration: "—", name: null }]);
    const time = new Date(now.getTime() - between(ar, 5, 23 * 60) * 60_000);
    return {
      id: `AL-${2400 + i}`,
      time,
      severity: tpl.severity,
      type: tpl.type,
      registration: v.registration,
      detail: tpl.detail(v.registration),
      status: now.getTime() - time.getTime() > 6 * 3600_000 ? "Resolved" : ar() < 0.5 ? "Open" : "Acknowledged",
    };
  });
  for (const m of maintenance.filter((x) => x.state === "Overdue")) {
    alerts.push({ id: `AL-S${m.registration.replace(/\W/g, "")}`, time: new Date(now.getTime() - 3600_000), severity: "High", type: "Service overdue", registration: m.registration, detail: `${Math.abs(m.kmToService).toLocaleString()} km past the service interval`, status: "Open" });
  }
  for (const d of drivers.filter((x) => x.compliance !== "Compliant" && x.vehicleId)) {
    alerts.push({ id: `AL-D${d.id}`, time: new Date(now.getTime() - 2 * 3600_000), severity: d.compliance === "Non-compliant" ? "High" : "Low", type: "Driver compliance", registration: vs.find((v) => v.id === d.vehicleId)?.registration ?? "—", detail: `${d.name}: ${d.checks.filter((c) => !c.ok).map((c) => c.label).join(", ") || "document expiring within 30 days"}`, status: "Open" });
  }
  alerts.sort((a, b) => b.time.getTime() - a.time.getTime());

  // ---------- 30-day trends ----------
  const trends: TrendPoint[] = fuelDays.map((f, i) => {
    const r = rng(hashStr(`trend-${Math.floor(f.date.getTime() / DAY)}`));
    const drift = i / 29; // gentle improvement over the month
    return {
      date: f.date,
      onTime: round(between(r, 86, 95) + drift * 2, 1),
      availability: round(between(r, 90, 98), 1),
      utilization: round(between(r, 62, 82) + drift * 3, 1),
      deliverySuccess: round(between(r, 95.5, 99.4), 1),
      costPerKm: round(f.km ? f.cost / f.km + between(r, 0.17, 0.23) : 0, 3),
      idlePct: round(f.engineHours ? (f.idleHours / f.engineHours) * 100 : 0, 1),
    };
  });

  // ---------- headline KPIs ----------
  const completed = trips.filter((t) => t.status === "Completed");
  const onTimeTrips = completed.filter((t) => t.delayMin <= 10).length;
  const delivered = completed.reduce((s, t) => s + t.delivered, 0);
  const failed = completed.reduce((s, t) => s + t.failed, 0);
  const available = maintenance.filter((m) => m.state === "Available" || m.state === "Due soon").length;
  const last7 = fuelDays.slice(-7);
  const idle7 = last7.reduce((s, f) => s + f.idleHours, 0);
  const eng7 = last7.reduce((s, f) => s + f.engineHours, 0);
  const compliant = drivers.filter((d) => d.vehicleId && d.compliance !== "Non-compliant").length;
  const assigned = drivers.filter((d) => d.vehicleId).length;
  const downtime = maintenance.reduce((s, m) => s + m.downtimeHoursMtd, 0);
  const lastTrend = trends[trends.length - 1]!;

  const kpis = {
    availability: { id: "availability", label: "Availability", actual: round(vs.length ? (available / vs.length) * 100 : 0, 1), target: 95, unit: "%", better: "higher", decimals: 1, note: `${available} of ${vs.length} vehicles maintained and ready` },
    onTime: { id: "onTime", label: "On-time arrivals", actual: round(completed.length ? (onTimeTrips / completed.length) * 100 : lastTrend.onTime, 1), target: 92, unit: "%", better: "higher", decimals: 1, note: `${onTimeTrips} of ${completed.length} completed trips within 10 min` },
    deliverySuccess: { id: "deliverySuccess", label: "Delivery success", actual: round(delivered + failed ? (delivered / (delivered + failed)) * 100 : lastTrend.deliverySuccess, 1), target: 98, unit: "%", better: "higher", decimals: 1, note: `${delivered} delivered, ${failed} failed today` },
    utilization: { id: "utilization", label: "Fleet utilization", actual: lastTrend.utilization, target: 75, unit: "%", better: "higher", decimals: 1, note: "Engine-on hours vs planned shift hours" },
    idle: { id: "idle", label: "Idle exposure", actual: round(eng7 ? (idle7 / eng7) * 100 : 0, 1), target: 12, unit: "%", better: "lower", decimals: 1, note: `${round(idle7, 1)} idle hours in 7 days` },
    costPerKm: { id: "costPerKm", label: "Operating cost", actual: round(kmMtd ? expensesTotal / kmMtd : 0, 2), target: 0.62, unit: "USD/km", better: "lower", decimals: 2, note: "All expenses per km, month to date" },
    compliance: { id: "compliance", label: "Driver compliance", actual: round(assigned ? (compliant / assigned) * 100 : 0, 1), target: 100, unit: "%", better: "higher", decimals: 1, note: `${compliant} of ${assigned} assigned drivers fully documented` },
    budget: { id: "budget", label: "Spend vs budget", actual: round(budgetTotal ? (expensesTotal / budgetTotal) * 100 : 0, 1), target: 100, unit: "%", better: "lower", decimals: 1, note: `USD ${Math.round(expensesTotal).toLocaleString()} of ${Math.round(budgetTotal).toLocaleString()} budget` },
    downtime: { id: "downtime", label: "Downtime", actual: round(downtime, 1), target: 48, unit: "h", better: "lower", decimals: 1, note: "Vehicle hours off the road, month to date" },
    highAlerts: { id: "highAlerts", label: "High alerts", actual: alerts.filter((a) => a.severity === "High" && a.status !== "Resolved").length, target: 3, unit: "count", better: "lower", note: "Open or acknowledged, last 24 h" },
  } satisfies Record<string, Kpi>;

  return { now, vehicles: vs, kinds, drivers, driverOf, trips, maintenance, fuelDays, expenses, expensesTotal, budgetTotal, kmMtd, alerts, trends, kpis };
}

export type Ops = ReturnType<typeof buildOps>;
