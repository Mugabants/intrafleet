"use client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ErrorNote, RowButton, SelectField, Sheet, TextField } from "@/components/records/form";
import { Button, Empty, PageHeader, Panel, Pill, Table, Td } from "@/components/ops/ui";
import { api } from "@/lib/api";
import { useNow } from "@/lib/ops/useOps";
import { useAdminWrite, type Client, type ClientVehicle, type Tracker } from "./shared";

function ago(iso: string | null, now: number) {
  if (!iso) return "Never";
  const m = Math.max(0, Math.round((now - new Date(iso).getTime()) / 60_000));
  if (m < 1) return "Just now";
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  return h < 48 ? `${h} h ago` : `${Math.round(h / 24)} days ago`;
}

function AddTrackerSheet({ onClose }: { onClose: () => void }) {
  const [imei, setImei] = useState("");
  const [model, setModel] = useState("FMC920");
  const add = useAdminWrite(
    (body: { imei: string; model: string | null }) => api<Tracker>("/platform/trackers", { method: "POST", body: JSON.stringify(body) }),
    onClose,
  );
  const clean = imei.replace(/\s+/g, "");
  const wrong = clean !== "" && !/^\d{15}$/.test(clean);
  return (
    <Sheet
      open
      title="Add tracker"
      sub="Registers it on the tracking server. It then shows as unassigned until you give it to a client."
      onClose={onClose}
      onSubmit={() => !wrong && add.mutate({ imei: clean, model: model.trim() || null })}
      submitLabel="Add tracker"
      busy={add.isPending}
      error={wrong ? "The IMEI is 15 digits, as shown by the tracker's getver SMS reply." : add.error?.message}
    >
      <TextField label="IMEI" value={imei} onChange={setImei} required wide maxLength={20} hint="15 digits, on the tracker's label or in its getver SMS reply." />
      <TextField label="Model" value={model} onChange={setModel} wide maxLength={60} />
    </Sheet>
  );
}

function AssignSheet({ tracker, onClose }: { tracker: Tracker; onClose: () => void }) {
  const clients = useQuery({ queryKey: ["platform", "clients"], queryFn: () => api<Client[]>("/platform/clients") });
  const choices = (clients.data ?? []).filter((c) => !c.is_demo);
  const [org, setOrg] = useState(tracker.client?.id ?? "");
  const [mode, setMode] = useState<"new" | "existing">("new");
  const [vehicleId, setVehicleId] = useState("");
  const [registration, setRegistration] = useState("");
  const [name, setName] = useState(tracker.name ?? "");
  const vehicles = useQuery({
    queryKey: ["platform", "client-vehicles", org],
    queryFn: () => api<ClientVehicle[]>(`/platform/clients/${org}/vehicles`),
    enabled: !!org,
  });
  const free = (vehicles.data ?? []).filter((v) => v.traccar_device_id === null);
  const assign = useAdminWrite(
    (body: Record<string, string | null>) =>
      api(`/platform/trackers/${tracker.device_id}/assign`, { method: "POST", body: JSON.stringify(body) }),
    onClose,
  );
  const moving = tracker.client !== null;
  return (
    <Sheet
      open
      title={moving ? `Move tracker ${tracker.imei ?? tracker.device_id}` : `Assign tracker ${tracker.imei ?? tracker.device_id}`}
      sub={
        moving
          ? `Now on ${tracker.vehicle?.registration} at ${tracker.client?.name}. That vehicle stays in their account, with its records, without the tracker. The new client won't see anything from before today.`
          : "The client will see this tracker's positions from now on."
      }
      onClose={onClose}
      onSubmit={() =>
        assign.mutate(
          // from_vehicle_id: where this list says the tracker is now; the server refuses if that has changed
          mode === "existing"
            ? { organization_id: org, vehicle_id: vehicleId, from_vehicle_id: tracker.vehicle?.id ?? null }
            : { organization_id: org, registration: registration.trim(), name: name.trim() || null, from_vehicle_id: tracker.vehicle?.id ?? null },
        )
      }
      submitLabel={moving ? "Move tracker" : "Assign tracker"}
      busy={assign.isPending}
      error={assign.error?.message}
    >
      <SelectField
        label="Client"
        required
        wide
        value={org}
        onChange={(v) => {
          setOrg(v);
          setVehicleId("");
        }}
        options={[{ value: "", label: "Choose a client" }, ...choices.map((c) => ({ value: c.id, label: c.name }))]}
      />
      <SelectField
        label="Vehicle"
        wide
        value={mode}
        onChange={(v) => setMode(v as "new" | "existing")}
        options={[
          { value: "new", label: "Add a new vehicle" },
          { value: "existing", label: "A vehicle the client already has" },
        ]}
      />
      {mode === "existing" ? (
        <SelectField
          label="Their vehicle"
          required
          wide
          value={vehicleId}
          onChange={setVehicleId}
          options={[{ value: "", label: org ? (free.length ? "Choose a vehicle" : "No vehicles without a tracker") : "Choose a client first" },
            ...free.map((v) => ({ value: v.id, label: v.name ? `${v.registration} · ${v.name}` : v.registration }))]}
          hint="Only vehicles without a tracker are listed."
        />
      ) : (
        <>
          <TextField label="Registration" value={registration} onChange={setRegistration} required maxLength={32} />
          <TextField label="Display name" value={name} onChange={setName} maxLength={120} placeholder="e.g. Isuzu Truck 1" />
        </>
      )}
    </Sheet>
  );
}

function EngineCutoffSheet({ tracker, onClose }: { tracker: Tracker; onClose: () => void }) {
  const on = tracker.engine_cutoff;
  const [sure, setSure] = useState(false);
  const save = useAdminWrite(
    (fitted: boolean) => api(`/platform/trackers/${tracker.device_id}/engine-cutoff`, { method: "PUT", body: JSON.stringify({ fitted }) }),
    onClose,
  );
  return (
    <Sheet
      open
      title={`Engine cut-off on ${tracker.vehicle?.registration}`}
      sub={
        on
          ? `Fleet managers and admins at ${tracker.client?.name} can cut off this vehicle's engine from the live map.`
          : `Turn this on once a relay is fitted. Fleet managers and admins at ${tracker.client?.name} can then cut off the engine from the live map.`
      }
      onClose={onClose}
      onSubmit={() => save.mutate(!on)}
      submitLabel={on ? "Turn off" : "Turn on"}
      busy={save.isPending}
      error={save.error?.message}
    >
      {!on && (
        <>
          <ul className="list-disc space-y-1.5 pl-5 text-[13px] text-ops-ink2 sm:col-span-2">
            <li>The relay is on the tracker&apos;s digital output 1 and was fitted by an auto electrician.</li>
            <li>It is wired so the vehicle still starts if the tracker loses power.</li>
            <li>It cuts the starter circuit, which only stops the next start. This is safer than cutting the fuel pump or ignition.</li>
            <li>The vehicle&apos;s owner has agreed to it in writing.</li>
          </ul>
          <label className="flex cursor-pointer items-start gap-2.5 text-[13px] font-semibold text-ops-ink sm:col-span-2">
            <input type="checkbox" required checked={sure} onChange={(e) => setSure(e.target.checked)} className="mt-0.5 h-4 w-4 shrink-0 accent-ops-blue" />
            All of this is true for {tracker.vehicle?.registration}
          </label>
          <p className="text-[12.5px] text-ops-muted sm:col-span-2">Next, test it from the live map with the vehicle parked: cut it off, try to start it, then turn it back on.</p>
        </>
      )}
      {on && <p className="text-[13px] text-ops-ink2 sm:col-span-2">The button disappears from their live map. The relay itself stays in the vehicle.</p>}
    </Sheet>
  );
}

export default function TrackersTab() {
  const now = useNow(30_000);
  const trackers = useQuery({ queryKey: ["platform", "trackers"], queryFn: () => api<Tracker[]>("/platform/trackers"), refetchInterval: 30_000 });
  const [adding, setAdding] = useState(false);
  const [assigning, setAssigning] = useState<Tracker | null>(null);
  const [engine, setEngine] = useState<Tracker | null>(null);
  const unassign = useAdminWrite((id: number) => api(`/platform/trackers/${id}/unassign`, { method: "POST" }));
  const rows = [...(trackers.data ?? [])].sort((a, b) => Number(a.client !== null) - Number(b.client !== null));
  const free = rows.filter((t) => !t.client).length;
  return (
    <>
      <PageHeader
        eyebrow="Admin"
        title="Trackers"
        sub="Every tracker on the tracking server. Give each one to a client; moving it later keeps each client's history separate."
        actions={<Button variant="primary" onClick={() => setAdding(true)}>Add tracker</Button>}
      />
      <Panel eyebrow="Devices" title={`${rows.length} trackers · ${free} unassigned`} flush>
        <ErrorNote error={trackers.error ?? unassign.error} />
        {trackers.isLoading ? (
          <Empty>Loading trackers…</Empty>
        ) : rows.length === 0 ? (
          <Empty>No trackers yet. Add one with its IMEI.</Empty>
        ) : (
          <Table head={["IMEI", "Model", "Last report", "Client", ""]} minWidth={820}>
            {rows.map((t) => (
              <tr key={t.device_id}>
                <Td className="font-mono text-[12.5px] text-ops-ink">{t.imei ?? t.device_id}</Td>
                <Td>{t.model ?? "—"}</Td>
                <Td>{ago(t.last_update, now)}</Td>
                <Td>
                  {t.client ? (
                    <span>
                      <span className="font-semibold text-ops-ink">{t.client.name}</span>
                      <span className="text-ops-muted"> · {t.vehicle?.registration}</span>
                      {t.engine_cutoff && (
                        <span className="ml-2">
                          <Pill tone="info">Engine cut-off</Pill>
                        </span>
                      )}
                    </span>
                  ) : (
                    <Pill tone="watch">Unassigned</Pill>
                  )}
                </Td>
                <Td className="text-right">
                  {t.client && <RowButton onClick={() => setEngine(t)}>Engine cut-off</RowButton>}
                  <RowButton onClick={() => setAssigning(t)}>{t.client ? "Move" : "Assign"}</RowButton>
                  {t.client && (
                    <RowButton tone="coral" disabled={unassign.isPending} onClick={() => unassign.mutate(t.device_id)}>
                      Unassign
                    </RowButton>
                  )}
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Panel>
      {adding && <AddTrackerSheet onClose={() => setAdding(false)} />}
      {engine && <EngineCutoffSheet key={engine.device_id} tracker={engine} onClose={() => setEngine(null)} />}
      {assigning && <AssignSheet key={assigning.device_id} tracker={assigning} onClose={() => setAssigning(null)} />}
    </>
  );
}
