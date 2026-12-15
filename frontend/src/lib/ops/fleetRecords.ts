"use client";
// Figures worked out from the records the team enters (Records page), for the Drivers, Maintenance and Fuel
// pages, the sidebar badges and search. Nothing here is generated.
import { useMemo } from "react";
import {
  useDrivers, useFuelLog, useMaintenance, useVehicles, type DriverRec, type FuelRec, type MaintRec, type VehicleRec,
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
      service,
      nonCompliant: ds.filter((d) => d.employment_status === "active" && licenceCompliance(d) === "Non-compliant").length,
      workshopOrOverdue: service.filter((r) => r.state === "Overdue" || r.state === "In workshop").length,
    };
  }, [vehicles.data, drivers.data, maintenance.data, fuel.data, vehicles.isLoading, drivers.isLoading, maintenance.isLoading, fuel.isLoading, vehicles.error, drivers.error, maintenance.error, fuel.error]);
}
