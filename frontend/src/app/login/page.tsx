"use client";
import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { CodeField } from "@/components/CodeField";
import { Lockup } from "@/components/Logo";
import { PasswordField } from "@/components/PasswordField";
import { CODE_REQUIRED, emailCode, homePath, login, restoreSession } from "@/lib/api";

/** Where an Intrafleet admin's code comes from. */
type Way = "app" | "email" | "recovery";
const WAYS: Record<Way, { label: string; link: string }> = {
  app: { label: "Code from the app", link: "Use the app" },
  email: { label: "Code from the email", link: "Email me a code" },
  recovery: { label: "Recovery code", link: "Use a recovery code" },
};

export default function LoginPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Intrafleet admins: the password was right, now the code. Kept in memory only, until this page is left.
  const [waiting, setWaiting] = useState<{ email: string; password: string } | null>(null);
  const [code, setCode] = useState("");
  const [way, setWay] = useState<Way>("app");
  const [notice, setNotice] = useState<string | null>(null);

  // Already signed in on this browser? Go straight to the dashboard.
  useEffect(() => {
    restoreSession().then(async (ok) => {
      if (!ok) return;
      qc.clear(); // whoever was signed in on this tab before may have been someone else
      router.replace(await homePath().catch(() => "/dashboard"));
    });
  }, [router, qc]);

  function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (waiting) {
      if (!code.trim()) return setError("Enter the code.");
      return signIn(waiting.email, waiting.password, code);
    }
    const f = new FormData(e.currentTarget);
    const email = String(f.get("email") ?? "").trim();
    const password = String(f.get("password") ?? "");
    if (!email || !password) return setError("Enter your email and password.");
    signIn(email, password);
  }

  async function sendEmail() {
    if (!waiting || busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await emailCode(waiting.email, waiting.password);
      setNotice(way === "email" ? "We sent a new code. The one before no longer works." : null);
      setWay("email");
      setCode("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "The email couldn't be sent");
    } finally {
      setBusy(false);
    }
  }

  function choose(next: Way) {
    if (next === "email") return void sendEmail();
    setWay(next);
    setCode("");
    setError(null);
    setNotice(null);
  }

  async function signIn(email: string, password: string, typed?: string) {
    if (busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await login(email, password, typed);
      qc.clear(); // nothing loaded for the previous person or client carries over
      router.push(await homePath().catch(() => "/dashboard"));
    } catch (err) {
      if (err instanceof Error && err.message === CODE_REQUIRED) setWaiting({ email, password });
      else setError(err instanceof Error ? err.message : "Sign in failed");
      setCode("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="ops-root grid min-h-dvh font-ops lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-[#0b0f17] p-10 text-white lg:flex">
        <Link href="/" aria-label="Intrafleet Tech home">
          <Lockup size={72} />
        </Link>
        <div className="max-w-md">
          <p className="text-[26px] font-semibold leading-snug tracking-[-0.01em]">Every vehicle, driver and route on one control desk.</p>
          <p className="mt-3 text-[14px] leading-relaxed text-white/60">Live positions from your trackers, with availability, fuel, compliance and delivery readings against target.</p>
        </div>
        <p className="text-[12px] text-white/40">© {new Date().getFullYear()} Intrafleet Tech</p>
      </aside>
      <main className="flex flex-col items-center justify-center px-6 py-16">
        <Link href="/" aria-label="Intrafleet Tech home" className="mb-10 rounded-xl bg-[#0b0f17] px-5 py-4 lg:hidden">
          <Lockup size={52} />
        </Link>
        <form onSubmit={onSubmit} className="w-full max-w-sm" noValidate>
          <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ops-blue">Operations console</p>
          <h1 className="mt-1 text-[26px] font-semibold tracking-[-0.01em] text-ops-ink">{waiting ? "Enter your code" : "Sign in"}</h1>
          <p className="mt-1 text-[13.5px] text-ops-muted">
            {!waiting
              ? "Use the account your fleet administrator set up for you."
              : way === "recovery"
                ? "Enter one of the recovery codes you saved. It works once."
                : way === "email"
                  ? `We sent a code to ${waiting.email}. It works for 10 minutes. Check your spam folder too.`
                  : "Open the authenticator app on your phone and enter the code for Intrafleet."}
          </p>
          {waiting ? (
            <div className="mt-8">
              <CodeField
                key={way}
                label={WAYS[way].label}
                value={code}
                onChange={setCode}
                recovery={way === "recovery"}
                onComplete={(c) => signIn(waiting.email, waiting.password, c)}
              />
            </div>
          ) : (
            <div className="mt-8 space-y-4">
              <label className="block text-[13px] font-semibold text-ops-ink2">
                Email
                <input
                  name="email"
                  type="email"
                  required
                  autoComplete="username"
                  className="mt-1.5 h-11 w-full rounded-md border border-ops-line bg-ops-panel px-3 text-[15px] font-normal text-ops-ink focus:border-ops-blue"
                />
              </label>
              <PasswordField label="Password" name="password" required autoComplete="current-password" />
              <Link href="/forgot-password" className="inline-block text-[13px] font-semibold text-ops-blue hover:underline">
                Forgot password?
              </Link>
            </div>
          )}
          {notice && <p role="status" className="mt-4 text-[13px] text-ops-ink2">{notice}</p>}
          {error && (
            <p role="alert" className="mt-4 rounded-md border border-ops-coral/30 bg-ops-coralsoft px-3 py-2 text-[13px] text-ops-coral">
              {error}
            </p>
          )}
          <button
            disabled={busy}
            className="mt-6 h-11 w-full rounded-md bg-ops-blue text-[14px] font-semibold text-white hover:bg-ops-blue2 disabled:opacity-60"
          >
            {busy ? "Signing in…" : "Sign in"}
          </button>
          {waiting && (
            <div className="mt-5 text-[13px]">
              <p className="text-ops-muted">{way === "email" ? "No email, or another way in?" : "Can't get this code?"}</p>
              <div className="mt-1.5 flex flex-col items-start gap-2">
                {way === "email" && (
                  <button type="button" disabled={busy} onClick={sendEmail} className="font-semibold text-ops-blue hover:underline">Send a new code</button>
                )}
                {(Object.keys(WAYS) as Way[]).filter((w) => w !== way).map((w) => (
                  <button key={w} type="button" disabled={busy} onClick={() => choose(w)} className="font-semibold text-ops-blue hover:underline">{WAYS[w].link}</button>
                ))}
              </div>
              <button
                type="button"
                onClick={() => {
                  setWaiting(null);
                  setWay("app");
                  setCode("");
                  setError(null);
                  setNotice(null);
                }}
                className="mt-4 text-ops-muted hover:text-ops-ink"
              >
                Back
              </button>
            </div>
          )}
        </form>
      </main>
    </div>
  );
}
