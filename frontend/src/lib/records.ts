"use client";
// Real records the team types in (drivers, assignments, fuel, maintenance, expenses), from the API.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Me } from "@/lib/api";

export type VehicleRec = {
  id: string;
  registration: string;
  name: string | null;
  make: string | null;
  model: string | null;
  year: number | null;
  category: string | null;
  vin: string | null;
  fuel_type: string | null;
  tank_capacity_l: number | null;
  baseline_l_per_100km: number | null;
  traccar_device_id: number | null;
  speed_limit_kmh: number | null;
  alert_emails: string[];
  zone_ids: string[];
  sms_number: string | null;
  tracker_sms_status: "sent" | "queued" | "failed" | "no_tracker" | null;
  tracker_sms_at: string | null;
  odometer_km: number | null;
  group_name: string | null;
  insurance_expiry: string | null;
  licence_expiry: string | null;
  status: string;
  assigned_driver_id: string | null;
};

export type DriverStatus = "active" | "on_leave" | "suspended";
export type DriverRec = {
  id: string;
  full_name: string;
  phone: string | null;
  email: string | null;
  licence_number: string | null;
  licence_expiry: string | null;
  employment_status: DriverStatus;
  vehicle_id: string | null;
  vehicle_registration: string | null;
};

export type AssignmentRec = {
  id: string;
  vehicle_id: string;
  registration: string;
  driver_id: string;
  driver_name: string;
  started_at: string;
  ended_at: string | null;
  notes: string | null;
};

export type FuelRec = {
  id: string;
  vehicle_id: string;
  registration: string | null;
  driver_id: string | null;
  driver_name: string | null;
  occurred_at: string;
  litres: number;
  price_per_litre: number | null;
  total_cost: number | null;
  currency: string;
  station: string | null;
  odometer_km: number | null;
  notes: string | null;
};

export const MAINT_KINDS = ["service", "repair", "tyres", "inspection", "other"] as const;
export const MAINT_STATUSES = ["scheduled", "in_workshop", "completed"] as const;
export type MaintRec = {
  id: string;
  vehicle_id: string;
  registration: string | null;
  kind: (typeof MAINT_KINDS)[number];
  status: (typeof MAINT_STATUSES)[number];
  description: string;
  performed_on: string;
  odometer_km: number | null;
  cost: number | null;
  currency: string | null;
  workshop: string | null;
  next_due_on: string | null;
  next_due_km: number | null;
  notes: string | null;
};

export const EXPENSE_CATEGORIES = ["tolls", "insurance", "licensing", "parking", "fines", "tyres", "cleaning", "other"] as const;
export type ExpenseRec = {
  id: string;
  vehicle_id: string | null;
  registration: string | null;
  category: (typeof EXPENSE_CATEGORIES)[number];
  amount: number;
  currency: string;
  incurred_on: string;
  description: string | null;
};

export type TripStatus = "scheduled" | "in_progress" | "completed" | "cancelled";
export type TripRec = {
  id: string;
  vehicle_id: string;
  registration: string | null;
  driver_id: string | null;
  driver_name: string | null;
  reference: string | null;
  origin: string;
  destination: string;
  status: TripStatus;
  planned_departure: string;
  planned_arrival: string;
  actual_departure: string | null;
  actual_arrival: string | null;
  planned_distance_km: number | null;
  start_odometer_km: number | null;
  end_odometer_km: number | null;
  /** end minus start odometer, when both are recorded */
  distance_km: number | null;
  stops: number;
  delivered: number | null;
  failed: number | null;
  notes: string | null;
};

/** How far back trips are loaded: enough for 90-day trends. */
export const TRIP_DAYS = 100;

const STALE = 15_000;

export const useMe = () => useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/auth/me"), staleTime: 300_000, retry: false });

/** Viewers read; fleet managers and admins enter records. */
export function useCanEdit() {
  const role = useMe().data?.role;
  return role === "fleet_manager" || role === "company_admin" || role === "super_admin";
}
export const useIsAdmin = () => {
  const role = useMe().data?.role;
  return role === "company_admin" || role === "super_admin";
};
export const useOrgCurrency = () => useMe().data?.currency ?? "USD";

export type ZoneRec = { id: string; name: string; center_lat: number; center_lon: number; radius_km: number; vehicle_count: number };
/** Every row of a list the API hands out in pages, newest first, so totals don't stop at the first page. */
const MAX_PAGES = 20;
async function allRows<T>(path: string, size: number): Promise<T[]> {
  const rows: T[] = [];
  for (let page = 0; page < MAX_PAGES; page++) {
    const got = await api<T[]>(`${path}?limit=${size}&offset=${page * size}`);
    rows.push(...got);
    if (got.length < size) break;
  }
  return rows;
}

export const useZones = () => useQuery({ queryKey: ["rec", "zones"], queryFn: () => api<ZoneRec[]>("/zones"), staleTime: STALE });
export const useVehicles = () => useQuery({ queryKey: ["rec", "vehicles"], queryFn: () => allRows<VehicleRec>("/vehicles", 200), staleTime: STALE });
export const useDrivers = () => useQuery({ queryKey: ["rec", "drivers"], queryFn: () => api<DriverRec[]>("/drivers"), staleTime: STALE });
export const useAssignments = () => useQuery({ queryKey: ["rec", "assignments"], queryFn: () => api<AssignmentRec[]>("/assignments?limit=200"), staleTime: STALE });
export const useFuelLog = () => useQuery({ queryKey: ["rec", "fuel"], queryFn: () => allRows<FuelRec>("/fuel", 500), staleTime: STALE });
export const useMaintenance = () => useQuery({ queryKey: ["rec", "maintenance"], queryFn: () => allRows<MaintRec>("/maintenance", 500), staleTime: STALE });
export const useTrips = () =>
  useQuery({
    queryKey: ["rec", "trips"],
    queryFn: () => api<TripRec[]>(`/trips?limit=2000&start=${encodeURIComponent(new Date(Date.now() - TRIP_DAYS * 86_400_000).toISOString())}`),
    staleTime: STALE,
    refetchInterval: 60_000,
  });
export const useExpenses = () => useQuery({ queryKey: ["rec", "expenses"], queryFn: () => allRows<ExpenseRec>("/expenses", 500), staleTime: STALE });

/** A write to the API. On success every record list (and the fuel summary) reloads, since one change can
 * touch several: assigning a driver changes vehicles and drivers, a refuel moves the odometer. */
export function useSave<TBody>(method: "POST" | "PATCH" | "PUT" | "DELETE", path: (body: TBody) => string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: TBody) =>
      api<unknown>(path(body), method === "DELETE" ? { method } : { method, body: JSON.stringify(stripId(body)) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["rec"] });
      qc.invalidateQueries({ queryKey: ["fuel-summary"] });
      qc.invalidateQueries({ queryKey: ["fleet-live"] });
    },
  });
}

function stripId(body: unknown) {
  if (body && typeof body === "object" && "id" in body) {
    const { id: _id, ...rest } = body as Record<string, unknown>;
    return rest;
  }
  return body;
}

// ---------- form value helpers ----------
/** "" from a form field becomes null for the API. */
export const orNull = (s: string) => (s.trim() === "" ? null : s.trim());
export const numOrNull = (s: string) => (s.trim() === "" ? null : Number(s));
/** Today's date where the user is (not in UTC, which is still yesterday after midnight in Harare). */
export const todayIso = () => localDateTime().slice(0, 10);
/** Choosing another vehicle on a form brings its current driver along; one filled in for the last vehicle doesn't stay. */
export function driverAfterPick(vehicles: VehicleRec[], from: string, to: string, driver: string): string {
  const of = (id: string) => vehicles.find((v) => v.id === id)?.assigned_driver_id ?? "";
  return of(to) || (driver === of(from) ? "" : driver);
}
/** Value for <input type="datetime-local"> in the browser's own time zone. */
export const localDateTime = (d = new Date()) => {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
};
export const label = (s: string) => s.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
export const money = (n: number | null, cur: string | null) =>
  n == null ? "—" : `${cur ?? ""} ${n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`.trim();
export const shortDate = (iso: string | null) =>
  iso ? new Date(iso.length === 10 ? `${iso}T00:00:00` : iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "—";
/** Days until an ISO date (negative = past). */
export const daysUntil = (iso: string | null) =>
  iso ? Math.ceil((new Date(`${iso}T00:00:00`).getTime() - Date.now()) / 86_400_000) : null;
