"use client";
import { useState } from "react";
import { Button, Empty, Panel, Pill, Table, Td, type Tone } from "@/components/ops/ui";
import {
  MAINT_KINDS, MAINT_STATUSES, label, money, numOrNull, orNull, shortDate, todayIso, useCanEdit, useMaintenance, useOrgCurrency,
  useSave, useVehicles, type MaintRec,
} from "@/lib/records";
import { DeleteButton, ErrorNote, RowButton, SelectField, Sheet, TextArea, TextField } from "./form";

const STATUS_TONE: Record<MaintRec["status"], Tone> = { scheduled: "info", in_workshop: "watch", completed: "good" };

type Form = Record<
  "vehicle_id" | "kind" | "status" | "description" | "performed_on" | "odometer_km" | "cost" | "currency" | "workshop" | "next_due_on" | "next_due_km" | "notes",
  string
>;

function MaintSheet({ editing, onClose }: { editing: MaintRec | "new"; onClose: () => void }) {
  const isNew = editing === "new";
  const r = isNew ? undefined : editing;
  const vehicles = useVehicles();
  const currency = useOrgCurrency();
  const [f, setF] = useState<Form>({
    vehicle_id: r?.vehicle_id ?? vehicles.data?.[0]?.id ?? "",
    kind: r?.kind ?? "service",
    status: r?.status ?? "completed",
    description: r?.description ?? "",
    performed_on: r?.performed_on ?? todayIso(),
    odometer_km: r?.odometer_km?.toString() ?? "",
    cost: r?.cost?.toString() ?? "",
    currency: r?.currency ?? currency,
    workshop: r?.workshop ?? "",
    next_due_on: r?.next_due_on ?? "",
    next_due_km: r?.next_due_km?.toString() ?? "",
    notes: r?.notes ?? "",
  });
  const set = (k: keyof Form) => (v: string) => setF((s) => ({ ...s, [k]: v }));
  const save = useSave<Record<string, unknown>>(isNew ? "POST" : "PATCH", () => (isNew ? "/maintenance" : `/maintenance/${r!.id}`));
  const submit = () => {
    const cost = numOrNull(f.cost);
    const body: Record<string, unknown> = {
      kind: f.kind,
      status: f.status,
      description: f.description.trim(),
      performed_on: f.performed_on,
      odometer_km: numOrNull(f.odometer_km),
      cost,
      currency: cost != null ? f.currency.trim().toUpperCase() : orNull(f.currency)?.toUpperCase() ?? null,
      workshop: orNull(f.workshop),
      next_due_on: orNull(f.next_due_on),
      next_due_km: numOrNull(f.next_due_km),
      notes: orNull(f.notes),
    };
    if (isNew) body.vehicle_id = f.vehicle_id;
    save.mutate(body, { onSuccess: onClose });
  };
  return (
    <Sheet
      open
      title={isNew ? "Log maintenance" : "Edit maintenance"}
      sub="A job marked “In workshop” shows the vehicle as in the workshop until the job is completed."
      onClose={onClose}
      onSubmit={submit}
      submitLabel={isNew ? "Save" : "Save changes"}
      busy={save.isPending}
      error={save.error?.message}
    >
      <SelectField
        label="Vehicle"
        required
        value={f.vehicle_id}
        onChange={set("vehicle_id")}
        disabled={!isNew}
        current={r?.registration}
        options={(vehicles.data ?? []).map((v) => ({ value: v.id, label: v.name ? `${v.registration} · ${v.name}` : v.registration }))}
      />
      <SelectField label="Type" required value={f.kind} onChange={set("kind")} options={MAINT_KINDS.map((x) => ({ value: x, label: label(x) }))} />
      <SelectField label="Status" required value={f.status} onChange={set("status")} options={MAINT_STATUSES.map((x) => ({ value: x, label: label(x) }))} />
      <TextField label={f.status === "scheduled" ? "Planned date" : "Date"} type="date" value={f.performed_on} onChange={set("performed_on")} required />
      <TextField label="What was done" value={f.description} onChange={set("description")} required wide maxLength={2000} placeholder="e.g. 10,000 km service, oil and filters" />
      <TextField label="Odometer (km)" type="number" value={f.odometer_km} onChange={set("odometer_km")} />
      <TextField label="Workshop" value={f.workshop} onChange={set("workshop")} maxLength={120} />
      <TextField label="Cost" type="number" value={f.cost} onChange={set("cost")} />
      <TextField label="Currency" value={f.currency} onChange={set("currency")} maxLength={3} required={f.cost !== ""} />
      <TextField label="Next due date" type="date" value={f.next_due_on} onChange={set("next_due_on")} />
      <TextField label="Next due at (km)" type="number" value={f.next_due_km} onChange={set("next_due_km")} />
      <TextArea label="Notes" value={f.notes} onChange={set("notes")} />
    </Sheet>
  );
}

export default function MaintenanceTab() {
  const log = useMaintenance();
  const canEdit = useCanEdit();
  const [editing, setEditing] = useState<MaintRec | "new" | null>(null);
  const remove = useSave<{ id: string }>("DELETE", (b) => `/maintenance/${b.id}`);
  const rows = log.data ?? [];
  const open = rows.filter((r) => r.status !== "completed").length;

  return (
    <div className="space-y-5">
      <Panel
        eyebrow="Maintenance log"
        title={rows.length ? `${rows.length} job${rows.length === 1 ? "" : "s"} · ${open} open` : "Services and repairs"}
        sub="Services, repairs, tyres and inspections, with when the next one is due."
        actions={canEdit && <Button variant="primary" onClick={() => setEditing("new")}>Log maintenance</Button>}
        flush
      >
        <ErrorNote error={log.error ?? remove.error} />
        {log.isLoading ? (
          <Empty>Loading maintenance…</Empty>
        ) : rows.length === 0 ? (
          <Empty>No maintenance logged yet.</Empty>
        ) : (
          <Table head={["Date", "Vehicle", "Type", "Status", "What was done", "Workshop", "Cost", "Next due", ""]} minWidth={1040}>
            {rows.map((r) => (
              <tr key={r.id}>
                <Td>{shortDate(r.performed_on)}</Td>
                <Td className="font-semibold">{r.registration}</Td>
                <Td>{label(r.kind)}</Td>
                <Td><Pill tone={STATUS_TONE[r.status]}>{label(r.status)}</Pill></Td>
                <Td wrap>{r.description}</Td>
                <Td>{r.workshop ?? ""}</Td>
                <Td mono>{money(r.cost, r.currency)}</Td>
                <Td>
                  {[r.next_due_on && shortDate(r.next_due_on), r.next_due_km != null && `${r.next_due_km.toLocaleString("en-US")} km`]
                    .filter(Boolean)
                    .join(" · ") || "—"}
                </Td>
                <Td className="text-right">
                  {canEdit && (
                    <>
                      <RowButton onClick={() => setEditing(r)}>Edit</RowButton>
                      <DeleteButton what="maintenance job" busy={remove.isPending} onConfirm={() => remove.mutate({ id: r.id })} />
                    </>
                  )}
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Panel>
      {editing && <MaintSheet key={editing === "new" ? "new" : editing.id} editing={editing} onClose={() => setEditing(null)} />}
    </div>
  );
}
