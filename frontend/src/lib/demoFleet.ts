// SIMULATED fleet for the public landing page. Not GPS data; every record has is_demo: true.
// Mirrors backend/app/demo.py so the landing demo and a DEMO_MODE backend behave the same.
import type { LiveVehicle, VehicleStatus } from "./api";

import routes from "./demoRoutes.json";

type LatLon = [number, number];

const M_PER_DEG_LAT = 111_320;
const rad = (d: number) => (d * Math.PI) / 180;

function seg(a: LatLon, b: LatLon) {
  const k = Math.cos(rad((a[0] + b[0]) / 2));
  const dx = (b[1] - a[1]) * M_PER_DEG_LAT * k;
  const dy = (b[0] - a[0]) * M_PER_DEG_LAT;
  return { dx, dy, len: Math.hypot(dx, dy) };
}

/** Closed polyline with cumulative distances: position-at-distance is a binary search. */
class Route {
  pts: LatLon[];
  cum: number[] = [0];
  total: number;
  roads: string[] | null;
  constructor(pts: LatLon[], roads: string[] | null = null) {
    this.roads = roads;
    const first = pts[0]!;
    const last = pts[pts.length - 1]!;
    this.pts = first[0] === last[0] && first[1] === last[1] ? pts : [...pts, first];
    for (let i = 1; i < this.pts.length; i++) this.cum.push(this.cum[i - 1]! + seg(this.pts[i - 1]!, this.pts[i]!).len);
    this.total = this.cum[this.cum.length - 1] || 1;
  }
  private index(distM: number): [number, number] {
    const d = ((distM % this.total) + this.total) % this.total;
    let lo = 0;
    let hi = this.cum.length - 1;
    while (lo < hi - 1) {
      const mid = (lo + hi) >> 1;
      if (this.cum[mid]! <= d) lo = mid;
      else hi = mid;
    }
    return [lo, d];
  }
  /** Road name; null when names are unknown, "Unnamed road" when OSM has no name for it. */
  road(distM: number): string | null {
    if (!this.roads) return null;
    return this.roads[this.index(distM)[0]] || "Unnamed road";
  }
  at(distM: number): [number, number, number] {
    const [lo, d] = this.index(distM);
    const a = this.pts[lo]!;
    const b = this.pts[lo + 1] ?? a;
    const { dx, dy, len } = seg(a, b);
    const f = len ? (d - this.cum[lo]!) / len : 0;
    const heading = ((Math.atan2(dx, dy) * 180) / Math.PI + 360) % 360;
    return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, heading];
  }
}

// Road geometry from backend/scripts/build_demo_routes.py (straight lines until it has been run).
const ROAD_NAMES = (routes as { roads?: string[][] }).roads;
const ROUTES = (routes.loops as number[][][]).map(
  (l, i) => new Route(l.map((p) => [p[0]!, p[1]!] as LatLon), ROAD_NAMES?.[i] ?? null),
);
export const DEMO_ROUTE_SOURCE: string = routes.source;
export const DEMO_ROUTE_ATTRIBUTION: string = routes.attribution;

const cruise = (i: number) => 34 + 7 * (i % 3);

export const DEMO_VEHICLES: { registration: string; name: string }[] = [
  { registration: "AFB 1234", name: "Delivery Van 1" },
  { registration: "AFC 2345", name: "Delivery Van 2" },
  { registration: "AGD 3456", name: "Hilux Site 1" },
  { registration: "AGE 4567", name: "Hilux Site 2" },
  { registration: "AHF 5678", name: "Isuzu Truck 1" },
  { registration: "AHG 6789", name: "Isuzu Truck 2" },
  { registration: "AJH 7890", name: "Sales Car 1" },
  { registration: "AJK 8901", name: "Sales Car 2" },
  { registration: "AKL 9012", name: "Service Van" },
  { registration: "AKM 0123", name: "Courier Bike 1" },
];

export function simulateLive(now: Date = new Date()): LiveVehicle[] {
  const t = now.getTime() / 1000;
  return DEMO_VEHICLES.map((v, i) => {
    const kind = i % 5;
    const moving = kind === 0 || kind === 1;
    const route = ROUTES[i % ROUTES.length]!;
    const dist = 1700 * i + (moving ? (cruise(i) / 3.6) * t : 0);
    const [lat, lon, course] = route.at(dist);
    let status: VehicleStatus = "parked";
    let connectivity = "online";
    let speed: number | null = 0;
    let ignition: boolean | null = false;
    let last = now;
    if (moving) {
      status = "moving";
      speed = Math.round((cruise(i) + 4 * Math.sin(t / 40 + i)) * 10) / 10;
      ignition = true;
    } else if (kind === 3) {
      status = "idling";
      ignition = true;
    } else if (kind === 4) {
      status = "offline";
      connectivity = "offline";
      speed = null;
      ignition = null;
      last = new Date(now.getTime() - (3 * 3600 + i * 60) * 1000);
    }
    return {
      vehicle_id: `demo-${i}`,
      registration: v.registration,
      name: v.name,
      status,
      connectivity,
      last_device_update: last.toISOString(),
      lat,
      lon,
      road: route.road(dist),
      address: null,
      speed_kmh: speed,
      course: moving ? course : null,
      ignition,
      battery_level: null,
      last_fix: last.toISOString(),
      is_demo: true,
    };
  });
}
