"use client";
import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { QRCodeSVG } from "qrcode.react";
import { FormEvent, useCallback, useEffect, useState, type ReactNode } from "react";
import { CodeField } from "@/components/CodeField";
import { Lockup } from "@/components/Logo";
import { PasswordField } from "@/components/PasswordField";
import { api, hasToken, homePath, logout, restoreSession, type Me } from "@/lib/api";

type Setup = { secret: string; uri: string };
type Codes = { recovery_codes: string[] };
type Task = "phone" | "codes";
const button = "mt-6 h-11 w-full rounded-md bg-ops-blue text-[14px] font-semibold text-white hover:bg-ops-blue2 disabled:opacity-60";
const quiet = "mt-3 w-full text-[13px] text-ops-muted hover:text-ops-ink";
const link = "font-semibold text-ops-blue hover:underline";
const post = <T,>(path: string, body: object) => api<T>(`/auth/two-step${path}`, { method: "POST", body: JSON.stringify(body) });

/** Intrafleet admins connect an authenticator app here before they can use the app. Later they come back to connect
 *  another phone or get new recovery codes. */
export default function TwoStepPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const [on, setOn] = useState<boolean | null>(null); // null until we know who is signed in
  const [left, setLeft] = useState<number | null>(null); // recovery codes not used yet
  const [task, setTask] = useState<Task | null>(null);
  const [setup, setSetup] = useState<Setup | null>(null);
  const [recovery, setRecovery] = useState<string[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      if (!hasToken() && !(await restoreSession())) return router.replace("/login");
      const me = await api<Me>("/auth/me");
      if (me.must_change_password || me.two_step === "off") return router.replace(await homePath());
      if (me.two_step === "on") setLeft((await api<{ recovery_codes_left: number }>("/auth/two-step")).recovery_codes_left);
      setOn(me.two_step === "on");
    })().catch((e: Error) => setError(e.message));
  }, [router]);

  const run = useCallback(async (work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }, []);

  const leave = async () => router.replace(await homePath().catch(() => "/admin"));
  const choose = (t: Task | null) => {
    setTask(t);
    setError(null);
  };
  const prove = (code: string) =>
    run(async () => {
      if (task === "phone") setSetup(await post<Setup>("/setup", { code }));
      else setRecovery((await post<Codes>("/recovery-codes", { code })).recovery_codes);
    });
  const confirm = (code: string) =>
    run(async () => {
      const r = await post<Codes>("/confirm", { code });
      qc.clear(); // pages that were refused a moment ago load again
      setRecovery(r.recovery_codes);
    });

  const alert = error && (
    <p role="alert" className="mt-4 rounded-md border border-ops-coral/30 bg-ops-coralsoft px-3 py-2 text-[13px] text-ops-coral">
      {error}
    </p>
  );
  const shared = { busy, alert, setError };

  let step;
  if (on === null) step = alert || <p className="text-center text-[14px] text-ops-muted" aria-busy="true">Loading…</p>;
  else if (recovery) step = <RecoveryCodes codes={recovery} onDone={leave} />;
  else if (setup) step = <Scan setup={setup} onCode={confirm} {...shared} />;
  else if (!on) {
    step = (
      <div>
        <Heading
          title="Set up two-step sign-in"
          sub="Intrafleet admins can see every client, so a password alone isn't enough. You'll also need a code from an app on your phone. Install Google Authenticator, Microsoft Authenticator or a similar app first."
        />
        <AutofillTip />
        {alert}
        <button type="button" disabled={busy} onClick={() => run(async () => setSetup(await post<Setup>("/setup", {})))} className={button}>
          {busy ? "One moment…" : "Continue"}
        </button>
        <button
          type="button"
          onClick={async () => {
            await logout();
            router.replace("/login");
          }}
          className={quiet}
        >
          Sign out
        </button>
      </div>
    );
  } else if (task) step = <Prove task={task} onCode={prove} run={run} onCancel={() => choose(null)} {...shared} />;
  else {
    step = (
      <div>
        <Heading title="Your two-step sign-in" sub="It's on. Signing in takes your password and a code." />
        <div className="mt-6 divide-y divide-ops-line rounded-lg border border-ops-line bg-ops-panel">
          <Choice title="Authenticator app" text="Got a new phone, or want to use another app? Connect it here. The old one stops working." action="Change phone or app" onClick={() => choose("phone")} />
          <Choice
            title="Recovery codes"
            text={left === 0 ? "You have none left. Get new ones, so you can still sign in without your phone." : `${left} left. New codes replace all the old ones.`}
            urgent={left !== null && left <= 2}
            action="Get new codes"
            onClick={() => choose("codes")}
          />
        </div>
        <button type="button" onClick={leave} className={quiet}>Back to Intrafleet</button>
      </div>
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

type Shared = { busy: boolean; alert: ReactNode; setError: (e: string | null) => void };

/** Every change takes a code, so a browser left signed in isn't enough. */
function Prove({ task, onCode, run, onCancel, busy, alert, setError }: Shared & { task: Task; onCode: (code: string) => void; run: (work: () => Promise<void>) => Promise<void>; onCancel: () => void }) {
  const [way, setWay] = useState<"app" | "recovery" | "password" | "email">("app");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const go = (next: typeof way) => {
    setWay(next);
    setCode("");
    setError(null);
  };
  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (way === "password") {
      if (!password) return setError("Enter your password.");
      return run(async () => {
        await post("/email-code", { password });
        go("email");
      });
    }
    if (!code.trim()) return setError("Enter a code first.");
    onCode(code);
  }
  const sub = {
    app: "First enter a code from the app you use now.",
    recovery: "First enter one of the recovery codes you saved.",
    password: "First enter your password. Then we'll email you a code.",
    email: "We emailed you a code. It works for 10 minutes. Check your spam folder too.",
  }[way];
  return (
    <form onSubmit={onSubmit} noValidate>
      <Heading title={task === "phone" ? "Change phone or app" : "Get new recovery codes"} sub={`${sub}${task === "phone" ? " Your current app keeps working until the new one is set up." : ""}`} />
      {task === "phone" && <AutofillTip />}
      <div className="mt-6">
        {way === "password" ? (
          <PasswordField label="Password" autoComplete="current-password" autoFocus value={password} onChange={(e) => setPassword(e.target.value)} />
        ) : (
          <CodeField
            key={way}
            label={way === "app" ? "Code from the app" : way === "email" ? "Code from the email" : "Recovery code"}
            value={code}
            onChange={setCode}
            recovery={way === "recovery"}
            onComplete={(c) => !busy && onCode(c)}
          />
        )}
      </div>
      {alert}
      <button disabled={busy} className={button}>{busy ? "One moment…" : way === "password" ? "Email me a code" : "Continue"}</button>
      <div className="mt-5 flex flex-col items-start gap-2 text-[13px]">
        <p className="text-ops-muted">Another way:</p>
        {way !== "app" && <button type="button" onClick={() => go("app")} className={link}>Use the app</button>}
        {way !== "password" && <button type="button" onClick={() => go("password")} className={link}>{way === "email" ? "Send a new code" : "Email me a code"}</button>}
        {way !== "recovery" && <button type="button" onClick={() => go("recovery")} className={link}>Use a recovery code</button>}
        <button type="button" onClick={onCancel} className="mt-2 text-ops-muted hover:text-ops-ink">Cancel</button>
      </div>
    </form>
  );
}

function Scan({ setup, onCode, busy, alert, setError }: Shared & { setup: Setup; onCode: (code: string) => void }) {
  const [code, setCode] = useState("");
  return (
    <form
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        if (busy) return;
        if (!code.trim()) return setError("Enter the code your app shows.");
        onCode(code);
      }}
    >
      <Heading title="Scan this with your app" sub="In your authenticator app, choose to add an account and point the camera at this square." />
      <div className="mt-6 grid place-items-center rounded-md border border-ops-line bg-white p-4">
        <QRCodeSVG value={setup.uri} size={196} marginSize={2} title="QR code for your authenticator app" />
      </div>
      <p className="mt-3 text-[12.5px] text-ops-muted">
        Can&apos;t scan? Type this key into the app: <span className="break-words font-mono text-ops-ink2">{setup.secret.match(/.{4}/g)?.join(" ")}</span>
      </p>
      <p className="mt-1.5 text-[12.5px] text-ops-muted">
        On your phone now? <a href={setup.uri} className={link}>Open your authenticator app</a>
      </p>
      <div className="mt-5">
        <CodeField label="Code from the app" value={code} onChange={setCode} onComplete={(c) => !busy && onCode(c)} />
      </div>
      {alert}
      <button disabled={busy} className={button}>{busy ? "Checking…" : "Turn on"}</button>
    </form>
  );
}

function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState<"yes" | "blocked" | null>(null);
  return (
    <div>
      <Heading title="Save your recovery codes" sub="If you lose your phone, one of these signs you in instead. Each works once. This is the only time they're shown, so keep them somewhere safe that isn't your phone. Any earlier codes no longer work." />
      <ul aria-label="Recovery codes" className="mt-6 grid gap-x-6 gap-y-1.5 rounded-md border border-ops-line bg-ops-panel p-4 font-mono text-[13px] text-ops-ink sm:grid-cols-2">
        {codes.map((c) => <li key={c}>{c}</li>)}
      </ul>
      <button type="button" onClick={() => navigator.clipboard.writeText(codes.join("\n")).then(() => setCopied("yes"), () => setCopied("blocked"))} className={`mt-3 text-[13px] ${link}`}>
        {copied === "yes" ? "Copied" : "Copy all"}
      </button>
      {copied === "blocked" && <p role="alert" className="mt-2 text-[13px] text-ops-coral">Copying is blocked in this browser. Select the codes and copy them, or write them down.</p>}
      <label className="mt-5 flex items-center gap-2.5 text-[13.5px] text-ops-ink2">
        <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} className="h-4 w-4" />
        I&apos;ve saved these codes
      </label>
      <button type="button" disabled={!saved} onClick={onDone} className={button}>Continue</button>
    </div>
  );
}

function Choice({ title, text, action, urgent, onClick }: { title: string; text: string; action: string; urgent?: boolean; onClick: () => void }) {
  return (
    <div className="p-4">
      <p className="text-[14px] font-semibold text-ops-ink">{title}</p>
      <p className={`mt-0.5 text-[13px] ${urgent ? "text-ops-amber" : "text-ops-muted"}`}>{text}</p>
      <button type="button" onClick={onClick} className={`mt-2 text-[13px] ${link}`}>{action}</button>
    </div>
  );
}

function AutofillTip() {
  return (
    <p className="mt-3 text-[13px] text-ops-muted">
      Want your phone to fill in the code for you? Use the app that saves your passwords, such as Apple&apos;s Passwords app on an iPhone. Google Authenticator only lets you copy it.
    </p>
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
