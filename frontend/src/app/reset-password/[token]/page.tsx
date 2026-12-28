"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { AuthCard, AuthError, authButton, authLink } from "@/components/AuthCard";
import { PasswordField } from "@/components/PasswordField";
import { api, ApiError } from "@/lib/api";

const MIN = 10;

export default function ResetPasswordPage() {
  const { token } = useParams<{ token: string }>();
  const [email, setEmail] = useState<string | null>(null);
  const [gone, setGone] = useState<string | null>(null);
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<{ email: string }>(`/auth/reset-password/${encodeURIComponent(token)}`)
      .then((r) => setEmail(r.email))
      .catch((e: Error) => setGone(e.message));
  }, [token]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (pw.length < MIN) return setError(`Choose a password of at least ${MIN} characters.`);
    if (pw !== pw2) return setError("The two passwords don't match.");
    setBusy(true);
    setError(null);
    try {
      await api("/auth/reset-password", { method: "POST", body: JSON.stringify({ token, new_password: pw }) });
      setDone(true);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) setGone(err.message);
      else setError(err instanceof Error ? err.message : "Could not change the password");
      setBusy(false);
    }
  }

  if (done) {
    return (
      <AuthCard title="Password changed" sub="Sign in with your new password. Every other browser that was signed in to your account has been signed out.">
        <Link href="/login" className={authButton}>Go to sign in</Link>
      </AuthCard>
    );
  }
  if (gone) {
    return (
      <AuthCard title="Link not available" sub={gone}>
        <Link href="/forgot-password" className={authButton}>Get a new link</Link>
        <Link href="/login" className={authLink}>Back to sign in</Link>
      </AuthCard>
    );
  }
  if (!email) {
    return <div className="ops-root grid min-h-dvh place-items-center font-ops text-sm text-ops-muted" aria-busy="true">Checking your link…</div>;
  }
  return (
    <AuthCard title="Choose a new password" sub={<>For <span className="font-semibold text-ops-ink2">{email}</span>.</>}>
      <form onSubmit={onSubmit} noValidate className="mt-8 space-y-4">
        {/* so password managers save the new password for the right account */}
        <input type="email" value={email} readOnly autoComplete="username" hidden />
        <PasswordField label="New password" note={`At least ${MIN} characters.`} autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} />
        <PasswordField label="Repeat new password" autoComplete="new-password" value={pw2} onChange={(e) => setPw2(e.target.value)} />
        <AuthError>{error}</AuthError>
        <button disabled={busy} className={authButton}>{busy ? "Saving…" : "Save new password"}</button>
      </form>
    </AuthCard>
  );
}
