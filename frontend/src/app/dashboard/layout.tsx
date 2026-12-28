"use client";
import dynamic from "next/dynamic";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { LogoMark } from "@/components/Logo";
import AppShell from "@/components/ops/AppShell";
import EarlyRequests from "@/components/ops/EarlyRequests";
import { ApiError, hasToken, restoreSession, PASSWORD_CHANGE_REQUIRED } from "@/lib/api";
import { useLiveFleet } from "@/lib/ops/useOps";

const MapCode = dynamic(() => import("@/components/ops/MapCode"));
const MAP_PAGES = ["/dashboard", "/dashboard/live", "/dashboard/replay"];

function Gate({ pathname, children }: { pathname: string; children: ReactNode }) {
  const router = useRouter();
  const live = useLiveFleet();
  useEffect(() => {
    if (live.error instanceof ApiError && live.error.status === 401) router.replace("/login");
    // an Intrafleet admin who hasn't picked a client: the client pages aren't theirs to load
    if (live.error instanceof ApiError && live.error.status === 403
        && live.error.message !== PASSWORD_CHANGE_REQUIRED) router.replace("/admin");
  }, [live.error, router]);
  if (live.isLoading) {
    return (
      <div className="ops-root flex min-h-dvh flex-col items-center justify-center gap-4 font-ops text-sm text-ops-muted" aria-busy="true">
        <span className="grid h-16 w-16 place-items-center rounded-2xl bg-[#111827] ring-1 ring-ops-line">
          <LogoMark size={42} animated base={false} />
        </span>
        Loading your fleet…
        <EarlyRequests pathname={pathname} />
      </div>
    );
  }
  if (live.error && !live.data && !(live.error instanceof ApiError && (live.error.status === 401 || live.error.status === 403))) {
    return (
      <div className="ops-root grid min-h-dvh place-items-center px-6 font-ops">
        <div role="alert" className="max-w-sm rounded-lg border border-ops-line bg-ops-panel p-6 text-sm shadow-float">
          <p className="font-semibold text-ops-coral">Could not load fleet data</p>
          <p className="mt-1 text-ops-muted">{(live.error as Error).message}</p>
          <button onClick={() => live.refetch()} className="mt-4 min-h-[36px] rounded-md bg-ops-blue px-3 font-semibold text-ops-onblue hover:bg-ops-blue2">
            Try again
          </button>
        </div>
      </div>
    );
  }
  return <AppShell>{children}</AppShell>;
}

export default function DashboardLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname() ?? "";
  // After a reload the access token is gone; get a new one from the sign-in cookie before loading data.
  const [authed, setAuthed] = useState(hasToken);
  useEffect(() => {
    if (authed) return;
    restoreSession().then((ok) => (ok ? setAuthed(true) : router.replace("/login")));
  }, [authed, router]);
  return (
    <>
      {MAP_PAGES.includes(pathname) && <MapCode />}
      {authed ? (
        <Gate pathname={pathname}>{children}</Gate>
      ) : (
        <div className="ops-root flex min-h-dvh items-center justify-center font-ops text-sm text-ops-muted" aria-busy="true">
          Signing you in…
        </div>
      )}
    </>
  );
}
