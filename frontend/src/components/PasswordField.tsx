"use client";
import { Eye, EyeOff } from "lucide-react";
import { InputHTMLAttributes, ReactNode, useId, useState } from "react";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "id" | "className"> & {
  label: ReactNode;
  /** Small print under the box. */
  note?: ReactNode;
};

/** A password box with an eye button that shows or hides what was typed. */
export function PasswordField({ label, note, ...input }: Props) {
  const id = useId();
  const [shown, setShown] = useState(false);
  const Icon = shown ? EyeOff : Eye;
  return (
    <div className="text-[13px] font-semibold text-ops-ink2">
      <label htmlFor={id} className="block">{label}</label>
      <div className="relative mt-1.5">
        {/* Edge draws an eye of its own in password boxes: hidden, so there is only one */}
        <input
          {...input}
          id={id}
          type={shown ? "text" : "password"}
          aria-describedby={note ? `${id}-note` : undefined}
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          className="h-11 w-full rounded-md border border-ops-line bg-ops-panel pl-3 pr-11 text-[15px] font-normal text-ops-ink focus:border-ops-blue [&::-ms-reveal]:hidden"
        />
        <button
          type="button"
          onClick={() => setShown(!shown)}
          aria-label={shown ? "Hide password" : "Show password"}
          title={shown ? "Hide password" : "Show password"}
          aria-controls={id}
          className="absolute inset-y-0 right-0 grid w-11 place-items-center rounded-md text-ops-muted hover:text-ops-ink"
        >
          <Icon size={18} aria-hidden />
        </button>
      </div>
      {note && <p id={`${id}-note`} className="mt-1 text-[12px] font-normal text-ops-muted">{note}</p>}
    </div>
  );
}
