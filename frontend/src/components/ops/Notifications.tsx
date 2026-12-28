"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { alertHeadline, type AlertRow } from "@/lib/alerts";
import { api } from "@/lib/api";
import { ago } from "@/lib/format";
import { IconAlert, IconBell, IconClose } from "./icons";

const POLL_MS = 15_000;
const TOAST_MS = 12_000;
const LIMIT = 20;

function useOpenAlerts() {
  return useQuery({
    queryKey: ["alerts", "bell"],
    queryFn: () => api<AlertRow[]>(`/alerts?status=open&limit=${LIMIT}`),
    refetchInterval: POLL_MS,
    retry: false,
  });
}

/** Marks one alert seen, or every open one up to a time. Alerts that arrive after that time stay open. */
function useMarkSeen() {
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

/** Header bell: open alerts with a drop-down, plus a link to the other urgent items. */
export function NotificationBell({ urgent }: { urgent: number }) {
  const alerts = useOpenAlerts();
  const seen = useMarkSeen();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const rows = alerts.data ?? [];
  const newest = rows[0];

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  return (
    <div ref={box} className="relative shrink-0">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-label={`Notifications: ${rows.length} open alert${rows.length === 1 ? "" : "s"}`}
        className="relative grid h-10 w-10 place-items-center rounded-md border border-ops-line text-ops-ink2 hover:bg-ops-canvas"
      >
        <IconBell size={18} />
        {rows.length > 0 ? (
          <span className="absolute -right-1.5 -top-1.5 grid h-5 min-w-5 place-items-center rounded-full bg-ops-coral px-1 text-[11px] font-bold text-white ring-2 ring-ops-panel">
            {rows.length > 9 ? "9+" : rows.length}
          </span>
        ) : (
          urgent > 0 && <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-ops-coral ring-2 ring-ops-panel" aria-hidden />
        )}
      </button>
      {open && (
        <div role="dialog" aria-label="Notifications" className="absolute right-0 top-12 z-50 w-[min(360px,calc(100vw-24px))] overflow-hidden rounded-lg border border-ops-line bg-ops-panel shadow-float">
          <div className="flex items-center justify-between border-b border-ops-line px-4 py-3">
            <span className="text-[14px] font-semibold text-ops-ink">Notifications</span>
            <span className="flex items-center gap-3 text-[12px] text-ops-muted">
              {rows.length === LIMIT ? `${LIMIT}+` : rows.length} open
              {newest && (
                <button type="button" onClick={() => seen.mutate({ through: newest.created_at })} disabled={seen.isPending} className="font-semibold text-ops-blue hover:underline disabled:opacity-50">
                  Mark all as seen
                </button>
              )}
            </span>
          </div>
          {seen.isError && <p role="alert" className="border-b border-ops-line px-4 py-2 text-[12.5px] text-ops-coral">Could not mark as seen. Try again.</p>}
          {rows.length === 0 ? (
            <p className="px-4 py-6 text-center text-[13px] text-ops-muted">No open alerts.</p>
          ) : (
            <ul className="max-h-[360px] divide-y divide-ops-line overflow-y-auto">
              {rows.slice(0, 8).map((a) => (
                <li key={a.id} className="flex gap-3 px-4 py-3">
                  <span className="mt-0.5 text-ops-coral"><IconAlert size={16} /></span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-[13px] font-semibold text-ops-ink">
                      {a.registration ?? "Vehicle"} · {alertHeadline(a)}
                      {a.kind === "speeding" && a.limit_kmh != null && <span className="font-normal text-ops-muted"> (limit {Math.round(a.limit_kmh)})</span>}
                    </span>
                    <span className="block text-[12px] text-ops-muted">{a.kind === "zone_exit" && a.place ? `${a.place} · ` : ""}{ago(a.started_at ?? a.created_at)}</span>
                  </span>
                  <button type="button" onClick={() => seen.mutate({ id: a.id })} disabled={seen.isPending} className="self-start text-[12px] font-semibold text-ops-blue hover:underline">
                    Mark seen
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="flex items-center justify-between border-t border-ops-line px-4 py-2.5 text-[13px]">
            <Link href="/dashboard/alerts" onClick={() => setOpen(false)} className="font-semibold text-ops-blue hover:underline">All alerts</Link>
            {urgent > 0 && (
              <Link href="/dashboard/reports#exceptions" onClick={() => setOpen(false)} className="text-ops-muted hover:text-ops-ink">
                {urgent} other urgent item{urgent === 1 ? "" : "s"}
              </Link>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

/** Pops up in the corner when a new alert arrives while the app is open. Alerts already open when the page loads don't pop up. */
export function AlertToasts() {
  const alerts = useOpenAlerts();
  const known = useRef<Set<string> | null>(null);
  const newest = useRef(0);
  const [toasts, setToasts] = useState<AlertRow[]>([]);

  useEffect(() => {
    if (!alerts.data) return;
    const at = (a: AlertRow) => new Date(a.created_at).getTime();
    const since = newest.current;
    newest.current = Math.max(since, ...alerts.data.map(at));
    if (known.current === null) {
      known.current = new Set(alerts.data.map((a) => a.id));
      return;
    }
    // marking one seen lets an older alert into the list: new to us, but not news
    const fresh = alerts.data.filter((a) => !known.current!.has(a.id) && at(a) >= since);
    alerts.data.forEach((a) => known.current!.add(a.id));
    if (fresh.length) setToasts((t) => [...fresh, ...t].slice(0, 3));
  }, [alerts.data]);

  useEffect(() => {
    if (!toasts.length) return;
    const t = setTimeout(() => setToasts((x) => x.slice(0, -1)), TOAST_MS);
    return () => clearTimeout(t);
  }, [toasts]);

  if (!toasts.length) return null;
  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[min(360px,calc(100vw-32px))] flex-col gap-2" role="status" aria-live="polite">
      {toasts.map((a) => (
        <div key={a.id} className="pointer-events-auto flex gap-3 rounded-lg border border-ops-coral/40 bg-ops-panel p-3.5 shadow-float">
          <span className="mt-0.5 text-ops-coral"><IconAlert size={18} /></span>
          <span className="min-w-0 flex-1">
            <span className="block text-[13.5px] font-semibold text-ops-ink">
              {a.registration ?? "Vehicle"}: {alertHeadline(a)}
            </span>
            <span className="block text-[12.5px] text-ops-muted">{a.kind === "speeding" && a.limit_kmh != null ? `Limit ${Math.round(a.limit_kmh)} km/h · ` : a.kind === "zone_exit" && a.place ? `${a.place} · ` : ""}just now</span>
            <Link href="/dashboard/alerts" className="mt-1 inline-block text-[12.5px] font-semibold text-ops-blue hover:underline">View alerts</Link>
          </span>
          <button type="button" aria-label="Dismiss" onClick={() => setToasts((t) => t.filter((x) => x.id !== a.id))} className="self-start text-ops-muted hover:text-ops-ink">
            <IconClose size={16} />
          </button>
        </div>
      ))}
    </div>
  );
}
