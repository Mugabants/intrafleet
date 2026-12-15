"use client";
import { useState } from "react";
import { Button, Empty, Panel, Pill, Table, Td, type Tone } from "@/components/ops/ui";
import { label, orNull, useCanEdit, useDrivers, useSave, type DriverRec, type DriverStatus } from "@/lib/records";
import { DeleteButton, ErrorNote, RowButton, SelectField, Sheet, TextField } from "./form";
import { ExpiryPill } from "./VehiclesTab";

const STATUS_TONE: Record<DriverStatus, Tone> = { active: "good", on_leave: "watch", suspended: "bad" };

type Form = { full_name: string; phone: string; email: string; licence_number: string; licence_expiry: string; employment_status: DriverStatus };

function DriverSheet({ editing, onClose }: { editing: DriverRec | "new"; onClose: () => void }) {
  const isNew = editing === "new";
  const d = isNew ? undefined : editing;
  const [f, setF] = useState<Form>({
    full_name: d?.full_name ?? "",
    phone: d?.phone ?? "",
    email: d?.email ?? "",
    licence_number: d?.licence_number ?? "",
    licence_expiry: d?.licence_expiry ?? "",
    employment_status: d?.employment_status ?? "active",
  });
  const set = (k: keyof Form) => (v: string) => setF((s) => ({ ...s, [k]: v }));
  const save = useSave<Record<string, unknown>>(isNew ? "POST" : "PATCH", () => (isNew ? "/drivers" : `/drivers/${d!.id}`));
  const submit = () =>
    save.mutate(
      {
        full_name: f.full_name.trim(),
        phone: orNull(f.phone),
        email: orNull(f.email),
        licence_number: orNull(f.licence_number),
        licence_expiry: orNull(f.licence_expiry),
        employment_status: f.employment_status,
      },
      { onSuccess: onClose },
    );
  const handsBack = d?.vehicle_registration && f.employment_status !== "active";
  return (
    <Sheet
      open
      title={isNew ? "Add driver" : `Edit ${d!.full_name}`}
      onClose={onClose}
      onSubmit={submit}
      submitLabel={isNew ? "Add driver" : "Save changes"}
      busy={save.isPending}
      error={save.error?.message}
    >
      <TextField label="Full name" value={f.full_name} onChange={set("full_name")} required wide maxLength={160} />
      <TextField label="Phone" type="tel" value={f.phone} onChange={set("phone")} maxLength={40} />
      <TextField label="Email" type="email" value={f.email} onChange={set("email")} />
      <TextField label="Licence number" value={f.licence_number} onChange={set("licence_number")} maxLength={60} />
      <TextField label="Licence expires" type="date" value={f.licence_expiry} onChange={set("licence_expiry")} />
      <SelectField
        label="Status"
        value={f.employment_status}
        onChange={set("employment_status")}
        options={(["active", "on_leave", "suspended"] as const).map((x) => ({ value: x, label: label(x) }))}
        hint={handsBack ? `Saving hands ${d!.vehicle_registration} back, so it can go to another driver.` : undefined}
      />
    </Sheet>
  );
}

export default function DriversTab() {
  const drivers = useDrivers();
  const canEdit = useCanEdit();
  const [editing, setEditing] = useState<DriverRec | "new" | null>(null);
  const remove = useSave<{ id: string }>("DELETE", (b) => `/drivers/${b.id}`);
  const rows = drivers.data ?? [];

  return (
    <div className="space-y-5">
      <Panel
        eyebrow="Drivers"
        title={`${rows.length} driver${rows.length === 1 ? "" : "s"} · ${rows.filter((d) => d.vehicle_id).length} on a vehicle`}
        sub="Assign vehicles from the Vehicles tab. Licences expiring within 30 days are flagged."
        actions={canEdit && <Button variant="primary" onClick={() => setEditing("new")}>Add driver</Button>}
        flush
      >
        <ErrorNote error={drivers.error ?? remove.error} />
        {drivers.isLoading ? (
          <Empty>Loading drivers…</Empty>
        ) : rows.length === 0 ? (
          <Empty>No drivers yet.{canEdit ? " Add your drivers, then assign them to vehicles." : ""}</Empty>
        ) : (
          <Table head={["Name", "Phone", "Licence", "Licence expires", "Status", "Vehicle", ""]} minWidth={820}>
            {rows.map((d) => (
              <tr key={d.id}>
                <Td>
                  <span className="font-semibold text-ops-ink">{d.full_name}</span>
                  {d.email && <span className="block text-[12px] text-ops-muted">{d.email}</span>}
                </Td>
                <Td>{d.phone ?? "—"}</Td>
                <Td mono>{d.licence_number ?? "—"}</Td>
                <Td><ExpiryPill iso={d.licence_expiry} /></Td>
                <Td><Pill tone={STATUS_TONE[d.employment_status] ?? "neutral"}>{label(d.employment_status)}</Pill></Td>
                <Td>{d.vehicle_registration ?? <span className="text-ops-faint">None</span>}</Td>
                <Td className="text-right">
                  {canEdit && (
                    <>
                      <RowButton onClick={() => setEditing(d)}>Edit</RowButton>
                      <DeleteButton what={d.full_name} busy={remove.isPending} onConfirm={() => remove.mutate({ id: d.id })} />
                    </>
                  )}
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Panel>
      {editing && <DriverSheet key={editing === "new" ? "new" : editing.id} editing={editing} onClose={() => setEditing(null)} />}
    </div>
  );
}
