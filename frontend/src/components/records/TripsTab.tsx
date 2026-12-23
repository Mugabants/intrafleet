"use client";
import { useState } from "react";
import { Button, Empty, Panel, Pill, Table, Td } from "@/components/ops/ui";
import { tripView } from "@/lib/ops/trips";
import {
  driverAfterPick, localDateTime, numOrNull, orNull, useCanEdit, useDrivers, useSave, useTrips, useVehicles, type TripRec, type TripStatus,
} from "@/lib/records";
import { DeleteButton, ErrorNote, RowButton, SelectField, Sheet, TextArea, TextField, useArmed } from "./form";

const STATUS_OPTIONS: { value: TripStatus; label: string }[] = [
  { value: "scheduled", label: "Scheduled" },
  { value: "in_progress", label: "Under way" },
  { value: "completed", label: "Completed" },
  { value: "cancelled", label: "Cancelled" },
];

type Form = Record<
  | "vehicle_id" | "driver_id" | "reference" | "origin" | "destination" | "status" | "planned_departure" | "planned_arrival"
  | "actual_departure" | "actual_arrival" | "planned_distance_km" | "start_odometer_km" | "end_odometer_km" | "stops"
  | "delivered" | "failed" | "notes",
  string
>;

const local = (iso: string | null) => (iso ? localDateTime(new Date(iso)) : "");
const iso = (s: string) => (s ? new Date(s).toISOString() : null);
const inHours = (h: number) => {
  const d = new Date(Date.now() + h * 3_600_000);
  d.setMinutes(Math.ceil(d.getMinutes() / 15) * 15, 0, 0);
  return d;
};

export const fmtWhen = (s: string | null) => (s ? new Date(s).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "—");

/** Plan a trip, log a past one in one go, or correct any field of an existing one. */
export function TripSheet({ editing, onClose }: { editing: TripRec | "new"; onClose: () => void }) {
  const isNew = editing === "new";
  const r = isNew ? undefined : editing;
  const vehicles = useVehicles();
  const drivers = useDrivers();
  const first = vehicles.data?.[0];
  const [f, setF] = useState<Form>({
    vehicle_id: r?.vehicle_id ?? first?.id ?? "",
    driver_id: r?.driver_id ?? first?.assigned_driver_id ?? "",
    reference: r?.reference ?? "",
    origin: r?.origin ?? "",
    destination: r?.destination ?? "",
    status: r?.status ?? "scheduled",
    planned_departure: r ? local(r.planned_departure) : localDateTime(inHours(1)),
    planned_arrival: r ? local(r.planned_arrival) : localDateTime(inHours(3)),
    actual_departure: local(r?.actual_departure ?? null),
    actual_arrival: local(r?.actual_arrival ?? null),
    planned_distance_km: r?.planned_distance_km?.toString() ?? "",
    start_odometer_km: r?.start_odometer_km?.toString() ?? "",
    end_odometer_km: r?.end_odometer_km?.toString() ?? "",
    stops: r?.stops.toString() ?? "0",
    delivered: r?.delivered?.toString() ?? "",
    failed: r?.failed?.toString() ?? "",
    notes: r?.notes ?? "",
  });
  const set = (k: keyof Form) => (v: string) => setF((s) => ({ ...s, [k]: v }));
  const pickVehicle = (id: string) =>
    setF((s) => ({ ...s, vehicle_id: id, driver_id: driverAfterPick(vehicles.data ?? [], s.vehicle_id, id, s.driver_id) }));
  const save = useSave<Record<string, unknown>>(isNew ? "POST" : "PATCH", () => (isNew ? "/trips" : `/trips/${r!.id}`));
  const started = f.status === "in_progress" || f.status === "completed";
  const done = f.status === "completed";
  const submit = () =>
    save.mutate(
      {
        vehicle_id: f.vehicle_id,
        driver_id: orNull(f.driver_id),
        reference: orNull(f.reference),
        origin: f.origin.trim(),
        destination: f.destination.trim(),
        status: f.status,
        planned_departure: iso(f.planned_departure),
        planned_arrival: iso(f.planned_arrival),
        actual_departure: started ? iso(f.actual_departure) : null,
        actual_arrival: done ? iso(f.actual_arrival) : null,
        planned_distance_km: numOrNull(f.planned_distance_km),
        start_odometer_km: started ? numOrNull(f.start_odometer_km) : null,
        end_odometer_km: done ? numOrNull(f.end_odometer_km) : null,
        stops: Number(f.stops || 0),
        delivered: done ? numOrNull(f.delivered) : null,
        failed: done ? numOrNull(f.failed) : null,
        notes: orNull(f.notes),
      },
      { onSuccess: onClose },
    );
  return (
    <Sheet
      open
      title={isNew ? "Plan a trip" : "Edit trip"}
      sub={isNew ? "Set the status to Completed to log a trip that has already happened." : undefined}
      onClose={onClose}
      onSubmit={submit}
      submitLabel={isNew ? "Save trip" : "Save changes"}
      busy={save.isPending}
      error={save.error?.message}
    >
      <SelectField
        label="Vehicle"
        required
        value={f.vehicle_id}
        onChange={pickVehicle}
        current={r?.registration}
        options={(vehicles.data ?? []).map((v) => ({ value: v.id, label: v.name ? `${v.registration} · ${v.name}` : v.registration }))}
      />
      <SelectField
        label="Driver"
        value={f.driver_id}
        onChange={set("driver_id")}
        current={r?.driver_name}
        options={[{ value: "", label: "Not set" }, ...(drivers.data ?? []).filter((d) => d.employment_status === "active" || d.id === f.driver_id).map((d) => ({ value: d.id, label: d.full_name }))]}
      />
      <TextField label="From" value={f.origin} onChange={set("origin")} required maxLength={160} />
      <TextField label="To" value={f.destination} onChange={set("destination")} required maxLength={160} />
      <TextField label="Planned departure" type="datetime-local" value={f.planned_departure} onChange={set("planned_departure")} required />
      <TextField label="Planned arrival" type="datetime-local" value={f.planned_arrival} onChange={set("planned_arrival")} required />
      <TextField label="Planned distance (km)" type="number" value={f.planned_distance_km} onChange={set("planned_distance_km")} />
      <TextField label="Drops / stops" type="number" step="1" value={f.stops} onChange={set("stops")} hint="Deliveries planned on this trip. 0 if none." />
      <TextField label="Reference" value={f.reference} onChange={set("reference")} maxLength={60} placeholder="Order or job number" />
      <SelectField label="Status" required value={f.status} onChange={set("status")} options={STATUS_OPTIONS} />
      {started && (
        <>
          <TextField label="Left at" type="datetime-local" value={f.actual_departure} onChange={set("actual_departure")} hint={f.actual_departure ? undefined : "Empty: now, or the planned time for a completed trip."} />
          <TextField label="Start odometer (km)" type="number" value={f.start_odometer_km} onChange={set("start_odometer_km")} />
        </>
      )}
      {done && (
        <>
          <TextField label="Arrived at" type="datetime-local" value={f.actual_arrival} onChange={set("actual_arrival")} hint={f.actual_arrival ? undefined : "Empty: now."} />
          <TextField label="End odometer (km)" type="number" value={f.end_odometer_km} onChange={set("end_odometer_km")} />
          <TextField label="Drops delivered" type="number" step="1" value={f.delivered} onChange={set("delivered")} />
          <TextField label="Drops failed" type="number" step="1" value={f.failed} onChange={set("failed")} />
        </>
      )}
      <TextArea label="Notes" value={f.notes} onChange={set("notes")} />
    </Sheet>
  );
}

/** Record the arrival: time, odometer and how the drops went. */
export function FinishSheet({ trip, onClose }: { trip: TripRec; onClose: () => void }) {
  const [at, setAt] = useState(localDateTime());
  const [odo, setOdo] = useState("");
  const [failed, setFailed] = useState(trip.stops ? "0" : "");
  const [delivered, setDelivered] = useState(trip.stops ? String(trip.stops) : "");
  const save = useSave<Record<string, unknown>>("POST", () => `/trips/${trip.id}/finish`);
  const est = trip.start_odometer_km != null && trip.planned_distance_km != null ? Math.round(trip.start_odometer_km + trip.planned_distance_km) : null;
  return (
    <Sheet
      open
      title={`Arrived: ${trip.registration}`}
      sub={`${trip.origin} → ${trip.destination}`}
      onClose={onClose}
      onSubmit={() => save.mutate({ at: iso(at), odometer_km: numOrNull(odo), delivered: numOrNull(delivered), failed: numOrNull(failed) }, { onSuccess: onClose })}
      submitLabel="Mark arrived"
      busy={save.isPending}
      error={save.error?.message}
    >
      <TextField label="Arrived at" type="datetime-local" value={at} onChange={setAt} required />
      <TextField
        label="End odometer (km)"
        type="number"
        value={odo}
        onChange={setOdo}
        placeholder={est != null ? `about ${est.toLocaleString("en-US")}` : ""}
        hint={trip.start_odometer_km != null ? `Left at ${trip.start_odometer_km.toLocaleString("en-US")} km.` : "Gives the real distance driven."}
      />
      {trip.stops > 0 && (
        <>
          <TextField label="Drops delivered" type="number" step="1" value={delivered} onChange={setDelivered} hint={`${trip.stops} planned.`} />
          <TextField label="Drops failed" type="number" step="1" value={failed} onChange={setFailed} />
        </>
      )}
    </Sheet>
  );
}

/** Start / Arrived / Edit / Cancel buttons for one trip row. */
export function TripActions({ trip, onEdit, onFinish }: { trip: TripRec; onEdit: () => void; onFinish: () => void }) {
  const start = useSave<Record<string, unknown>>("POST", () => `/trips/${trip.id}/start`);
  const cancel = useSave<Record<string, unknown>>("POST", () => `/trips/${trip.id}/cancel`);
  const [armed, setArmed] = useArmed();
  const err = start.error ?? cancel.error;
  return (
    <span className="inline-flex flex-wrap items-center justify-end gap-0.5">
      {trip.status === "scheduled" && (
        <RowButton onClick={() => start.mutate({})} disabled={start.isPending}>
          {start.isPending ? "Starting…" : "Start"}
        </RowButton>
      )}
      {(trip.status === "scheduled" || trip.status === "in_progress") && <RowButton onClick={onFinish}>Arrived</RowButton>}
      <RowButton onClick={onEdit}>Edit</RowButton>
      {(trip.status === "scheduled" || trip.status === "in_progress") &&
        (armed ? (
          <RowButton tone="coral" onClick={() => cancel.mutate({})} disabled={cancel.isPending}>
            Confirm cancel
          </RowButton>
        ) : (
          <RowButton tone="coral" onClick={() => setArmed(true)}>
            Cancel
          </RowButton>
        ))}
      {err && (
        <span role="alert" className="basis-full text-right text-[11.5px] text-ops-coral">
          {(err as Error).message}
        </span>
      )}
    </span>
  );
}

export default function TripsTab() {
  const trips = useTrips();
  const vehicles = useVehicles();
  const canEdit = useCanEdit();
  const [editing, setEditing] = useState<TripRec | "new" | null>(null);
  const [finishing, setFinishing] = useState<TripRec | null>(null);
  const remove = useSave<{ id: string }>("DELETE", (b) => `/trips/${b.id}`);
  const rows = trips.data ?? [];
  const noVehicles = !vehicles.isLoading && (vehicles.data ?? []).length === 0;

  return (
    <div className="space-y-5">
      <Panel
        eyebrow="Trips"
        title={rows.length ? `${rows.length} trip${rows.length === 1 ? "" : "s"} in the last 100 days and ahead` : "Trips"}
        sub="Plan trips, mark them started and arrived, or log past ones. They feed the Routes and Analytics pages."
        actions={canEdit && <Button variant="primary" onClick={() => setEditing("new")}>Plan trip</Button>}
        flush
      >
        <ErrorNote error={trips.error ?? remove.error} />
        {noVehicles && canEdit && <Empty>Add a vehicle first (Vehicles tab), then plan its trips.</Empty>}
        {trips.isLoading ? (
          <Empty>Loading trips…</Empty>
        ) : rows.length === 0 ? (
          !noVehicles && <Empty>No trips recorded yet.</Empty>
        ) : (
          <Table head={["Departs", "Vehicle", "Driver", "Route", "Status", "Distance", "Drops", ""]} minWidth={1060}>
            {rows.map((t) => {
              const s = tripView(t);
              return (
                <tr key={t.id}>
                  <Td>{fmtWhen(t.planned_departure)}</Td>
                  <Td className="font-semibold">{t.registration}</Td>
                  <Td>{t.driver_name ?? <span className="text-ops-faint">—</span>}</Td>
                  <Td wrap>
                    {t.origin} <span className="text-ops-faint">→</span> {t.destination}
                    {t.reference && <span className="block text-[12px] text-ops-muted">{t.reference}</span>}
                  </Td>
                  <Td>
                    <Pill tone={s.tone}>{s.label}</Pill>
                  </Td>
                  <Td mono>{t.distance_km != null ? `${t.distance_km.toLocaleString("en-US")} km` : t.planned_distance_km != null ? `${t.planned_distance_km.toLocaleString("en-US")} km planned` : "—"}</Td>
                  <Td mono>{t.stops ? `${t.delivered ?? "–"}/${t.stops}` : "—"}</Td>
                  <Td className="text-right">
                    {canEdit && (
                      <span className="inline-flex items-center">
                        <TripActions trip={t} onEdit={() => setEditing(t)} onFinish={() => setFinishing(t)} />
                        <DeleteButton what="trip" busy={remove.isPending} onConfirm={() => remove.mutate({ id: t.id })} />
                      </span>
                    )}
                  </Td>
                </tr>
              );
            })}
          </Table>
        )}
      </Panel>
      {editing && <TripSheet key={editing === "new" ? "new" : editing.id} editing={editing} onClose={() => setEditing(null)} />}
      {finishing && <FinishSheet key={finishing.id} trip={finishing} onClose={() => setFinishing(null)} />}
    </div>
  );
}
