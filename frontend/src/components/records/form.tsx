"use client";
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { IconClose } from "@/components/ops/icons";
import { Button } from "@/components/ops/ui";

const control =
  "h-9 w-full rounded-md border border-ops-line bg-ops-panel px-2.5 text-[13.5px] text-ops-ink placeholder:text-ops-faint focus:border-ops-blue focus:outline-none disabled:opacity-60";

export function Field({ label, hint, children, wide = false }: { label: string; hint?: string; children: (id: string) => ReactNode; wide?: boolean }) {
  const id = useId();
  return (
    <div className={wide ? "sm:col-span-2" : ""}>
      <label htmlFor={id} className="mb-1 block text-[12px] font-semibold text-ops-ink2">
        {label}
      </label>
      {children(id)}
      {hint && <p className="mt-1 text-[11.5px] text-ops-muted">{hint}</p>}
    </div>
  );
}

type InputProps = {
  value: string;
  onChange: (v: string) => void;
  type?: "text" | "number" | "date" | "datetime-local" | "email" | "tel";
  required?: boolean;
  placeholder?: string;
  step?: string;
  min?: string;
  maxLength?: number;
  disabled?: boolean;
};

export function TextField({ label, hint, wide, ...p }: InputProps & { label: string; hint?: string; wide?: boolean }) {
  return (
    <Field label={p.required ? `${label} *` : label} hint={hint} wide={wide}>
      {(id) => (
        <input
          id={id}
          className={control}
          value={p.value}
          onChange={(e) => p.onChange(e.target.value)}
          type={p.type ?? "text"}
          required={p.required}
          placeholder={p.placeholder}
          step={p.step ?? (p.type === "number" ? "any" : undefined)}
          min={p.min ?? (p.type === "number" ? "0" : undefined)}
          maxLength={p.maxLength}
          disabled={p.disabled}
        />
      )}
    </Field>
  );
}

export function SelectField({
  label,
  value,
  onChange,
  options,
  required,
  hint,
  wide,
  disabled,
  current,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: { value: string; label: string }[];
  required?: boolean;
  hint?: string;
  wide?: boolean;
  disabled?: boolean;
  /** what the saved value is called, for when it's no longer among the options (a removed vehicle or driver) */
  current?: string | null;
}) {
  // the browser would show the first option for a value that isn't listed, while the form still held the real one
  const all = options.some((o) => o.value === value)
    ? options
    : [{ value, label: value ? (current ? `${current} (removed)` : "Not in the list") : "Choose…" }, ...options];
  return (
    <Field label={required ? `${label} *` : label} hint={hint} wide={wide}>
      {(id) => (
        <select id={id} className={control} value={value} onChange={(e) => onChange(e.target.value)} required={required} disabled={disabled}>
          {all.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      )}
    </Field>
  );
}

export function TextArea({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  return (
    <Field label={label} wide>
      {(id) => (
        <textarea
          id={id}
          rows={3}
          className={`${control} h-auto py-2`}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          maxLength={2000}
        />
      )}
    </Field>
  );
}

/** Side sheet with a form. Escape or the backdrop closes it; focus moves into it on open and back on close. */
export function Sheet({
  title,
  sub,
  open,
  onClose,
  onSubmit,
  submitLabel,
  busyLabel = "Saving…",
  danger = false,
  busy,
  error,
  children,
}: {
  title: string;
  sub?: string;
  open: boolean;
  onClose: () => void;
  onSubmit: () => void;
  submitLabel: string;
  busyLabel?: string;
  /** a red button, for what can do harm */
  danger?: boolean;
  busy?: boolean;
  error?: string | null;
  children: ReactNode;
}) {
  const panel = useRef<HTMLFormElement>(null);
  // kept in a ref: pages pass a new onClose whenever their data refreshes, and that must not move the focus mid-typing
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });
  useEffect(() => {
    if (!open) return;
    const before = document.activeElement as HTMLElement | null;
    panel.current?.querySelector<HTMLElement>("input, select, textarea")?.focus();
    const esc = (e: KeyboardEvent) => e.key === "Escape" && close.current();
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("keydown", esc);
      before?.focus?.();
    };
  }, [open]);
  if (!open) return null;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    onSubmit();
  };
  return (
    <div className="fixed inset-0 z-50" role="dialog" aria-modal="true" aria-label={title}>
      <button type="button" className="absolute inset-0 bg-[#0b1220]/45" aria-label="Close" onClick={onClose} />
      <form
        ref={panel}
        onSubmit={submit}
        className="absolute inset-y-0 right-0 flex w-full max-w-[520px] flex-col bg-ops-panel shadow-overlay"
      >
        <header className="flex items-start justify-between gap-3 border-b border-ops-line px-5 py-4">
          <div>
            <h2 className="text-[16px] font-semibold text-ops-ink">{title}</h2>
            {sub && <p className="mt-0.5 text-[12.5px] text-ops-muted">{sub}</p>}
          </div>
          <button type="button" onClick={onClose} className="grid h-9 w-9 shrink-0 place-items-center rounded-md text-ops-muted hover:bg-ops-canvas" aria-label="Close">
            <IconClose size={18} />
          </button>
        </header>
        <div className="flex-1 overflow-y-auto px-5 py-4">
          <div className="grid gap-4 sm:grid-cols-2">{children}</div>
        </div>
        <footer className="border-t border-ops-line px-5 py-3">
          {error && (
            <p role="alert" className="mb-2 rounded-md bg-ops-coralsoft px-3 py-2 text-[12.5px] font-semibold text-ops-coral">
              {error}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <button type="button" onClick={onClose} className="min-h-[36px] rounded-md border border-ops-line px-3 text-[13px] font-semibold text-ops-ink hover:bg-ops-canvas">
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              className={`min-h-[36px] rounded-md border px-4 text-[13px] font-semibold disabled:opacity-60 ${
                danger ? "border-ops-coral bg-ops-coralsoft text-ops-coral" : "border-ops-blue bg-ops-blue text-ops-onblue hover:bg-ops-blue2"
              }`}
            >
              {busy ? busyLabel : submitLabel}
            </button>
          </div>
        </footer>
      </form>
    </div>
  );
}

/** Small text button for table rows. */
export function RowButton({ children, onClick, tone = "blue", disabled }: { children: ReactNode; onClick: () => void; tone?: "blue" | "coral"; disabled?: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`min-h-[32px] rounded px-2 text-[12.5px] font-semibold hover:bg-ops-canvas disabled:opacity-50 ${tone === "coral" ? "text-ops-coral" : "text-ops-blue"}`}
    >
      {children}
    </button>
  );
}

/** Waiting for the second click of a two-click action; gives up after a few seconds. */
export function useArmed() {
  const [armed, setArmed] = useState(false);
  useEffect(() => {
    if (!armed) return;
    const t = setTimeout(() => setArmed(false), 4000);
    return () => clearTimeout(t);
  }, [armed]);
  return [armed, setArmed] as const;
}

/** Delete with a second click to confirm, so one slip doesn't remove a record. */
export function DeleteButton({ onConfirm, busy, what }: { onConfirm: () => void; busy?: boolean; what: string }) {
  const [armed, setArmed] = useArmed();
  return armed ? (
    <RowButton tone="coral" onClick={onConfirm} disabled={busy}>
      {busy ? "Removing…" : `Confirm remove`}
    </RowButton>
  ) : (
    <RowButton tone="coral" onClick={() => setArmed(true)}>
      <span aria-label={`Remove ${what}`}>Remove</span>
    </RowButton>
  );
}

export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <p role="alert" className="m-3 rounded-md bg-ops-coralsoft px-3 py-2 text-[12.5px] font-semibold text-ops-coral">
      {(error as Error).message}
    </p>
  );
}

export type EmailStatus = "sent" | "not_configured" | "no_recipients" | "failed";

/** A new invitation: whether its email went out, and the link to copy either way. */
export function InviteReady({ email, status, expires, link, note }: { email: string; status: EmailStatus; expires: string; link: string; note: string }) {
  const sent = status === "sent";
  return (
    <div className="space-y-3 sm:col-span-2">
      <p role="status" className={`text-[13px] ${sent ? "text-ops-ink2" : "text-ops-amber"}`}>
        {sent
          ? `We emailed the link to ${email}. If it doesn't arrive, ask them to check spam, or send it yourself.`
          : status === "not_configured"
            ? "No email was sent because email isn't set up yet. Send them this link yourself, by WhatsApp or SMS."
            : `The email to ${email} couldn't be sent. Send them this link yourself, by WhatsApp or SMS.`}
      </p>
      <CopyLink link={link} />
      <p className="text-[12px] text-ops-muted">
        The link works once and expires on {expires}. {note}
      </p>
    </div>
  );
}

/** A one-time link with a copy button (invitations and password resets). */
export function CopyLink({ link, label = "Invitation link" }: { link: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="flex gap-2">
      <input readOnly value={link} onFocus={(e) => e.currentTarget.select()} aria-label={label} className="h-9 min-w-0 flex-1 rounded-md border border-ops-line bg-ops-canvas px-2.5 font-mono text-[12px] text-ops-ink" />
      <Button
        variant="primary"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(link);
            setCopied(true);
          } catch {
            /* clipboard blocked: the field is selectable */
          }
        }}
      >
        {copied ? "Copied" : "Copy link"}
      </Button>
    </div>
  );
}
