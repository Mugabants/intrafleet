"use client";
import Link from "next/link";
import { FormEvent, useState } from "react";
import { AuthCard, AuthError, authButton, authLink } from "@/components/AuthCard";
import { api } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!email.trim()) return setError("Enter your email.");
    setBusy(true);
    setError(null);
    try {
      await api("/auth/forgot-password", { method: "POST", body: JSON.stringify({ email: email.trim() }) });
      setSentTo(email.trim());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send the link");
    } finally {
      setBusy(false);
    }
  }

  if (sentTo) {
    return (
      <AuthCard
        title="Check your email"
        sub={<>If <span className="font-semibold text-ops-ink2">{sentTo}</span> has an account, a link to choose a new password is on its way. It works once, for one hour.</>}
      >
        <p className="mt-3 text-[13.5px] text-ops-muted">Nothing after a few minutes? Check your spam folder, or ask your company&apos;s admin to send you a link.</p>
        <Link href="/login" className={authLink}>Back to sign in</Link>
      </AuthCard>
    );
  }
  return (
    <AuthCard title="Forgot your password?" sub="Enter the email you sign in with. We'll send you a link to choose a new password.">
      <form onSubmit={onSubmit} noValidate className="mt-8">
        <label className="block text-[13px] font-semibold text-ops-ink2">
          Email
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            autoFocus
            autoComplete="email"
            className="mt-1.5 h-11 w-full rounded-md border border-ops-line bg-ops-panel px-3 text-[15px] font-normal text-ops-ink focus:border-ops-blue"
          />
        </label>
        <AuthError>{error}</AuthError>
        <button disabled={busy} className={authButton}>{busy ? "Sending…" : "Send link"}</button>
        <Link href="/login" className={authLink}>Back to sign in</Link>
      </form>
    </AuthCard>
  );
}
