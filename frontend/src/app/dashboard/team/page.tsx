"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { DeleteButton, ErrorNote, InviteReady, RowButton, SelectField, Sheet, TextField, type EmailStatus } from "@/components/records/form";
import { Button, Empty, PageHeader, Panel, Pill, Table, Td } from "@/components/ops/ui";
import { ResetPasswordSheet } from "@/components/ResetPasswordSheet";
import { api } from "@/lib/api";
import { shortDate, useIsAdmin, useMe } from "@/lib/records";

type Role = "company_admin" | "fleet_manager" | "viewer";
type Member = { user_id: string; email: string; full_name: string; role: Role; is_you: boolean; active: boolean; joined_at: string };
type Invite = { id: string; email: string; full_name: string | null; role: Role; expires_at: string; expired: boolean; has_account: boolean };
type Team = { members: Member[]; invitations: Invite[] };
type Created = { id: string; email: string; role: Role; expires_at: string; token: string; email_status: EmailStatus };

const ROLES: { value: Role; label: string; can: string }[] = [
  { value: "company_admin", label: "Admin", can: "Everything, including vehicles, trackers and the team" },
  { value: "fleet_manager", label: "Fleet manager", can: "Enters drivers, assignments, refuels, maintenance and expenses" },
  { value: "viewer", label: "Viewer", can: "Sees everything, changes nothing" },
];
const roleLabel = (r: string) => ROLES.find((x) => x.value === r)?.label ?? r;
const inviteLink = (token: string) => `${window.location.origin}/invite/${token}`;

function useTeamWrite<T>(fn: (body: T) => Promise<unknown>) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: fn, onSuccess: () => qc.invalidateQueries({ queryKey: ["team"] }) });
}

function InviteSheet({ onClose, preset }: { onClose: () => void; preset?: Invite }) {
  const [email, setEmail] = useState(preset?.email ?? "");
  const [name, setName] = useState(preset?.full_name ?? "");
  const [role, setRole] = useState<Role>(preset?.role ?? "fleet_manager");
  const [created, setCreated] = useState<Created | null>(null);
  const create = useTeamWrite((body: { email: string; full_name: string | null; role: Role }) =>
    api<Created>("/team/invitations", { method: "POST", body: JSON.stringify(body) }).then((r) => {
      setCreated(r);
      return r;
    }),
  );
  if (created) {
    return (
      <Sheet open title="Invitation ready" sub={`For ${created.email} as ${roleLabel(created.role)}.`} onClose={onClose} onSubmit={onClose} submitLabel="Done">
        <InviteReady
          email={created.email}
          status={created.email_status}
          expires={shortDate(created.expires_at)}
          link={inviteLink(created.token)}
          note="For security it's only shown now. If it gets lost, use “New link” on the pending invitation."
        />
      </Sheet>
    );
  }
  return (
    <Sheet
      open
      title={preset ? "New invitation link" : "Invite someone"}
      sub={preset ? "The old link stops working." : "They choose their own password when they open the link."}
      onClose={onClose}
      onSubmit={() => create.mutate({ email: email.trim(), full_name: name.trim() || null, role })}
      submitLabel="Send invitation"
      busy={create.isPending}
      error={create.error?.message}
    >
      <TextField label="Email" type="email" value={email} onChange={setEmail} required wide disabled={!!preset} />
      <TextField label="Name" value={name} onChange={setName} wide maxLength={160} hint="Optional. They can change it when they join." />
      <SelectField
        label="Role"
        required
        wide
        value={role}
        onChange={(v) => setRole(v as Role)}
        options={ROLES.map((r) => ({ value: r.value, label: r.label }))}
        hint={ROLES.find((r) => r.value === role)?.can}
      />
    </Sheet>
  );
}

function RoleSelect({ m }: { m: Member }) {
  const change = useTeamWrite((role: Role) => api(`/team/members/${m.user_id}`, { method: "PATCH", body: JSON.stringify({ role }) }));
  if (m.is_you) return <Pill tone="info">{roleLabel(m.role)} (you)</Pill>;
  return (
    <span className="inline-flex flex-col">
      <select
        aria-label={`Role for ${m.full_name}`}
        className="h-8 rounded-md border border-ops-line bg-ops-panel px-2 text-[13px] text-ops-ink focus:border-ops-blue"
        value={m.role}
        disabled={change.isPending}
        onChange={(e) => change.mutate(e.target.value as Role)}
      >
        {ROLES.map((r) => (
          <option key={r.value} value={r.value}>
            {r.label}
          </option>
        ))}
      </select>
      {change.error && <span className="mt-0.5 text-[11.5px] text-ops-coral">{change.error.message}</span>}
    </span>
  );
}

export default function TeamPage() {
  const me = useMe();
  const isAdmin = useIsAdmin();
  const team = useQuery({ queryKey: ["team"], queryFn: () => api<Team>("/team"), enabled: isAdmin });
  const [inviting, setInviting] = useState<Invite | "new" | null>(null);
  const [resetting, setResetting] = useState<Member | null>(null);
  const remove = useTeamWrite((id: string) => api(`/team/members/${id}`, { method: "DELETE" }));
  const revoke = useTeamWrite((id: string) => api(`/team/invitations/${id}`, { method: "DELETE" }));

  if (me.data && !isAdmin) {
    return (
      <div className="p-4 sm:p-6">
        <PageHeader eyebrow="Team" title="Team" />
        <Panel className="mt-5">
          <Empty>Only company admins can manage the team. Ask your admin to invite someone.</Empty>
        </Panel>
      </div>
    );
  }
  const members = team.data?.members ?? [];
  const invites = team.data?.invitations ?? [];

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Team"
        title="People and access"
        sub="Invite staff by email or with a one-time link, and choose what they can do. Removing someone ends their access straight away."
        actions={<Button variant="primary" onClick={() => setInviting("new")}>Invite someone</Button>}
      />
      <div className="grid gap-3 sm:grid-cols-3">
        {ROLES.map((r) => (
          <div key={r.value} className="rounded-lg border border-ops-line bg-ops-panel px-4 py-3">
            <p className="text-[13px] font-semibold text-ops-ink">{r.label}</p>
            <p className="mt-0.5 text-[12px] text-ops-muted">{r.can}</p>
          </div>
        ))}
      </div>

      <Panel eyebrow="Members" title={`${members.length} ${members.length === 1 ? "person" : "people"}`} flush>
        <ErrorNote error={team.error ?? remove.error} />
        {team.isLoading ? (
          <Empty>Loading team…</Empty>
        ) : (
          <Table head={["Name", "Email", "Role", "Joined", ""]} minWidth={680}>
            {members.map((m) => (
              <tr key={m.user_id}>
                <Td className="font-semibold text-ops-ink">{m.full_name}</Td>
                <Td>{m.email}</Td>
                <Td><RoleSelect m={m} /></Td>
                <Td>{shortDate(m.joined_at)}</Td>
                <Td className="whitespace-nowrap text-right">
                  {!m.is_you && m.active && <RowButton onClick={() => setResetting(m)}>Reset password</RowButton>}
                  {!m.is_you && <DeleteButton what={m.full_name} busy={remove.isPending} onConfirm={() => remove.mutate(m.user_id)} />}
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
          <Table head={["Email", "Name", "Role", "Expires", ""]} minWidth={680}>
            {invites.map((i) => (
              <tr key={i.id}>
                <Td className="font-semibold text-ops-ink">
                  {i.email}
                  {i.has_account && (
                    <span className="block text-[12px] font-normal text-ops-muted">Already has an account — joins when they open the link and sign in</span>
                  )}
                </Td>
                <Td>{i.full_name ?? "—"}</Td>
                <Td>{roleLabel(i.role)}</Td>
                <Td>{i.expired ? <Pill tone="bad">Expired</Pill> : shortDate(i.expires_at)}</Td>
                <Td className="text-right">
                  <RowButton onClick={() => setInviting(i)}>New link</RowButton>
                  <DeleteButton what={`invitation for ${i.email}`} busy={revoke.isPending} onConfirm={() => revoke.mutate(i.id)} />
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Panel>

      {resetting && (
        <ResetPasswordSheet
          path={`/team/members/${resetting.user_id}/reset-password`}
          name={resetting.full_name}
          email={resetting.email}
          onClose={() => setResetting(null)}
        />
      )}
      {inviting && <InviteSheet key={inviting === "new" ? "new" : inviting.id} preset={inviting === "new" ? undefined : inviting} onClose={() => setInviting(null)} />}
    </div>
  );
}
