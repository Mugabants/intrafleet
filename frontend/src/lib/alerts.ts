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
  started_at: string | null;
  created_at: string;
};

/** One-line summary of an alert, for the bell, pop-ups and this page. */
export function alertHeadline(a: AlertRow): string {
  if (a.kind === "zone_exit") return `Left ${a.zone_name ?? "its zone"}`;
  if (a.kind === "zone_enter") return `Back in ${a.zone_name ?? "its zone"}`;
  return a.top_speed_kmh != null ? `Speeding at ${Math.round(a.top_speed_kmh)} km/h` : "Speeding";
}
