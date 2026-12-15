import type { VehicleStatus } from "./api";

export const UNAVAILABLE = "Unavailable";

export const STATUS_LABEL: Record<VehicleStatus, string> = {
  moving: "Moving",
  idling: "Idling",
  parked: "Parked",
  offline: "Offline",
  unknown: "Unknown",
  inactive: "Inactive",
};

// Hex values duplicated from tailwind.config.ts because map markers are styled outside Tailwind.
export const STATUS_COLOR: Record<VehicleStatus, string> = {
  moving: "#3fb950",
  idling: "#f0883e",
  parked: "#6b8aa8",
  offline: "#e5484d",
  unknown: "#5c5c58",
  inactive: "#5c5c58",
};

export function ago(iso: string | null, now: number = Date.now()): string {
  if (!iso) return UNAVAILABLE;
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s}s ago`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min ago`;
  const h = Math.floor(m / 60);
  if (h < 48) return `${h} h ${m % 60} min ago`;
  return `${Math.floor(h / 24)} days ago`;
}

export const kmh = (v: number | null) => (v === null ? "—" : `${v.toFixed(0)} km/h`);

export function compass(deg: number | null): string {
  if (deg === null) return "—";
  const dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
  return `${dirs[Math.round(deg / 45) % 8]} ${deg.toFixed(0)}°`;
}
