"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { LogoMark } from "@/components/Logo";
import { IconLogout } from "@/components/ops/icons";
import { ThemeToggle, TwoStepLink } from "@/components/ops/AppShell";
import { api, ApiError, hasToken, logout, restoreSession, type Me } from "@/lib/api";

/** The Admin area has its own frame: an admin who hasn't picked a client can't load the client pages' data. */
export default function AdminLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [authed, setAuthed] = useState(hasToken);
  useEffect(() => {
    if (authed) return;
    restoreSession().then((ok) => (ok ? setAuthed(true) : router.replace("/login")));
  }, [authed, router]);
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/auth/me"), enabled: authed, retry: false });

  if (!authed || me.isLoading) {
    return (
      <div className="ops-root flex min-h-dvh items-center justify-center font-ops text-sm text-ops-muted" aria-busy="true">
        Signing you in…
      </div>
    );
  }
  async function signOut() {
    await logout();
    router.replace("/login");
  }
  // The dashboard sends every 403 here, so this can also be someone who was removed from their company's team.
  const noAccess = me.error instanceof ApiError && me.error.status === 403;
  if (noAccess || !me.data?.is_platform_admin) {
    const failed = !noAccess && !me.data;
    return (
      <div className="ops-root grid min-h-dvh place-items-center px-6 font-ops">
        <div role="alert" className="max-w-sm rounded-lg border border-ops-line bg-ops-panel p-6 text-sm shadow-float">
          <p className="font-semibold text-ops-ink">
            {noAccess ? "You no longer have access" : failed ? "Could not load your account" : "Intrafleet admins only"}
          </p>
          <p className="mt-1 text-ops-muted">
            {noAccess
              ? "This account isn't on a company's team any more. Ask your company's admin for a new invitation."
              : failed
                ? (me.error as Error | null)?.message
                : "This area is for the Intrafleet team. Your fleet is on the dashboard."}
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            {failed && (
              <button type="button" onClick={() => me.refetch()} className="min-h-[36px] rounded-md bg-ops-blue px-3 font-semibold text-ops-onblue hover:bg-ops-blue2">
                Try again
              </button>
            )}
            {!failed && !noAccess && (
              <Link href="/dashboard" className="inline-flex min-h-[36px] items-center rounded-md bg-ops-blue px-3 font-semibold text-ops-onblue hover:bg-ops-blue2">
                Go to the dashboard
              </Link>
            )}
            <button type="button" onClick={signOut} className="min-h-[36px] rounded-md border border-ops-line px-3 font-semibold text-ops-ink2 hover:bg-ops-canvas">
              Sign out
            </button>
          </div>
        </div>
      </div>
    );
  }
  return (
    <div className="ops-root min-h-dvh font-ops text-[14px]">
      <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-ops-line bg-ops-panel/95 px-3 shadow-bar backdrop-blur sm:px-5">
        <span className="grid h-9 w-9 place-items-center rounded-lg bg-[#111827] ring-1 ring-ops-line">
          <LogoMark size={24} base={false} />
        </span>
        <span className="leading-tight">
          <span className="block text-[15px] font-bold tracking-[-0.01em] text-ops-ink">Intrafleet</span>
          <span className="block text-[10px] font-semibold uppercase tracking-[0.12em] text-ops-faint">Admin</span>
        </span>
        <span className="ml-auto hidden truncate text-[13px] text-ops-muted sm:block">{me.data.email}</span>
        <TwoStepLink className="grid h-10 w-10 place-items-center rounded-md border border-ops-line text-ops-ink2 hover:bg-ops-canvas" />
        <ThemeToggle />
        <button
          type="button"
          onClick={signOut}
          className="grid h-10 w-10 place-items-center rounded-md border border-ops-line text-ops-ink2 hover:bg-ops-canvas"
          aria-label="Sign out"
        >
          <IconLogout size={17} />
        </button>
      </header>
      <main className="mx-auto max-w-6xl">{children}</main>
    </div>
  );
}
