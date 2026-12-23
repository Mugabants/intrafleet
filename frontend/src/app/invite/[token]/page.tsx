"use client";
import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { Lockup } from "@/components/Logo";
import { api, homePath, setToken } from "@/lib/api";

type InviteInfo = { organization: string | null; email: string; full_name: string | null; role: string; account_exists: boolean };
const ROLE: Record<string, string> = { company_admin: "an admin", fleet_manager: "a fleet manager", viewer: "a viewer" };
const MIN = 10;

const input = "mt-1.5 h-11 w-full rounded-md border border-ops-line bg-ops-panel px-3 text-[15px] font-normal text-ops-ink focus:border-ops-blue";

export default function InvitePage() {
  const { token } = useParams<{ token: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const [info, setInfo] = useState<InviteInfo | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<InviteInfo>(`/invitations/${encodeURIComponent(token)}`)
      .then((i) => {
        setInfo(i);
        setName(i.full_name ?? "");
      })
      .catch((e: Error) => setLoadError(e.message));
  }, [token]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!info) return;
    if (!info.account_exists) {
      if (!name.trim()) return setError("Enter your name.");
      if (pw.length < MIN) return setError(`Choose a password of at least ${MIN} characters.`);
      if (pw !== pw2) return setError("The two passwords don't match.");
    } else if (!pw) {
      return setError("Enter your password.");
    }
    setBusy(true);
    setError(null);
    try {
      const r = await api<{ access_token: string }>(`/invitations/${encodeURIComponent(token)}/accept`, {
        method: "POST",
        body: JSON.stringify({ password: pw, full_name: info.account_exists ? null : name.trim() }),
      });
      setToken(r.access_token);
      qc.clear(); // someone else may have been signed in on this tab
      router.replace(await homePath().catch(() => "/dashboard")); // admins have their own home
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not accept the invitation");
      setBusy(false);
    }
  }

  return (
    <div className="ops-root flex min-h-dvh flex-col items-center justify-center px-6 py-16 font-ops">
      <Link href="/" aria-label="Intrafleet Tech home" className="mb-10 rounded-xl bg-[#0b0f17] px-5 py-4">
        <Lockup size={52} />
      </Link>
      <div className="w-full max-w-sm">
        {loadError ? (
          <div role="alert">
            <h1 className="text-[22px] font-semibold text-ops-ink">Invitation not available</h1>
            <p className="mt-2 text-[14px] text-ops-muted">{loadError}</p>
            <Link href="/login" className="mt-6 inline-block text-[14px] font-semibold text-ops-blue hover:underline">
              Go to sign in
            </Link>
          </div>
        ) : !info ? (
          <p className="text-center text-[14px] text-ops-muted" aria-busy="true">
            Checking your invitation…
          </p>
        ) : (
          <form onSubmit={onSubmit} noValidate>
            <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ops-blue">You're invited</p>
            <h1 className="mt-1 text-[24px] font-semibold tracking-[-0.01em] text-ops-ink">Join {info.organization ?? "your team"}</h1>
            <p className="mt-1 text-[13.5px] text-ops-muted">
              You'll join as {ROLE[info.role] ?? info.role}, signed in as <span className="font-semibold text-ops-ink2">{info.email}</span>.
            </p>
            <div className="mt-8 space-y-4">
              {info.account_exists ? (
                <>
                  <p className="rounded-md bg-ops-bluesoft px-3 py-2 text-[13px] text-ops-ink2">
                    You already have an Intrafleet account. Enter its password to join.
                  </p>
                  <label className="block text-[13px] font-semibold text-ops-ink2">
                    Password
                    <input type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} className={input} />
                  </label>
                </>
              ) : (
                <>
                  <label className="block text-[13px] font-semibold text-ops-ink2">
                    Your name
                    <input autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} maxLength={160} className={input} />
                  </label>
                  <label className="block text-[13px] font-semibold text-ops-ink2">
                    Choose a password
                    <input type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} className={input} />
                    <span className="mt-1 block text-[12px] font-normal text-ops-muted">At least {MIN} characters.</span>
                  </label>
                  <label className="block text-[13px] font-semibold text-ops-ink2">
                    Repeat password
                    <input type="password" autoComplete="new-password" value={pw2} onChange={(e) => setPw2(e.target.value)} className={input} />
                  </label>
                </>
              )}
            </div>
            {error && (
              <p role="alert" className="mt-4 rounded-md border border-ops-coral/30 bg-ops-coralsoft px-3 py-2 text-[13px] text-ops-coral">
                {error}
              </p>
            )}
            <button disabled={busy} className="mt-6 h-11 w-full rounded-md bg-ops-blue text-[14px] font-semibold text-white hover:bg-ops-blue2 disabled:opacity-60">
              {busy ? "Joining…" : "Join and sign in"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
