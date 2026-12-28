"use client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { DeleteButton, ErrorNote, InviteReady, RowButton, Sheet, TextField, useArmed, type EmailStatus } from "@/components/records/form";
import { ResetPasswordSheet } from "@/components/ResetPasswordSheet";
import { Button, Empty, PageHeader, Panel, Pill, Table, Td } from "@/components/ops/ui";
import { api } from "@/lib/api";
import { shortDate } from "@/lib/records";
import { inviteLink, useAdminWrite } from "./shared";

type Admin = { user_id: string; email: string; full_name: string; is_you: boolean; two_step: boolean };
type Invite = { id: string; email: string; full_name: string | null; expires_at: string; expired: boolean };
type Created = { id: string; email: string; expires_at: string; token: string; email_status: EmailStatus };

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
        <InviteReady
          email={created.email}
          status={created.email_status}
          expires={shortDate(created.expires_at)}
          link={inviteLink(created.token)}
          note="For security it's only shown now. If it gets lost, invite them again."
        />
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
      submitLabel="Send invitation"
      busy={create.isPending}
      error={create.error?.message}
    >
      <TextField label="Email" type="email" value={email} onChange={setEmail} required wide />
      <TextField label="Name" value={name} onChange={setName} wide maxLength={160} hint="Optional." />
    </Sheet>
  );
}

/** For an admin who lost their phone. A second click confirms it, because it also signs them out. */
function ResetTwoStep({ name, busy, onConfirm }: { name: string; busy: boolean; onConfirm: () => void }) {
  const [armed, setArmed] = useArmed();
  return (
    <RowButton onClick={armed ? onConfirm : () => setArmed(true)} disabled={busy}>
      <span aria-label={`${armed ? "Confirm reset of" : "Reset"} two-step sign-in for ${name}`}>{armed ? "Confirm reset" : "Reset two-step"}</span>
    </RowButton>
  );
}

export default function AdminsTab() {
  const data = useQuery({
    queryKey: ["platform", "admins"],
    queryFn: () => api<{ admins: Admin[]; invitations: Invite[] }>("/platform/admins"),
  });
  const [inviting, setInviting] = useState(false);
  const [resetting, setResetting] = useState<Admin | null>(null);
  const remove = useAdminWrite((id: string) => api(`/platform/admins/${id}`, { method: "DELETE" }));
  const reset = useAdminWrite((id: string) => api(`/platform/admins/${id}/reset-two-step`, { method: "POST" }));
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
        <ErrorNote error={data.error ?? remove.error ?? reset.error} />
        {data.isLoading ? (
          <Empty>Loading admins…</Empty>
        ) : (
          <Table head={["Name", "Email", "Two-step sign-in", ""]} minWidth={760}>
            {admins.map((a) => (
              <tr key={a.user_id}>
                <Td className="font-semibold text-ops-ink">
                  {a.full_name} {a.is_you && <Pill tone="info">You</Pill>}
                </Td>
                <Td>{a.email}</Td>
                <Td>{a.two_step ? <Pill tone="good">On</Pill> : <Pill tone="watch">Not set up</Pill>}</Td>
                <Td className="whitespace-nowrap text-right">
                  {a.is_you && <Link href="/two-step" className="px-2 text-[12.5px] font-semibold text-ops-blue hover:underline">Manage two-step</Link>}
                  {!a.is_you && <RowButton onClick={() => setResetting(a)}>Reset password</RowButton>}
                  {!a.is_you && a.two_step && <ResetTwoStep name={a.full_name} busy={reset.isPending} onConfirm={() => reset.mutate(a.user_id)} />}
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
      {resetting && (
        <ResetPasswordSheet
          path={`/platform/admins/${resetting.user_id}/reset-password`}
          name={resetting.full_name}
          email={resetting.email}
          onClose={() => setResetting(null)}
        />
      )}
      {inviting && <InviteAdminSheet onClose={() => setInviting(false)} />}
    </>
  );
}
