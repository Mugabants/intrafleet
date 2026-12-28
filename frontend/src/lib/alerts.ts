import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";

export type AlertRow = {
  id: string;
  vehicle_id: string | null;
  registration: string | null;
  kind: string;
  description: string;
  status: "open" | "acknowledged" | "resolved";
  top_speed_kmh: number | null;
  limit_kmh: number | null;
  lat: number | null;
  lon: number | null;
  email_status: "sent" | "not_configured" | "no_recipients" | "failed" | null;
  zone_name: string | null;
  /** Where it happened, in words: a town, or a district and the nearest town. Zone and town alerts only. */
  place: string | null;
  started_at: string | null;
  created_at: string;
};

/** The Alerts page's list. */
export const useAlertList = (view: "Open" | "All") =>
  useQuery({
    queryKey: ["alerts", view],
    queryFn: () => api<AlertRow[]>(`/alerts?status=${view === "Open" ? "open" : "all"}&limit=200`),
    refetchInterval: 30_000,
  });

export const BELL_LIMIT = 20;
/** The newest open alerts, for the bell and pop-ups. */
export const useBellAlerts = () =>
  useQuery({
    queryKey: ["alerts", "bell"],
    queryFn: () => api<AlertRow[]>(`/alerts?status=open&limit=${BELL_LIMIT}`),
    refetchInterval: 15_000,
    retry: false,
  });

/** How many alerts are open, for the menu. */
export const useOpenAlertCount = () =>
  useQuery({
    queryKey: ["alerts-count"],
    queryFn: () => api<{ open: number }>("/alerts/count"),
    refetchInterval: 30_000,
    retry: false,
  });

/** One-line summary of an alert, for the bell, pop-ups and this page. */
export function alertHeadline(a: AlertRow): string {
  if (a.kind === "zone_exit") return `Left ${a.zone_name ?? "its zone"}`;
  if (a.kind === "zone_enter") return `Back in ${a.zone_name ?? "its zone"}`;
  if (a.kind === "town_enter") return `Entered ${a.place ?? "a town"}`;
  return a.top_speed_kmh != null ? `Speeding at ${Math.round(a.top_speed_kmh)} km/h` : "Speeding";
}

/** Marks one alert seen, or every open one up to a time. Alerts that arrive after that time stay open. */
export function useMarkSeen() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (what: { id: string } | { through: string }) =>
      "id" in what
        ? api<unknown>(`/alerts/${what.id}/seen`, { method: "POST" })
        : api<unknown>("/alerts/seen", { method: "POST", body: JSON.stringify(what) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["alerts"] });
      qc.invalidateQueries({ queryKey: ["alerts-count"] });
    },
  });
}
