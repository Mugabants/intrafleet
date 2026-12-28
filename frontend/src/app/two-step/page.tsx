"use client";
import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { QRCodeSVG } from "qrcode.react";
import { FormEvent, useEffect, useState } from "react";
import { CodeField } from "@/components/CodeField";
import { Lockup } from "@/components/Logo";
import { api, hasToken, homePath, logout, restoreSession, type Me } from "@/lib/api";

type Setup = { secret: string; uri: string };
const button = "mt-6 h-11 w-full rounded-md bg-ops-blue text-[14px] font-semibold text-white hover:bg-ops-blue2 disabled:opacity-60";

/** Intrafleet admins connect an authenticator app here: before they can use the app, and again for a new phone. */
export default function TwoStepPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const [replacing, setReplacing] = useState<boolean | null>(null); // null until we know who is signed in
  const [setup, setSetup] = useState<Setup | null>(null);
  const [recovery, setRecovery] = useState<string[] | null>(null);
  const [code, setCode] = useState("");
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      if (!hasToken() && !(await restoreSession())) return router.replace("/login");
      const me = await api<Me>("/auth/me");
      if (me.must_change_password || me.two_step === "off") return router.replace(await homePath());
      setReplacing(me.two_step === "on");
    })().catch((e: Error) => setError(e.message));
  }, [router]);

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await work();
      setCode("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  function start(e: FormEvent) {
    e.preventDefault();
    if (replacing && !code.trim()) return setError("Enter a code first.");
    run(async () => setSetup(await api<Setup>("/auth/two-step/setup", { method: "POST", body: JSON.stringify(replacing ? { code } : {}) })));
  }

  function confirm(typed: string) {
    if (busy) return;
    if (!typed.trim()) return setError("Enter the code your app shows.");
    run(async () => {
      const r = await api<{ recovery_codes: string[] }>("/auth/two-step/confirm", { method: "POST", body: JSON.stringify({ code: typed }) });
      qc.clear(); // pages that were refused a moment ago load again
      setRecovery(r.recovery_codes);
    });
  }

  const alert = error && (
    <p role="alert" className="mt-4 rounded-md border border-ops-coral/30 bg-ops-coralsoft px-3 py-2 text-[13px] text-ops-coral">
      {error}
    </p>
  );

  let step;
  if (replacing === null) {
    step = alert || <p className="text-center text-[14px] text-ops-muted" aria-busy="true">Loading…</p>;
  } else if (recovery) {
    step = (
      <div>
        <Heading title="Save your recovery codes" sub="If you lose your phone, one of these signs you in instead. Each works once. This is the only time they're shown, so keep them somewhere safe that isn't your phone." />
        <ul aria-label="Recovery codes" className="mt-6 grid gap-x-6 gap-y-1.5 rounded-md border border-ops-line bg-ops-panel p-4 font-mono text-[13px] text-ops-ink sm:grid-cols-2">
          {recovery.map((c) => <li key={c}>{c}</li>)}
        </ul>
        <button
          type="button"
          onClick={() => navigator.clipboard.writeText(recovery.join("\n")).then(() => setCopied(true), () => setError("Copying is blocked in this browser. Select the codes and copy them, or write them down."))}
          className="mt-3 text-[13px] font-semibold text-ops-blue hover:underline"
        >
          {copied ? "Copied" : "Copy all"}
        </button>
        {alert}
        <label className="mt-5 flex items-center gap-2.5 text-[13.5px] text-ops-ink2">
          <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} className="h-4 w-4" />
          I've saved these codes
        </label>
        <button type="button" disabled={!saved} onClick={async () => router.replace(await homePath().catch(() => "/admin"))} className={button}>
          Continue
        </button>
      </div>
    );
  } else if (setup) {
    step = (
      <form onSubmit={(e) => { e.preventDefault(); confirm(code); }} noValidate>
        <Heading title="Scan this with your app" sub="In your authenticator app, choose to add an account and point the camera at this square." />
        <div className="mt-6 grid place-items-center rounded-md border border-ops-line bg-white p-4">
          <QRCodeSVG value={setup.uri} size={196} marginSize={2} title="QR code for your authenticator app" />
        </div>
        <p className="mt-3 text-[12.5px] text-ops-muted">
          Can't scan? Type this key into the app: <span className="break-words font-mono text-ops-ink2">{setup.secret.match(/.{4}/g)?.join(" ")}</span>
        </p>
        <p className="mt-1.5 text-[12.5px] text-ops-muted">
          On your phone now? <a href={setup.uri} className="font-semibold text-ops-blue hover:underline">Open your authenticator app</a>
        </p>
        <div className="mt-5">
          <CodeField label="Code from the app" value={code} onChange={setCode} onComplete={confirm} />
        </div>
        {alert}
        <button disabled={busy} className={button}>{busy ? "Checking…" : "Turn on"}</button>
      </form>
    );
  } else {
    step = (
      <form onSubmit={start} noValidate>
        {replacing ? (
          <>
            <Heading title="Move to a new phone" sub="First enter a code from the app you use now, or one of your recovery codes. Your current app keeps working until the new one is set up." />
            <div className="mt-6">
              <CodeField label="Current code or recovery code" value={code} onChange={setCode} recovery />
            </div>
          </>
        ) : (
          <Heading
            title="Set up two-step sign-in"
            sub="Intrafleet admins can see every client, so a password alone isn't enough. You'll also need a code from an app on your phone. Install Google Authenticator, Microsoft Authenticator or a similar app first."
          />
        )}
        {!alert && (
          <p className="mt-3 text-[13px] text-ops-muted">
            Want your phone to fill in the code for you? Use the app that saves your passwords, such as Apple&apos;s Passwords app on an iPhone. Google Authenticator only lets you copy it.
          </p>
        )}
        {alert}
        <button disabled={busy} className={button}>{busy ? "One moment…" : "Continue"}</button>
        {replacing ? (
          <button type="button" onClick={() => router.back()} className="mt-3 w-full text-[13px] text-ops-muted hover:text-ops-ink">Cancel</button>
        ) : (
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
        )}
      </form>
    );
  }

  return (
    <div className="ops-root flex min-h-dvh flex-col items-center justify-center px-6 py-12 font-ops">
      <span className="mb-8 rounded-xl bg-[#0b0f17] px-5 py-4">
        <Lockup size={52} />
      </span>
      <div className="w-full max-w-sm">{step}</div>
    </div>
  );
}

function Heading({ title, sub }: { title: string; sub: string }) {
  return (
    <>
      <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ops-blue">Two-step sign-in</p>
      <h1 className="mt-1 text-[24px] font-semibold tracking-[-0.01em] text-ops-ink">{title}</h1>
      <p className="mt-1.5 text-[13.5px] text-ops-muted">{sub}</p>
    </>
  );
}
