"use client";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { Lockup } from "@/components/Logo";
import { ApiError, changePassword, hasToken, homePath, logout, restoreSession } from "@/lib/api";

const field =
  "mt-1.5 h-11 w-full rounded-md border border-ops-line bg-ops-panel px-3 text-[15px] font-normal text-ops-ink focus:border-ops-blue";

/** Accounts given a temporary password land here after signing in, and can't use the app until they're done. */
export default function ChangePasswordPage() {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (hasToken()) setReady(true);
    else restoreSession().then((ok) => (ok ? setReady(true) : router.replace("/login")));
  }, [router]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const current = String(f.get("current") ?? "");
    const next = String(f.get("next") ?? "");
    const repeat = String(f.get("repeat") ?? "");
    if (!current || !next) return setError("Fill in all three fields.");
    if (next.length < 10) return setError("Your new password needs at least 10 characters.");
    if (next !== repeat) return setError("The two new passwords don't match.");
    if (next === current) return setError("Choose a password different from the temporary one.");
    setBusy(true);
    setError(null);
    try {
      await changePassword(current, next);
      router.replace(await homePath().catch(() => "/dashboard"));
    } catch (err) {
      setError(err instanceof ApiError || err instanceof Error ? err.message : "Could not change the password");
      setBusy(false);
    }
  }

  if (!ready) {
    return <div className="ops-root grid min-h-dvh place-items-center font-ops text-sm text-ops-muted" aria-busy="true">Loading…</div>;
  }

  return (
    <div className="ops-root flex min-h-dvh flex-col items-center justify-center px-6 py-16 font-ops">
      <span className="mb-10 rounded-xl bg-[#0b0f17] px-5 py-4">
        <Lockup size={52} />
      </span>
      <form onSubmit={onSubmit} className="w-full max-w-sm" noValidate>
        <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ops-blue">One more step</p>
        <h1 className="mt-1 text-[26px] font-semibold tracking-[-0.01em] text-ops-ink">Choose your password</h1>
        <p className="mt-1 text-[13.5px] text-ops-muted">
          You signed in with a temporary password. Choose your own to continue; the temporary one stops working.
        </p>
        <div className="mt-8 space-y-4">
          <label className="block text-[13px] font-semibold text-ops-ink2">
            Temporary password
            <input name="current" type="password" required autoComplete="current-password" className={field} />
          </label>
          <label className="block text-[13px] font-semibold text-ops-ink2">
            New password <span className="font-normal text-ops-faint">(at least 10 characters)</span>
            <input name="next" type="password" required minLength={10} autoComplete="new-password" className={field} />
          </label>
          <label className="block text-[13px] font-semibold text-ops-ink2">
            Repeat new password
            <input name="repeat" type="password" required autoComplete="new-password" className={field} />
          </label>
        </div>
        {error && (
          <p role="alert" className="mt-4 rounded-md border border-ops-coral/30 bg-ops-coralsoft px-3 py-2 text-[13px] text-ops-coral">
            {error}
          </p>
        )}
        <button
          disabled={busy}
          className="mt-6 h-11 w-full rounded-md bg-ops-blue text-[14px] font-semibold text-white hover:bg-ops-blue2 disabled:opacity-60"
        >
          {busy ? "Saving…" : "Save and continue"}
        </button>
        <button
          type="button"
          onClick={async () => {
            await logout();
            router.replace("/login");
          }}
          className="mt-3 w-full text-[13px] text-ops-muted hover:text-ops-ink"
        >
          Sign out
        </button>
      </form>
    </div>
  );
}
