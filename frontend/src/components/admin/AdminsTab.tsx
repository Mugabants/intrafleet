"use client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { CopyLink, DeleteButton, ErrorNote, Sheet, TextField } from "@/components/records/form";
import { Button, Empty, PageHeader, Panel, Pill, Table, Td } from "@/components/ops/ui";
import { api } from "@/lib/api";
import { shortDate } from "@/lib/records";
import { inviteLink, useAdminWrite } from "./shared";

type Admin = { user_id: string; email: string; full_name: string; is_you: boolean };
type Invite = { id: string; email: string; full_name: string | null; expires_at: string; expired: boolean };
type Created = { id: string; email: string; expires_at: string; token: string };

function InviteAdminSheet({ onClose }: { onClose: () => void }) {
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [created, setCreated] = useState<Created | null>(null);
  const create = useAdminWrite(
    (body: { email: string; full_name: string | null }) =>
      api<Created>("/platform/admins/invitations", { method: "POST", body: JSON.stringify(body) }),
    setCreated,
  );
  if (created) {
    return (
      <Sheet open title="Invitation ready" sub={`For ${created.email} as an Intrafleet admin.`} onClose={onClose} onSubmit={onClose} submitLabel="Done">
        <div className="space-y-3 sm:col-span-2">
          <p className="text-[13px] text-ops-ink2">Send this link to them. It works once and expires on {shortDate(created.expires_at)}.</p>
          <CopyLink link={inviteLink(created.token)} />
          <p className="text-[12px] text-ops-muted">For security the link is only shown now. If it gets lost, invite them again.</p>
        </div>
      </Sheet>
    );
  }
  return (
    <Sheet
      open
      title="Invite an Intrafleet admin"
      sub="Admins can create clients, assign trackers and see every client's fleet. Use a work email that isn't on a client account."
      onClose={onClose}
      onSubmit={() => create.mutate({ email: email.trim(), full_name: name.trim() || null })}
      submitLabel="Create invitation link"
      busy={create.isPending}
      error={create.error?.message}
    >
      <TextField label="Email" type="email" value={email} onChange={setEmail} required wide />
      <TextField label="Name" value={name} onChange={setName} wide maxLength={160} hint="Optional." />
    </Sheet>
  );
}

export default function AdminsTab() {
  const data = useQuery({
    queryKey: ["platform", "admins"],
    queryFn: () => api<{ admins: Admin[]; invitations: Invite[] }>("/platform/admins"),
  });
  const [inviting, setInviting] = useState(false);
  const remove = useAdminWrite((id: string) => api(`/platform/admins/${id}`, { method: "DELETE" }));
  const revoke = useAdminWrite((id: string) => api(`/platform/admins/invitations/${id}`, { method: "DELETE" }));
  const admins = data.data?.admins ?? [];
  const invites = data.data?.invitations ?? [];
  return (
    <>
      <PageHeader
        eyebrow="Admin"
        title="Intrafleet admins"
        sub="Your team members who manage clients and trackers. Removing someone ends their admin access straight away."
        actions={<Button variant="primary" onClick={() => setInviting(true)}>Invite admin</Button>}
      />
      <Panel eyebrow="Team" title={`${admins.length} ${admins.length === 1 ? "admin" : "admins"}`} flush>
        <ErrorNote error={data.error ?? remove.error} />
        {data.isLoading ? (
          <Empty>Loading admins…</Empty>
        ) : (
          <Table head={["Name", "Email", ""]} minWidth={520}>
            {admins.map((a) => (
              <tr key={a.user_id}>
                <Td className="font-semibold text-ops-ink">
                  {a.full_name} {a.is_you && <Pill tone="info">You</Pill>}
                </Td>
                <Td>{a.email}</Td>
                <Td className="text-right">
                  {!a.is_you && <DeleteButton what={`${a.full_name} as an admin`} busy={remove.isPending} onConfirm={() => remove.mutate(a.user_id)} />}
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Panel>
      <Panel eyebrow="Pending invitations" title={invites.length ? `${invites.length} waiting` : "None waiting"} flush>
        <ErrorNote error={revoke.error} />
        {invites.length === 0 ? (
          <Empty>No open invitations.</Empty>
        ) : (
          <Table head={["Email", "Name", "Expires", ""]} minWidth={520}>
            {invites.map((i) => (
              <tr key={i.id}>
                <Td className="font-semibold text-ops-ink">{i.email}</Td>
                <Td>{i.full_name ?? "—"}</Td>
                <Td>{i.expired ? <Pill tone="bad">Expired</Pill> : shortDate(i.expires_at)}</Td>
                <Td className="text-right">
                  <DeleteButton what={`invitation for ${i.email}`} busy={revoke.isPending} onConfirm={() => revoke.mutate(i.id)} />
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Panel>
      {inviting && <InviteAdminSheet onClose={() => setInviting(false)} />}
    </>
  );
}
