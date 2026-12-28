"use client";
// Distance, speeds and recorded paths worked out by the server from the trackers' positions.
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { useMemo } from "react";
import { api } from "./api";
import { useVehicles } from "./records";

type Figures = {
  distance_km: number;
  moving_seconds: number;
  /** While moving: waiting and parking are left out. */
  average_speed_kmh: number | null;
  top_speed_kmh: number | null;
  top_speed_at: string | null;
};
export type VehicleUsage = Figures & { vehicle_id: string; registration: string; name: string | null; removed: boolean; has_tracker: boolean };
export type DriverUsage = Figures & { driver_id: string; name: string; removed: boolean };
export type Usage = {
  start: string | null;
  end: string;
  recorded_since: string | null;
  /** null until the figures have been worked out for every tracked vehicle once. */
  updated_at: string | null;
  distance_km: number;
  /** Driven while the vehicle had no driver assigned. */
  unassigned_km: number;
  vehicles: VehicleUsage[];
  drivers: DriverUsage[];
  days: { day: string; distance_km: number }[];
};

/** [lon, lat, km/h, unix seconds, heading] */
export type ReplayPoint = [number, number, number, number, number | null];
export type ReplayDrive = Figures & { start: string; end: string; points: ReplayPoint[] };
export type Replay = { vehicle_id: string; registration: string; has_tracker: boolean; day: string; driven_days: string[]; drives: ReplayDrive[] };

/** Query string for /usage: "?days=7", "?start=…&end=…", or "" for everything recorded. */
export function useUsage(query: string, enabled = true) {
  return useQuery({
    queryKey: ["usage", query],
    queryFn: () => api<Usage>(`/usage${query}`),
    enabled,
    refetchInterval: 60_000,
    placeholderData: keepPreviousData,
  });
}

/** The period the Distance & speed page opens on. */
export const FIRST_PERIOD_DAYS = 7;
export const FIRST_PERIOD_QUERY = `?days=${FIRST_PERIOD_DAYS}`;

const VEHICLE_ID = /^[0-9a-f-]{36}$/i;
/** What the Replay page's address asks for (?v=vehicle&d=day). Without a vehicle, or with one that isn't on the list:
 *  the first with a tracker. While the list loads, the address is taken at its word, so its replay can load meanwhile. */
export function useReplayChoice() {
  const params = useSearchParams();
  const all = useVehicles();
  const vehicles = useMemo(() => (all.data ?? []).filter((v) => v.traccar_device_id != null), [all.data]);
  const wanted = params?.get("v");
  const known = all.data ? vehicles.some((v) => v.id === wanted) : VEHICLE_ID.test(wanted ?? "");
  return { all, vehicles, vehicleId: wanted && known ? wanted : vehicles[0]?.id ?? null, day: params?.get("d") ?? null };
}

/** Without a day: the last day the vehicle was driven. */
export function useReplay(vehicleId: string | null, day: string | null) {
  return useQuery({
    queryKey: ["replay", vehicleId, day],
    queryFn: () => api<Replay>(`/vehicles/${vehicleId}/replay${day ? `?day=${day}` : ""}`),
    enabled: !!vehicleId,
    staleTime: 60_000,
    refetchOnWindowFocus: false,
  });
}

/** A "2026-12-24" date as that day where the user is. */
export const localDay = (day: string) => new Date(`${day}T00:00:00`);

export function driveTime(seconds: number): string {
  const min = Math.round(seconds / 60);
  if (min < 60) return `${min} min`;
  return `${Math.floor(min / 60).toLocaleString("en-US")} h ${min % 60} min`;
}

export const km = (n: number) => `${n.toLocaleString("en-US", { minimumFractionDigits: n < 100 ? 1 : 0, maximumFractionDigits: n < 100 ? 1 : 0 })} km`;
