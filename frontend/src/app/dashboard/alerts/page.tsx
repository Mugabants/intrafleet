"use client";
import { type AlertRow } from "@/lib/alerts";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { ErrorNote, RowButton } from "@/components/records/form";
import { Empty, PageHeader, Panel, Pill, Segmented, Table, Td, type Tone } from "@/components/ops/ui";
import { api } from "@/lib/api";



const EMAIL: Record<string, { text: string; tone: Tone }> = {
  sent: { text: "Emailed", tone: "good" },
  not_configured: { text: "Email not set up", tone: "watch" },
  no_recipients: { text: "No addresses", tone: "neutral" },
  failed: { text: "Email failed", tone: "bad" },
};

const VIEWS = ["Open", "All"] as const;

export default function AlertsPage() {
  const [view, setView] = useState<(typeof VIEWS)[number]>("Open");
  const qc = useQueryClient();
  const alerts = useQuery({
    queryKey: ["alerts", view],
    queryFn: () => api<AlertRow[]>(`/alerts?status=${view === "Open" ? "open" : "all"}&limit=200`),
    refetchInterval: 30_000,
  });
  const seen = useMutation({
    mutationFn: (id: string) => api<void>(`/alerts/${id}/seen`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["alerts"] });
      qc.invalidateQueries({ queryKey: ["alerts-count"] });
    },
  });
  const rows = alerts.data ?? [];

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Alerts"
        title="Speed, zone and town alerts"
        sub={<>Raised when a vehicle stays over its speed limit, or leaves or comes back into one of its zones. While it is outside them, each town it enters is listed too. Set limits, zones and who gets emailed under <Link className="text-ops-blue hover:underline" href="/dashboard/records">Records → Vehicles</Link>.</>}
        actions={<Segmented label="Which alerts" value={view} options={VIEWS} onChange={setView} />}
      />
      <Panel flush title={view === "Open" ? `${rows.length} open alert${rows.length === 1 ? "" : "s"}` : `Latest ${rows.length} alerts`}>
        <ErrorNote error={alerts.error ?? seen.error} />
        {alerts.isLoading ? (
          <Empty>Loading alerts…</Empty>
        ) : rows.length === 0 ? (
          <Empty>{view === "Open" ? "No open alerts. Nothing has gone over its limit or left its zone since you last looked." : "No alerts yet."}</Empty>
        ) : (
          <Table head={["When", "Vehicle", "What happened", "Where", "Email", ""]} minWidth={860}>
            {rows.map((a) => {
              const at = new Date(a.started_at ?? a.created_at);
              const email = a.email_status ? EMAIL[a.email_status] : null;
              return (
                <tr key={a.id}>
                  <Td>
                    {at.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}
                    {a.status !== "open" && <span className="block text-[12px] text-ops-muted">Seen</span>}
                  </Td>
                  <Td className="font-semibold">{a.registration ?? "—"}</Td>
                  <Td>
                    {a.kind === "zone_exit" ? (
                      <Pill tone="bad">Left {a.zone_name ?? "zone"}</Pill>
                    ) : a.kind === "zone_enter" ? (
                      <Pill tone="good">Back in {a.zone_name ?? "zone"}</Pill>
                    ) : a.kind === "town_enter" ? (
                      <Pill tone="info">Entered {a.place ?? "a town"}</Pill>
                    ) : a.top_speed_kmh != null ? (
                      <Pill tone="bad">{Math.round(a.top_speed_kmh)} km/h</Pill>
                    ) : "—"}
                    {a.kind === "speeding" && a.limit_kmh != null && <span className="block text-[12px] text-ops-muted">Limit {Math.round(a.limit_kmh)} km/h</span>}
                  </Td>
                  <Td wrap>
                    {a.lat != null && a.lon != null ? (
                      <a className="text-ops-blue hover:underline" target="_blank" rel="noreferrer" href={`https://www.openstreetmap.org/?mlat=${a.lat}&mlon=${a.lon}#map=16/${a.lat}/${a.lon}`}>
                        {a.place ?? `${a.lat.toFixed(5)}, ${a.lon.toFixed(5)}`}
                      </a>
                    ) : "—"}
                  </Td>
                  <Td>{email ? <Pill tone={email.tone}>{email.text}</Pill> : "—"}</Td>
                  <Td className="text-right">
                    {a.status === "open" && <RowButton onClick={() => seen.mutate(a.id)}>Mark seen</RowButton>}
                  </Td>
                </tr>
              );
            })}
          </Table>
        )}
      </Panel>
    </div>
  );
}
