"use client";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Sheet, useArmed } from "@/components/records/form";
import { TONE, type Tone } from "@/components/ops/ui";
import { api, type EngineInfo, type EngineState, type LiveVehicle } from "@/lib/api";
import { ago } from "@/lib/format";
import { useCanEdit } from "@/lib/records";

const STATE: Record<EngineState, { text: string; tone: Tone; note?: string; trying?: string }> = {
  on: { text: "Can start", tone: "good" },
  cutting: { text: "Cutting off…", tone: "watch", note: "Waiting for the tracker to confirm." },
  cut: { text: "Cut off", tone: "bad" },
  cut_unconfirmed: {
    text: "Cut-off not confirmed",
    tone: "watch",
    note: "The tracker hasn't answered. The engine may still be on, or may be cut off. To be sure it's on, turn it back on.",
    trying: "The tracker hasn't answered yet. The app keeps trying for 10 minutes while the vehicle stays parked. To cancel, turn it back on.",
  },
  restoring: { text: "Turning back on…", tone: "watch", note: "Waiting for the tracker to confirm." },
  restore_queued: { text: "Waiting to turn on", tone: "watch", note: "The tracker isn't connected. The engine is turned back on as soon as it is." },
  restore_unconfirmed: {
    text: "Not confirmed on",
    tone: "watch",
    note: "The tracker hasn't answered. The engine may still be cut off. Try again.",
    trying: "The tracker hasn't answered yet, so the engine may still be cut off. The app keeps trying until it answers.",
  },
};

function useEngine(id: string, action: "cut" | "restore", onDone?: () => void) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api<EngineInfo>(`/vehicles/${id}/engine/${action}`, { method: "POST" }),
    onSuccess: (engine) => {
      // shown at once; the next map refresh brings the tracker's answer
      qc.setQueryData<LiveVehicle[]>(["fleet-live"], (all) => all?.map((v) => (v.vehicle_id === id ? { ...v, engine } : v)));
      onDone?.();
    },
  });
}

/** The engine part of the live fleet's vehicle card: its state, and for fleet managers and admins the button. */
export function EngineControl({ v, now, onCut }: { v: LiveVehicle; now: number; onCut: () => void }) {
  const canEdit = useCanEdit();
  const restore = useEngine(v.vehicle_id, "restore");
  const [armed, setArmed] = useArmed();
  const e = v.engine;
  if (!e) {
    return canEdit && !v.is_demo ? (
      <p className="flex items-baseline justify-between gap-4 text-xs text-ops-muted">
        Engine cut-off <span>Not fitted</span>
      </p>
    ) : null;
  }
  const s = STATE[e.state];
  const note = (e.trying && s.trying) || s.note;
  const button = "flex min-h-[36px] w-full items-center justify-center rounded-md border px-3 text-[12.5px] font-semibold disabled:opacity-60";
  return (
    <div className="space-y-2">
      <div className="flex items-baseline justify-between gap-4" role="status">
        <span className="text-xs text-ops-muted">Engine</span>
        <span className={`text-right text-[13px] font-semibold ${TONE[s.tone].text}`}>{s.text}</span>
      </div>
      {e.state !== "on" && e.at && (
        <p className="text-[11.5px] text-ops-muted">
          {e.state.startsWith("cut") ? "Cut off" : "Turned on"} by {e.by ?? "someone"}, {ago(e.at, now)}
        </p>
      )}
      {note && <p className="text-[11.5px] text-ops-ink2">{note}</p>}
      {(restore.error ?? e.problem) && (
        <p role="alert" className="rounded-md bg-ops-coralsoft px-2.5 py-1.5 text-[11.5px] font-semibold text-ops-coral">
          {restore.error?.message ?? e.problem}
        </p>
      )}
      {canEdit &&
        (e.state === "on" ? (
          <button type="button" onClick={onCut} className={`${button} border-ops-coral/40 text-ops-coral hover:bg-ops-coralsoft`}>
            Cut off engine
          </button>
        ) : (
          <button
            type="button"
            disabled={restore.isPending || e.state === "restoring"}
            onClick={() => {
              if (!armed) return setArmed(true);
              setArmed(false);
              restore.mutate();
            }}
            className={`${button} border-ops-line text-ops-ink hover:bg-ops-canvas`}
          >
            {restore.isPending ? "Sending…" : armed ? "Tap again to turn it on" : "Turn engine back on"}
          </button>
        ))}
    </div>
  );
}

/** Asked before cutting off an engine. The server checks again that the vehicle is standing still. */
export function CutEngineSheet({ v, now, driver, onClose }: { v: LiveVehicle; now: number; driver?: string | null; onClose: () => void }) {
  const [sure, setSure] = useState(false);
  const cut = useEngine(v.vehicle_id, "cut", onClose);
  const where = v.road ?? v.address ?? v.area;
  const facts: [string, string][] = [
    ["Vehicle", v.name ? `${v.registration} · ${v.name}` : v.registration],
    ["Driver", driver ?? "Unassigned"],
    ["Where", [where, v.area !== where ? v.area : null].filter(Boolean).join(", ") || "Unknown"],
    ["Last report", ago(v.last_device_update, now)],
  ];
  return (
    <Sheet
      open
      title={`Cut off ${v.registration}'s engine?`}
      sub="It won't start again until someone turns it back on here."
      onClose={onClose}
      onSubmit={() => cut.mutate()}
      submitLabel="Cut off engine"
      busyLabel="Sending…"
      danger
      busy={cut.isPending}
      error={cut.error?.message}
    >
      <dl className="divide-y divide-ops-soft rounded-md border border-ops-line px-3 sm:col-span-2">
        {facts.map(([k, val]) => (
          <div key={k} className="flex items-baseline justify-between gap-4 py-2 text-[13px]">
            <dt className="text-ops-muted">{k}</dt>
            <dd className="text-right font-semibold text-ops-ink">{val}</dd>
          </div>
        ))}
      </dl>
      <p className="text-[12.5px] text-ops-ink2 sm:col-span-2">
        This only works after the vehicle has stood still for 2 minutes. Cutting an engine on the road can cause a crash: the driver loses power
        steering and brake assistance. If the tracker doesn&apos;t answer, the app tries again for 10 minutes, but stops if the vehicle moves. Your
        name and the time are recorded.
      </p>
      <label className="flex cursor-pointer items-start gap-2.5 text-[13px] font-semibold text-ops-ink sm:col-span-2">
        <input type="checkbox" required checked={sure} onChange={(e) => setSure(e.target.checked)} className="mt-0.5 h-4 w-4 shrink-0 accent-ops-blue" />
        {v.registration} is parked somewhere safe
      </label>
    </Sheet>
  );
}
