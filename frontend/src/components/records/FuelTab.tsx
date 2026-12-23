"use client";
import { useMemo, useState } from "react";
import { Button, Empty, Panel, Table, Td } from "@/components/ops/ui";
import {
  driverAfterPick, localDateTime, money, numOrNull, orNull, useCanEdit, useDrivers, useFuelLog, useOrgCurrency, useSave, useVehicles, type FuelRec,
} from "@/lib/records";
import { DeleteButton, ErrorNote, RowButton, SelectField, Sheet, TextArea, TextField } from "./form";

type Form = Record<"vehicle_id" | "driver_id" | "occurred_at" | "litres" | "price_per_litre" | "total_cost" | "currency" | "station" | "odometer_km" | "notes", string>;

function FuelSheet({ editing, onClose }: { editing: FuelRec | "new"; onClose: () => void }) {
  const isNew = editing === "new";
  const r = isNew ? undefined : editing;
  const vehicles = useVehicles();
  const drivers = useDrivers();
  const currency = useOrgCurrency();
  const first = vehicles.data?.[0];
  const [f, setF] = useState<Form>({
    vehicle_id: r?.vehicle_id ?? first?.id ?? "",
    driver_id: r?.driver_id ?? first?.assigned_driver_id ?? "",
    occurred_at: localDateTime(r ? new Date(r.occurred_at) : new Date()),
    litres: r?.litres.toString() ?? "",
    price_per_litre: r?.price_per_litre?.toString() ?? "",
    total_cost: r?.total_cost?.toString() ?? "",
    currency: r?.currency ?? currency,
    station: r?.station ?? "",
    odometer_km: r?.odometer_km?.toString() ?? "",
    notes: r?.notes ?? "",
  });
  const set = (k: keyof Form) => (v: string) => setF((s) => ({ ...s, [k]: v }));
  // picking a vehicle fills in its current driver (still changeable)
  const pickVehicle = (id: string) =>
    setF((s) => ({ ...s, vehicle_id: id, driver_id: driverAfterPick(vehicles.data ?? [], s.vehicle_id, id, s.driver_id) }));
  const save = useSave<Record<string, unknown>>(isNew ? "POST" : "PATCH", () => (isNew ? "/fuel" : `/fuel/${r!.id}`));
  const workedOut = (s: Form) => (s.litres && s.price_per_litre ? (Number(s.litres) * Number(s.price_per_litre)).toFixed(2) : null);
  const computed = workedOut(f);
  // a saved total that was just litres × price follows a correction to either; one typed from the receipt stays
  const setPart = (k: "litres" | "price_per_litre") => (v: string) =>
    setF((s) => {
      const next = { ...s, [k]: v };
      const was = workedOut(s);
      return s.total_cost && was && Number(s.total_cost) === Number(was) ? { ...next, total_cost: workedOut(next) ?? "" } : next;
    });
  const submit = () =>
    save.mutate(
      {
        vehicle_id: f.vehicle_id,
        driver_id: orNull(f.driver_id),
        occurred_at: new Date(f.occurred_at).toISOString(),
        litres: Number(f.litres),
        price_per_litre: numOrNull(f.price_per_litre),
        total_cost: numOrNull(f.total_cost),
        currency: f.currency.trim().toUpperCase(),
        station: orNull(f.station),
        odometer_km: numOrNull(f.odometer_km),
        notes: orNull(f.notes),
      },
      { onSuccess: onClose },
    );
  return (
    <Sheet
      open
      title={isNew ? "Record a refuel" : "Edit refuel"}
      sub="From the fuel receipt or card statement."
      onClose={onClose}
      onSubmit={submit}
      submitLabel={isNew ? "Save refuel" : "Save changes"}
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
        options={[{ value: "", label: "Not recorded" }, ...(drivers.data ?? []).map((d) => ({ value: d.id, label: d.full_name }))]}
      />
      <TextField label="Date and time" type="datetime-local" value={f.occurred_at} onChange={set("occurred_at")} required />
      <TextField label="Litres" type="number" value={f.litres} onChange={setPart("litres")} required />
      <TextField label="Price per litre" type="number" value={f.price_per_litre} onChange={setPart("price_per_litre")} />
      <TextField
        label="Total paid"
        type="number"
        value={f.total_cost}
        onChange={set("total_cost")}
        placeholder={computed ?? ""}
        hint={computed && !f.total_cost ? `Left empty, it's worked out as ${computed}.` : undefined}
      />
      <TextField label="Currency" value={f.currency} onChange={set("currency")} required maxLength={3} hint="Three-letter code, e.g. USD or ZWG." />
      <TextField label="Odometer (km)" type="number" value={f.odometer_km} onChange={set("odometer_km")} />
      <TextField label="Station" value={f.station} onChange={set("station")} wide maxLength={120} />
      <TextArea label="Notes" value={f.notes} onChange={set("notes")} />
    </Sheet>
  );
}

export default function FuelTab() {
  const log = useFuelLog();
  const vehicles = useVehicles();
  const canEdit = useCanEdit();
  const [editing, setEditing] = useState<FuelRec | "new" | null>(null);
  const remove = useSave<{ id: string }>("DELETE", (b) => `/fuel/${b.id}`);
  const rows = log.data ?? [];
  const totals = useMemo(() => {
    const by = new Map<string, { litres: number; cost: number }>();
    for (const r of rows) {
      const t = by.get(r.currency) ?? { litres: 0, cost: 0 };
      t.litres += r.litres;
      t.cost += r.total_cost ?? 0;
      by.set(r.currency, t);
    }
    return [...by.entries()];
  }, [rows]);
  const noVehicles = !vehicles.isLoading && (vehicles.data ?? []).length === 0;

  return (
    <div className="space-y-5">
      <Panel
        eyebrow="Fuel log"
        title={rows.length ? `${rows.length} refuel${rows.length === 1 ? "" : "s"} recorded` : "Refuels"}
        sub={totals.length ? totals.map(([c, t]) => `${t.litres.toLocaleString("en-US", { maximumFractionDigits: 1 })} L · ${money(t.cost, c)}`).join("   ") : "Every refuel recorded here feeds the fuel page and cost per km."}
        actions={canEdit && <Button variant="primary" onClick={() => setEditing("new")}>Record refuel</Button>}
        flush
      >
        <ErrorNote error={log.error ?? remove.error} />
        {noVehicles && canEdit && <Empty>Add a vehicle first (Vehicles tab), then record its refuels.</Empty>}
        {log.isLoading ? (
          <Empty>Loading fuel log…</Empty>
        ) : rows.length === 0 ? (
          !noVehicles && <Empty>No refuels recorded yet.</Empty>
        ) : (
          <Table head={["Date", "Vehicle", "Driver", "Litres", "Price/L", "Total", "Odometer", "Station", ""]} minWidth={980}>
            {rows.map((r) => (
              <tr key={r.id}>
                <Td>{new Date(r.occurred_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}</Td>
                <Td className="font-semibold">{r.registration}</Td>
                <Td>{r.driver_name ?? <span className="text-ops-faint">—</span>}</Td>
                <Td mono>{r.litres.toLocaleString("en-US", { maximumFractionDigits: 2 })}</Td>
                <Td mono>{r.price_per_litre != null ? r.price_per_litre.toFixed(3) : "—"}</Td>
                <Td mono>{money(r.total_cost, r.currency)}</Td>
                <Td mono>{r.odometer_km != null ? r.odometer_km.toLocaleString("en-US") : "—"}</Td>
                <Td>{r.station ?? ""}</Td>
                <Td className="text-right">
                  {canEdit && (
                    <>
                      <RowButton onClick={() => setEditing(r)}>Edit</RowButton>
                      <DeleteButton what="refuel" busy={remove.isPending} onConfirm={() => remove.mutate({ id: r.id })} />
                    </>
                  )}
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Panel>
      {editing && <FuelSheet key={editing === "new" ? "new" : editing.id} editing={editing} onClose={() => setEditing(null)} />}
    </div>
  );
}
