"use client";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { ApiError, api, type FuelSummary, type LiveVehicle } from "@/lib/api";
import type { Trails } from "@/lib/useTrails";
import { buildOps } from "./demoOps";

export const POLL_MS = Number(process.env.NEXT_PUBLIC_LIVE_INTERVAL_MS ?? 5000);

/** Live positions from the API, shared by every page (one request, one cache). */
export function useLiveFleet(enabled = true) {
  return useQuery({
    queryKey: ["fleet-live"],
    queryFn: () => api<LiveVehicle[]>("/fleet/live"),
    refetchInterval: POLL_MS,
    refetchIntervalInBackground: false,
    enabled,
    retry: (n, e) => !(e instanceof ApiError && e.status === 401) && n < 2,
  });
}

/** Every point Traccar recorded in the last half hour, so the line follows the road between map refreshes. */
export function useFleetTrails() {
  return useQuery({
    queryKey: ["fleet-trails"],
    queryFn: () => api<Trails>("/fleet/trails?minutes=30"),
    refetchInterval: POLL_MS,
    refetchIntervalInBackground: false,
    retry: (n, e) => !(e instanceof ApiError && e.status === 401) && n < 2,
  });
}

export function useFuelSummary(days = 30) {
  return useQuery({
    queryKey: ["fuel-summary", days],
    queryFn: () => {
      const end = new Date();
      const start = new Date(end.getTime() - days * 86_400_000);
      return api<FuelSummary>(`/fuel/summary?start=${start.toISOString()}&end=${end.toISOString()}`);
    },
  });
}

export function useNow(ms = 1000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(t);
  }, [ms]);
  return now;
}

/** Sample operations data keyed to the live vehicle list. Recomputed once a minute. */
export function useOps() {
  const live = useLiveFleet();
  const minute = Math.floor(useNow(30_000) / 60_000);
  const key = (live.data ?? []).map((v) => `${v.vehicle_id}:${v.registration}:${v.name ?? ""}`).join("|");
  return useMemo(() => {
    const vehicles = (live.data ?? []).map((v) => ({ id: v.vehicle_id, registration: v.registration, name: v.name }));
    return buildOps(vehicles, new Date(minute * 60_000));
    // key captures the vehicle list; minute refreshes trip statuses
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, minute]);
}
