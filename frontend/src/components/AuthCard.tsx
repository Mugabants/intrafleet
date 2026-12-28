import Link from "next/link";
import type { ReactNode } from "react";
import { Lockup } from "@/components/Logo";

/** The frame of the small pages around signing in: logo, heading, and whatever goes under it. */
export function AuthCard({ title, sub, children }: { title: string; sub?: ReactNode; children?: ReactNode }) {
  return (
    <div className="ops-root flex min-h-dvh flex-col items-center justify-center px-6 py-16 font-ops">
      <Link href="/" aria-label="Intrafleet Tech home" className="mb-10 rounded-xl bg-[#0b0f17] px-5 py-4">
        <Lockup size={52} />
      </Link>
      <div className="w-full max-w-sm">
        <h1 className="text-[24px] font-semibold tracking-[-0.01em] text-ops-ink">{title}</h1>
        {sub && <p className="mt-1.5 text-[13.5px] text-ops-muted">{sub}</p>}
        {children}
      </div>
    </div>
  );
}

export function AuthError({ children }: { children: ReactNode }) {
  return children ? (
    <p role="alert" className="mt-4 rounded-md border border-ops-coral/30 bg-ops-coralsoft px-3 py-2 text-[13px] text-ops-coral">
      {children}
    </p>
  ) : null;
}

export const authButton = "mt-6 grid h-11 w-full place-items-center rounded-md bg-ops-blue text-[14px] font-semibold text-white hover:bg-ops-blue2 disabled:opacity-60";
export const authLink = "mt-4 inline-block text-[13px] font-semibold text-ops-blue hover:underline";
