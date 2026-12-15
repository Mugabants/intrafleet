"use client";
import { useEffect, useRef, useState } from "react";
import type { LiveVehicle } from "./api";

/** vehicle_id -> [lon, lat][] recent breadcrumb, oldest first. Kept in the browser for this session only. */
export type Trails = Record<string, [number, number][]>;

const MIN_STEP_M = 8; // ignore GPS jitter while stationary

function metres(a: [number, number], b: [number, number]) {
  const k = Math.cos((((a[1] + b[1]) / 2) * Math.PI) / 180);
  return Math.hypot((b[0] - a[0]) * 111_320 * k, (b[1] - a[1]) * 111_320);
}

export function useTrails(vehicles: LiveVehicle[] | undefined, maxPoints = 150): Trails {
  const store = useRef<Trails>({});
  const [trails, setTrails] = useState<Trails>({});

  useEffect(() => {
    if (!vehicles) return;
    const next: Trails = { ...store.current };
    let changed = false;
    for (const v of vehicles) {
      if (v.lat === null || v.lon === null) continue;
      const p: [number, number] = [v.lon, v.lat];
      const pts = next[v.vehicle_id] ?? [];
      const last = pts[pts.length - 1];
      if (!last || metres(last, p) >= MIN_STEP_M) {
        next[v.vehicle_id] = [...pts, p].slice(-maxPoints);
        changed = true;
      }
    }
    if (changed) {
      store.current = next;
      setTrails(next);
    }
  }, [vehicles, maxPoints]);

  return trails;
}
