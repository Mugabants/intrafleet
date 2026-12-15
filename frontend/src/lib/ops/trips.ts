// Trip status and rates worked out from recorded trips, shared by Routes, Analytics and the Records tab.
import type { Tone } from "@/components/ops/ui";
import type { TripRec } from "@/lib/records";

/** A trip counts as late when it arrives (or is still out) more than this many minutes after its planned arrival. */
export const LATE_MIN = 10;
const MIN = 60_000;

export type TripGroup = "Scheduled" | "In progress" | "On time" | "Delayed" | "Cancelled";
export type TripView = { label: string; tone: Tone; group: TripGroup; delayMin: number };

export function fmtMinutes(m: number) {
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  return m % 60 ? `${h} h ${m % 60} min` : `${h} h`;
}

const t = (iso: string | null) => (iso ? new Date(iso).getTime() : NaN);

export function tripView(trip: TripRec, now = Date.now()): TripView {
  switch (trip.status) {
    case "cancelled":
      return { label: "Cancelled", tone: "neutral", group: "Cancelled", delayMin: 0 };
    case "completed": {
      const delay = Math.max(0, Math.round((t(trip.actual_arrival) - t(trip.planned_arrival)) / MIN));
      return delay > LATE_MIN
        ? { label: `Arrived ${fmtMinutes(delay)} late`, tone: "watch", group: "Delayed", delayMin: delay }
        : { label: "Arrived on time", tone: "good", group: "On time", delayMin: delay };
    }
    case "in_progress": {
      const delay = Math.max(0, Math.round((now - t(trip.planned_arrival)) / MIN));
      return delay > LATE_MIN
        ? { label: `Under way · ${fmtMinutes(delay)} late`, tone: "bad", group: "Delayed", delayMin: delay }
        : { label: "Under way", tone: "info", group: "In progress", delayMin: 0 };
    }
    default: {
      const delay = Math.max(0, Math.round((now - t(trip.planned_departure)) / MIN));
      return delay > LATE_MIN
        ? { label: `Not left · ${fmtMinutes(delay)} late`, tone: "bad", group: "Delayed", delayMin: delay }
        : { label: "Scheduled", tone: "neutral", group: "Scheduled", delayMin: 0 };
    }
  }
}

/** Distance for a finished trip: odometer difference when both readings exist, else the planned distance. */
export const tripKm = (trip: TripRec) => trip.distance_km ?? trip.planned_distance_km ?? 0;

export function onTimeRate(trips: TripRec[]) {
  const done = trips.filter((x) => x.status === "completed");
  const onTime = done.filter((x) => tripView(x).group === "On time").length;
  return { done: done.length, onTime, pct: done.length ? Math.round((onTime / done.length) * 1000) / 10 : null };
}

export function deliveryRate(trips: TripRec[]) {
  const done = trips.filter((x) => x.status === "completed" && (x.delivered != null || x.failed != null));
  const delivered = done.reduce((s, x) => s + (x.delivered ?? 0), 0);
  const failed = done.reduce((s, x) => s + (x.failed ?? 0), 0);
  return { delivered, failed, pct: delivered + failed ? Math.round((delivered / (delivered + failed)) * 1000) / 10 : null };
}

export const dayKey = (d: Date) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
export const startOfDay = (d = new Date()) => {
  const x = new Date(d);
  x.setHours(0, 0, 0, 0);
  return x;
};
