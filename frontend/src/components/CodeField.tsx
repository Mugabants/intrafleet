"use client";
import { useEffect, useId, useState } from "react";

const SIX_DIGITS = /^\d{6}$/;
const digits = (text: string) => text.replace(/[\s-]/g, "");

type Props = {
  label: string;
  value: string;
  onChange: (v: string) => void;
  /** A recovery code: longer, with letters, and never filled in by the phone. */
  recovery?: boolean;
  /** Called once all six digits are there, so a code that is filled in or pasted needs no button. */
  onComplete?: (code: string) => void;
};

/** Where a two-step code is typed. Phones and password managers that hold the code offer to fill it in. */
export function CodeField({ label, value, onChange, recovery, onComplete }: Props) {
  const id = useId();
  const [canPaste, setCanPaste] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  useEffect(() => setCanPaste(!!navigator.clipboard?.readText), []);

  function change(text: string) {
    setNote(null);
    onChange(text);
    if (!recovery && SIX_DIGITS.test(digits(text)) && digits(text) !== digits(value)) onComplete?.(digits(text));
  }

  // authenticator apps that can't fill in a code do let you copy it
  async function paste() {
    const text = await navigator.clipboard.readText().catch(() => null);
    if (text === null) setNote("Your browser didn't allow it. Press and hold the box to paste.");
    else if (!SIX_DIGITS.test(digits(text))) setNote("Copy the 6-digit code first, then press Paste.");
    else change(digits(text));
  }

  return (
    <div>
      <label htmlFor={id} className="block text-[13px] font-semibold text-ops-ink2">{label}</label>
      <div className="relative mt-1.5">
        <input
          id={id}
          key={recovery ? "recovery" : "code"} // a fresh box, so the phone shows the right keyboard
          name={recovery ? "recovery-code" : "one-time-code"}
          value={value}
          onChange={(e) => change(e.target.value)}
          autoFocus
          required
          inputMode={recovery ? "text" : "numeric"}
          autoComplete={recovery ? "off" : "one-time-code"}
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          maxLength={40}
          placeholder={recovery ? "xxxx-xxxx-xxxx-xxxx" : "123 456"}
          className="h-11 w-full rounded-md border border-ops-line bg-ops-panel px-3 font-mono text-[16px] font-normal tracking-[0.08em] text-ops-ink placeholder:text-ops-faint focus:border-ops-blue"
        />
        {!recovery && canPaste && !value && (
          <button type="button" onClick={paste} className="absolute inset-y-0 right-0 px-3.5 text-[13px] font-semibold text-ops-blue hover:underline">
            Paste
          </button>
        )}
      </div>
      {note && <p role="status" className="mt-1.5 text-[12.5px] text-ops-muted">{note}</p>}
    </div>
  );
}
