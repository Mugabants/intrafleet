"use client";
import { useState } from "react";
import { Button, Empty, Panel, Table, Td } from "@/components/ops/ui";
import {
  EXPENSE_CATEGORIES, label, money, orNull, shortDate, todayIso, useCanEdit, useExpenses, useOrgCurrency, useSave, useVehicles,
  type ExpenseRec,
} from "@/lib/records";
import { DeleteButton, ErrorNote, RowButton, SelectField, Sheet, TextArea, TextField } from "./form";

type Form = Record<"vehicle_id" | "category" | "amount" | "currency" | "incurred_on" | "description", string>;

function ExpenseSheet({ editing, onClose }: { editing: ExpenseRec | "new"; onClose: () => void }) {
  const isNew = editing === "new";
  const r = isNew ? undefined : editing;
  const vehicles = useVehicles();
  const currency = useOrgCurrency();
  const [f, setF] = useState<Form>({
    vehicle_id: r?.vehicle_id ?? "",
    category: r?.category ?? "tolls",
    amount: r?.amount.toString() ?? "",
    currency: r?.currency ?? currency,
    incurred_on: r?.incurred_on ?? todayIso(),
    description: r?.description ?? "",
  });
  const set = (k: keyof Form) => (v: string) => setF((s) => ({ ...s, [k]: v }));
  const save = useSave<Record<string, unknown>>(isNew ? "POST" : "PATCH", () => (isNew ? "/expenses" : `/expenses/${r!.id}`));
  const submit = () =>
    save.mutate(
      {
        vehicle_id: orNull(f.vehicle_id),
        category: f.category,
        amount: Number(f.amount),
        currency: f.currency.trim().toUpperCase(),
        incurred_on: f.incurred_on,
        description: orNull(f.description),
      },
      { onSuccess: onClose },
    );
  return (
    <Sheet
      open
      title={isNew ? "Add expense" : "Edit expense"}
      sub="Running costs other than fuel and maintenance."
      onClose={onClose}
      onSubmit={submit}
      submitLabel={isNew ? "Save expense" : "Save changes"}
      busy={save.isPending}
      error={save.error?.message}
    >
      <SelectField label="Category" required value={f.category} onChange={set("category")} options={EXPENSE_CATEGORIES.map((x) => ({ value: x, label: label(x) }))} />
      <SelectField
        label="Vehicle"
        value={f.vehicle_id}
        onChange={set("vehicle_id")}
        current={r?.registration}
        options={[{ value: "", label: "Whole fleet" }, ...(vehicles.data ?? []).map((v) => ({ value: v.id, label: v.registration }))]}
      />
      <TextField label="Amount" type="number" value={f.amount} onChange={set("amount")} required />
      <TextField label="Currency" value={f.currency} onChange={set("currency")} required maxLength={3} />
      <TextField label="Date" type="date" value={f.incurred_on} onChange={set("incurred_on")} required />
      <TextArea label="Description" value={f.description} onChange={set("description")} />
    </Sheet>
  );
}

export default function ExpensesTab() {
  const log = useExpenses();
  const canEdit = useCanEdit();
  const [editing, setEditing] = useState<ExpenseRec | "new" | null>(null);
  const remove = useSave<{ id: string }>("DELETE", (b) => `/expenses/${b.id}`);
  const rows = log.data ?? [];

  return (
    <div className="space-y-5">
      <Panel
        eyebrow="Other expenses"
        title={rows.length ? `${rows.length} expense${rows.length === 1 ? "" : "s"} recorded` : "Other running costs"}
        sub="Tolls, insurance, licensing, parking, fines and the like. Leave the vehicle empty for a fleet-wide cost."
        actions={canEdit && <Button variant="primary" onClick={() => setEditing("new")}>Add expense</Button>}
        flush
      >
        <ErrorNote error={log.error ?? remove.error} />
        {log.isLoading ? (
          <Empty>Loading expenses…</Empty>
        ) : rows.length === 0 ? (
          <Empty>No expenses recorded yet.</Empty>
        ) : (
          <Table head={["Date", "Category", "Vehicle", "Amount", "Description", ""]} minWidth={760}>
            {rows.map((r) => (
              <tr key={r.id}>
                <Td>{shortDate(r.incurred_on)}</Td>
                <Td>{label(r.category)}</Td>
                <Td className="font-semibold">{r.registration ?? <span className="font-normal text-ops-muted">Whole fleet</span>}</Td>
                <Td mono>{money(r.amount, r.currency)}</Td>
                <Td wrap>{r.description ?? ""}</Td>
                <Td className="text-right">
                  {canEdit && (
                    <>
                      <RowButton onClick={() => setEditing(r)}>Edit</RowButton>
                      <DeleteButton what="expense" busy={remove.isPending} onConfirm={() => remove.mutate({ id: r.id })} />
                    </>
                  )}
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Panel>
      {editing && <ExpenseSheet key={editing === "new" ? "new" : editing.id} editing={editing} onClose={() => setEditing(null)} />}
    </div>
  );
}
