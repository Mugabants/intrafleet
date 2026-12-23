"use client";
import { useState } from "react";
import { Button, Empty, Panel, Pill, Table, Td, type Tone } from "@/components/ops/ui";
import {
  daysUntil, label, numOrNull, orNull, shortDate, useAssignments, useCanEdit, useDrivers, useIsAdmin, useSave, useVehicles,
  type VehicleRec,
} from "@/lib/records";
import { DeleteButton, ErrorNote, RowButton, SelectField, Sheet, TextField } from "./form";

const STATUS_TONE: Record<string, Tone> = { active: "good", in_workshop: "watch", out_of_service: "bad", inactive: "neutral" };

export function ExpiryPill({ iso }: { iso: string | null }) {
  const d = daysUntil(iso);
  if (d == null) return <span className="text-ops-faint">—</span>;
  const tone: Tone = d < 0 ? "bad" : d <= 30 ? "watch" : "neutral";
  return <Pill tone={tone}>{d < 0 ? `Expired ${shortDate(iso)}` : shortDate(iso)}</Pill>;
}

type Form = Record<
  | "registration" | "name" | "make" | "model" | "year" | "category" | "vin" | "fuel_type" | "tank_capacity_l"
  | "baseline_l_per_100km" | "traccar_device_id" | "odometer_km" | "group_name" | "insurance_expiry" | "licence_expiry" | "status",
  string
>;

const toForm = (v?: VehicleRec): Form => ({
  registration: v?.registration ?? "",
  name: v?.name ?? "",
  make: v?.make ?? "",
  model: v?.model ?? "",
  year: v?.year?.toString() ?? "",
  category: v?.category ?? "",
  vin: v?.vin ?? "",
  fuel_type: v?.fuel_type ?? "diesel",
  tank_capacity_l: v?.tank_capacity_l?.toString() ?? "",
  baseline_l_per_100km: v?.baseline_l_per_100km?.toString() ?? "",
  traccar_device_id: v?.traccar_device_id?.toString() ?? "",
  odometer_km: v?.odometer_km?.toString() ?? "",
  group_name: v?.group_name ?? "",
  insurance_expiry: v?.insurance_expiry ?? "",
  licence_expiry: v?.licence_expiry ?? "",
  status: v?.status ?? "active",
});

function VehicleSheet({ editing, onClose }: { editing: VehicleRec | "new"; onClose: () => void }) {
  const isNew = editing === "new";
  const [f, setF] = useState<Form>(() => toForm(isNew ? undefined : editing));
  const set = (k: keyof Form) => (v: string) => setF((s) => ({ ...s, [k]: v }));
  const save = useSave<Record<string, unknown>>(isNew ? "POST" : "PATCH", () => (isNew ? "/vehicles" : `/vehicles/${editing.id}`));
  const submit = () => {
    const body: Record<string, unknown> = {
      registration: f.registration.trim(),
      name: orNull(f.name),
      make: orNull(f.make),
      model: orNull(f.model),
      year: numOrNull(f.year),
      category: orNull(f.category),
      vin: orNull(f.vin),
      fuel_type: orNull(f.fuel_type),
      tank_capacity_l: numOrNull(f.tank_capacity_l),
      baseline_l_per_100km: numOrNull(f.baseline_l_per_100km),
      odometer_km: numOrNull(f.odometer_km),
      group_name: orNull(f.group_name),
      insurance_expiry: orNull(f.insurance_expiry),
      licence_expiry: orNull(f.licence_expiry),
    };
    if (!isNew) body.status = f.status;
    save.mutate(body, { onSuccess: onClose });
  };
  return (
    <Sheet
      open
      title={isNew ? "Add vehicle" : `Edit ${editing.registration}`}
      sub="Details used for compliance reminders, fuel efficiency and service planning."
      onClose={onClose}
      onSubmit={submit}
      submitLabel={isNew ? "Add vehicle" : "Save changes"}
      busy={save.isPending}
      error={save.error?.message}
    >
      <TextField label="Registration" value={f.registration} onChange={set("registration")} required maxLength={32} />
      <TextField label="Display name" value={f.name} onChange={set("name")} placeholder="e.g. Isuzu Truck 1" />
      <TextField label="Make" value={f.make} onChange={set("make")} />
      <TextField label="Model" value={f.model} onChange={set("model")} />
      <TextField label="Year" type="number" min="1950" step="1" value={f.year} onChange={set("year")} />
      <TextField label="Category" value={f.category} onChange={set("category")} placeholder="Truck, van, bike…" />
      <SelectField
        label="Fuel type"
        value={f.fuel_type}
        onChange={set("fuel_type")}
        options={["diesel", "petrol", "electric", "hybrid", "lpg"].map((x) => ({ value: x, label: label(x) }))}
      />
      <TextField label="Odometer (km)" type="number" value={f.odometer_km} onChange={set("odometer_km")} hint="Refuels and services move this forward automatically." />
      <TextField label="Tank capacity (L)" type="number" value={f.tank_capacity_l} onChange={set("tank_capacity_l")} />
      <TextField label="Expected L/100 km" type="number" value={f.baseline_l_per_100km} onChange={set("baseline_l_per_100km")} hint="Baseline for spotting unusual fuel use." />
      <TextField label="Insurance expires" type="date" value={f.insurance_expiry} onChange={set("insurance_expiry")} />
      <TextField label="Licence disc expires" type="date" value={f.licence_expiry} onChange={set("licence_expiry")} />
      <TextField label="Group" value={f.group_name} onChange={set("group_name")} placeholder="Depot or department" />
      <TextField label="VIN" value={f.vin} onChange={set("vin")} maxLength={32} />
      <TextField
        label="GPS tracker"
        value={f.traccar_device_id ? `Tracker ${f.traccar_device_id}` : "No tracker"}
        onChange={() => {}}
        disabled
        hint="Trackers are fitted and linked by Intrafleet. Contact them to add or move one."
      />
      {!isNew && (
        <SelectField
          label="Status"
          value={f.status}
          onChange={set("status")}
          options={["active", "in_workshop", "out_of_service"].map((x) => ({ value: x, label: label(x) }))}
        />
      )}
    </Sheet>
  );
}

/** Speed limit and who gets the email, for one vehicle. Company admins only. */
function SpeedAlertSheet({ v, onClose }: { v: VehicleRec; onClose: () => void }) {
  const [limit, setLimit] = useState(v.speed_limit_kmh?.toString() ?? "");
  const [emails, setEmails] = useState((v.alert_emails ?? []).join(", "));
  const [problem, setProblem] = useState<string | null>(null);
  const save = useSave<{ speed_limit_kmh: number | null; alert_emails: string[] }>("PUT", () => `/vehicles/${v.id}/speed-alert`);
  const submit = () => {
    const list = emails.split(/[\s,;]+/).map((e) => e.trim()).filter(Boolean);
    const kmh = numOrNull(limit);
    if (kmh != null && (kmh < 10 || kmh > 250)) return setProblem("Set a limit between 10 and 250 km/h, or leave it blank to turn alerts off.");
    if (list.length > 10) return setProblem("Up to 10 email addresses per vehicle.");
    const bad = list.find((e) => !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(e));
    if (bad) return setProblem(`"${bad}" doesn't look like an email address.`);
    setProblem(null);
    save.mutate({ speed_limit_kmh: kmh, alert_emails: list }, { onSuccess: onClose });
  };
  return (
    <Sheet
      open
      title={`Speed alert · ${v.registration}`}
      sub="When this vehicle goes over its limit, an alert appears under Alerts and each address below gets one email per spell of speeding."
      onClose={onClose}
      onSubmit={submit}
      submitLabel="Save speed alert"
      busy={save.isPending}
      error={problem ?? save.error?.message}
    >
      <TextField label="Speed limit (km/h)" type="number" min="10" step="1" value={limit} onChange={setLimit} hint="Leave blank to turn speed alerts off." />
      <TextField label="Email alerts to" value={emails} onChange={setEmails} placeholder="owner@company.com, manager@company.com" hint="Separate addresses with commas. Up to 10." wide />
    </Sheet>
  );
}

function SpeedAlertCell({ v }: { v: VehicleRec }) {
  if (v.speed_limit_kmh == null) return <span className="text-ops-faint">Off</span>;
  const n = v.alert_emails?.length ?? 0;
  return (
    <span>
      <Pill tone="info">{v.speed_limit_kmh} km/h</Pill>
      <span className="block text-[12px] text-ops-muted">{n === 0 ? "In app only" : `${n} email${n === 1 ? "" : "s"}`}</span>
    </span>
  );
}

function AssignSelect({ v }: { v: VehicleRec }) {
  const drivers = useDrivers();
  const canEdit = useCanEdit();
  const assign = useSave<{ driver_id: string | null }>("PUT", () => `/vehicles/${v.id}/driver`);
  const current = drivers.data?.find((d) => d.id === v.assigned_driver_id);
  if (!canEdit) return <span>{current?.full_name ?? <span className="text-ops-faint">Unassigned</span>}</span>;
  const options = (drivers.data ?? []).filter((d) => d.employment_status === "active");
  return (
    <span className="inline-flex flex-col">
      <select
        aria-label={`Driver for ${v.registration}`}
        className="h-8 max-w-[200px] rounded-md border border-ops-line bg-ops-panel px-2 text-[13px] text-ops-ink focus:border-ops-blue"
        value={v.assigned_driver_id ?? ""}
        disabled={assign.isPending}
        onChange={(e) => assign.mutate({ driver_id: e.target.value || null })}
      >
        <option value="">Unassigned</option>
        {options.map((d) => (
          <option key={d.id} value={d.id}>
            {d.full_name}
            {d.vehicle_registration && d.id !== v.assigned_driver_id ? ` (now on ${d.vehicle_registration})` : ""}
          </option>
        ))}
      </select>
      {assign.error && <span className="mt-0.5 text-[11.5px] text-ops-coral">{assign.error.message}</span>}
    </span>
  );
}

export default function VehiclesTab() {
  const vehicles = useVehicles();
  const history = useAssignments();
  const canEdit = useCanEdit();
  const isAdmin = useIsAdmin();
  const [editing, setEditing] = useState<VehicleRec | "new" | null>(null);
  const [alerting, setAlerting] = useState<VehicleRec | null>(null);
  const remove = useSave<{ id: string }>("DELETE", (b) => `/vehicles/${b.id}`);
  const rows = vehicles.data ?? [];

  return (
    <div className="space-y-5">
      <Panel
        eyebrow="Vehicles and drivers"
        title={`${rows.length} vehicle${rows.length === 1 ? "" : "s"} · ${rows.filter((v) => v.assigned_driver_id).length} with a driver`}
        sub="Pick a driver on any row to assign them. A driver holds one vehicle at a time, so picking someone already on another vehicle moves them."
        actions={isAdmin && <Button variant="primary" onClick={() => setEditing("new")}>Add vehicle</Button>}
        flush
      >
        <ErrorNote error={vehicles.error ?? remove.error} />
        {vehicles.isLoading ? (
          <Empty>Loading vehicles…</Empty>
        ) : rows.length === 0 ? (
          <Empty>No vehicles yet.{isAdmin ? " Add your first vehicle to start recording." : ""}</Empty>
        ) : (
          <Table head={["Registration", "Driver", "Odometer", "Insurance", "Licence disc", "Speed alert", "Status", ""]} minWidth={960}>
            {rows.map((v) => (
              <tr key={v.id}>
                <Td>
                  <span className="font-semibold text-ops-ink">{v.registration}</span>
                  {v.name && <span className="block text-[12px] text-ops-muted">{v.name}</span>}
                </Td>
                <Td>
                  <AssignSelect v={v} />
                </Td>
                <Td mono>{v.odometer_km != null ? `${v.odometer_km.toLocaleString("en-US")} km` : "—"}</Td>
                <Td><ExpiryPill iso={v.insurance_expiry} /></Td>
                <Td><ExpiryPill iso={v.licence_expiry} /></Td>
                <Td><SpeedAlertCell v={v} /></Td>
                <Td><Pill tone={STATUS_TONE[v.status] ?? "neutral"}>{label(v.status)}</Pill></Td>
                <Td className="text-right">
                  {isAdmin && <RowButton onClick={() => setAlerting(v)}>Speed alert</RowButton>}
                  {canEdit && <RowButton onClick={() => setEditing(v)}>Edit</RowButton>}
                  {isAdmin && <DeleteButton what={v.registration} busy={remove.isPending} onConfirm={() => remove.mutate({ id: v.id })} />}
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Panel>

      <Panel eyebrow="History" title="Driver assignments" sub="Who had which vehicle, and when." flush>
        {(history.data ?? []).length === 0 ? (
          <Empty>No assignments yet.</Empty>
        ) : (
          <Table head={["Vehicle", "Driver", "From", "To", "Notes"]} minWidth={620}>
            {history.data!.slice(0, 50).map((a) => (
              <tr key={a.id}>
                <Td className="font-semibold">{a.registration}</Td>
                <Td>{a.driver_name}</Td>
                <Td>{new Date(a.started_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}</Td>
                <Td>{a.ended_at ? new Date(a.ended_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : <Pill tone="good">Current</Pill>}</Td>
                <Td wrap>{a.notes ?? ""}</Td>
              </tr>
            ))}
          </Table>
        )}
      </Panel>

      {alerting && <SpeedAlertSheet key={alerting.id} v={alerting} onClose={() => setAlerting(null)} />}
      {editing && <VehicleSheet key={editing === "new" ? "new" : editing.id} editing={editing} onClose={() => setEditing(null)} />}
    </div>
  );
}
