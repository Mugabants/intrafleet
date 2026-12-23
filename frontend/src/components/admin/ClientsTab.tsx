"use client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ErrorNote, InviteReady, RowButton, Sheet, TextField, type EmailStatus } from "@/components/records/form";
import { Button, Empty, PageHeader, Panel, Pill, Table, Td } from "@/components/ops/ui";
import { api, viewAs } from "@/lib/api";
import { shortDate } from "@/lib/records";
import { inviteLink, useAdminWrite, type Client } from "./shared";

type Created = { id: string; name: string; invite: { token: string; expires_at: string; email_status: EmailStatus } };

function NewClientSheet({ onClose }: { onClose: () => void }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [person, setPerson] = useState("");
  const [created, setCreated] = useState<Created | null>(null);
  const create = useAdminWrite(
    (body: { name: string; admin_email: string; admin_name: string | null }) =>
      api<Created>("/platform/clients", { method: "POST", body: JSON.stringify(body) }),
    setCreated,
  );
  if (created) {
    return (
      <Sheet open title={`${created.name} is ready`} sub={`Invitation for ${email.trim()}, as the client's admin.`} onClose={onClose} onSubmit={onClose} submitLabel="Done">
        <InviteReady
          email={email.trim()}
          status={created.invite.email_status}
          expires={shortDate(created.invite.expires_at)}
          link={inviteLink(created.invite.token)}
          note="For security it's only shown now. Next, assign their trackers on the Trackers tab."
        />
      </Sheet>
    );
  }
  return (
    <Sheet
      open
      title="New client"
      sub="Creates the client's account and emails an invitation to their first user, who becomes their admin."
      onClose={onClose}
      onSubmit={() => create.mutate({ name: name.trim(), admin_email: email.trim(), admin_name: person.trim() || null })}
      submitLabel="Create client"
      busy={create.isPending}
      error={create.error?.message}
    >
      <TextField label="Company name" value={name} onChange={setName} required wide maxLength={160} />
      <TextField label="First user's email" type="email" value={email} onChange={setEmail} required wide />
      <TextField label="First user's name" value={person} onChange={setPerson} wide maxLength={160} hint="Optional. They can change it when they join." />
    </Sheet>
  );
}

export default function ClientsTab() {
  const clients = useQuery({ queryKey: ["platform", "clients"], queryFn: () => api<Client[]>("/platform/clients") });
  const [adding, setAdding] = useState(false);
  const [opening, setOpening] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const open = (id: string) => {
    setOpening(id);
    setError(null);
    viewAs(id).catch((e) => {
      setOpening(null);
      setError(e);
    });
  };
  const rows = clients.data ?? [];
  return (
    <>
      <PageHeader
        eyebrow="Admin"
        title="Clients"
        sub="Each client sees only their own vehicles and staff. Open a client to see the app exactly as they do."
        actions={<Button variant="primary" onClick={() => setAdding(true)}>New client</Button>}
      />
      <Panel eyebrow="Accounts" title={`${rows.length} ${rows.length === 1 ? "client" : "clients"}`} flush>
        <ErrorNote error={clients.error ?? error} />
        {clients.isLoading ? (
          <Empty>Loading clients…</Empty>
        ) : rows.length === 0 ? (
          <Empty>No clients yet.</Empty>
        ) : (
          <Table head={["Name", "Vehicles", "Users", "Created", ""]} minWidth={640}>
            {rows.map((c) => (
              <tr key={c.id}>
                <Td className="font-semibold text-ops-ink">
                  {c.name} {c.is_demo && <Pill tone="info">Demo</Pill>}
                </Td>
                <Td>{c.vehicles}</Td>
                <Td>{c.users}</Td>
                <Td>{shortDate(c.created_at)}</Td>
                <Td className="text-right">
                  <RowButton onClick={() => open(c.id)} disabled={opening !== null}>
                    {opening === c.id ? "Opening…" : "View as client"}
                  </RowButton>
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Panel>
      {adding && <NewClientSheet onClose={() => setAdding(false)} />}
    </>
  );
}
