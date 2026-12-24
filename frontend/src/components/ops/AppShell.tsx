"use client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState, type ReactElement, type ReactNode } from "react";
import { LogoMark } from "@/components/Logo";
import { AlertToasts, NotificationBell } from "./Notifications";
import { api, logout, viewAs, type Me } from "@/lib/api";
import { ago } from "@/lib/format";
import { POLL_MS, useLiveFleet, useNow } from "@/lib/ops/useOps";
import {
  IconAlert, IconAnalytics, IconClose, IconDrivers, IconFuel, IconLogout, IconMenu, IconOverview,
  IconEdit, IconGauge, IconMoon, IconPlay, IconTeam, IconReport, IconRoute, IconSearch, IconSun, IconTruck, IconWrench,
} from "./icons";
import { setOpsTheme, useOpsTheme } from "@/lib/ops/theme";
import { fleetExceptions, useFleetRecords } from "@/lib/ops/fleetRecords";
import { tripView } from "@/lib/ops/trips";
import { useTrips, useVehicles } from "@/lib/records";

type NavItem = { href: string; label: string; icon: (p: { size?: number }) => ReactElement; badge?: number; badgeTone?: "amber" | "coral" };

export const NAV_BASE = "/dashboard";

export function ThemeToggle() {
  const theme = useOpsTheme();
  const dark = theme === "dark";
  return (
    <button
      type="button"
      onClick={() => setOpsTheme(dark ? "light" : "dark")}
      className="grid h-10 w-10 shrink-0 place-items-center rounded-md border border-ops-line text-ops-ink2 hover:bg-ops-canvas"
      aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
      title={dark ? "Light mode" : "Dark mode"}
    >
      {dark ? <IconSun size={18} /> : <IconMoon size={18} />}
    </button>
  );
}

function LiveState() {
  const live = useLiveFleet();
  const now = useNow();
  const age = live.dataUpdatedAt ? now - live.dataUpdatedAt : Infinity;
  const state = live.isError ? "down" : age > POLL_MS * 3 ? "stale" : "live";
  const dot = state === "live" ? "bg-ops-green" : state === "stale" ? "bg-ops-amber" : "bg-ops-coral";
  const label = state === "live" ? "Streaming" : state === "stale" ? "Delayed" : "Reconnecting";
  return (
    <span className="flex items-center gap-2 whitespace-nowrap text-[12.5px] text-ops-ink2" role="status" aria-live="polite">
      <span className="relative flex h-2 w-2">
        {state === "live" && <span className={`absolute inset-0 animate-ping rounded-full ${dot} opacity-50 motion-reduce:hidden`} />}
        <span className={`relative h-2 w-2 rounded-full ${dot}`} />
      </span>
      <span className="sr-only font-semibold text-ops-ink sm:not-sr-only">{label}</span>
      {live.dataUpdatedAt > 0 && <span className="hidden text-ops-faint xl:inline">{ago(new Date(live.dataUpdatedAt).toISOString(), now)}</span>}
    </span>
  );
}

function GlobalSearch() {
  const router = useRouter();
  const live = useLiveFleet();
  const rec = useFleetRecords();
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const results = useMemo(() => {
    const s = q.trim().toLowerCase();
    if (!s) return [];
    // every vehicle on file; the ones without a tracker aren't on the live map, so they open under Records
    const onMap = new Set((live.data ?? []).map((v) => v.vehicle_id));
    const veh = rec.vehicles
      .filter((v) => v.registration.toLowerCase().includes(s) || (v.name ?? "").toLowerCase().includes(s))
      .map((v) => ({ key: v.id, kind: "Vehicle", title: v.registration, sub: v.name ?? "", href: onMap.has(v.id) ? `${NAV_BASE}/live?v=${encodeURIComponent(v.id)}` : `${NAV_BASE}/records?tab=vehicles` }));
    const drv = rec.drivers
      .filter((d) => d.full_name.toLowerCase().includes(s))
      .map((d) => ({ key: d.id, kind: "Driver", title: d.full_name, sub: d.vehicle_registration ?? "No vehicle", href: `${NAV_BASE}/drivers?d=${encodeURIComponent(d.id)}` }));
    return [...veh, ...drv].slice(0, 8);
  }, [q, live.data, rec.vehicles, rec.drivers]);

  useEffect(() => {
    const close = (e: MouseEvent) => box.current && !box.current.contains(e.target as Node) && setOpen(false);
    const key = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        box.current?.querySelector("input")?.focus();
      }
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", key);
    };
  }, []);

  const go = (href: string) => {
    setOpen(false);
    setQ("");
    router.push(href);
  };

  return (
    <div ref={box} className="relative w-full max-w-[420px]">
      <label className="flex h-9 items-center gap-2 rounded-md border border-ops-line bg-ops-panel px-2.5 text-ops-faint focus-within:border-ops-blue">
        <IconSearch size={16} />
        <input
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setOpen(true);
            setActive(0);
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") setActive((a) => Math.min(a + 1, results.length - 1));
            if (e.key === "ArrowUp") setActive((a) => Math.max(a - 1, 0));
            if (e.key === "Enter" && results[active]) go(results[active].href);
            if (e.key === "Escape") setOpen(false);
          }}
          placeholder="Search vehicle or driver"
          aria-label="Search vehicles and drivers"
          role="combobox"
          aria-expanded={open && results.length > 0}
          aria-controls="ops-search-results"
          className="min-w-0 flex-1 bg-transparent text-[13.5px] text-ops-ink outline-none placeholder:text-ops-faint"
          style={{ outline: "none" }}
        />
        <kbd className="hidden rounded border border-ops-line px-1.5 font-mono text-[10.5px] text-ops-faint md:inline">Ctrl K</kbd>
      </label>
      {open && q.trim() && (
        <ul id="ops-search-results" role="listbox" className="absolute left-0 right-0 top-10 z-40 overflow-hidden rounded-md border border-ops-line bg-ops-panel py-1 shadow-overlay">
          {results.length === 0 && <li className="px-3 py-2 text-[13px] text-ops-muted">No vehicle or driver matches.</li>}
          {results.map((r, i) => (
            <li key={r.kind + r.key} role="option" aria-selected={i === active}>
              <button
                type="button"
                onMouseEnter={() => setActive(i)}
                onClick={() => go(r.href)}
                className={`flex w-full items-center gap-3 px-3 py-2 text-left ${i === active ? "bg-ops-bluesoft" : ""}`}
              >
                <span className="w-14 shrink-0 text-[10.5px] font-semibold uppercase tracking-[0.06em] text-ops-faint">{r.kind}</span>
                <span className="min-w-0 flex-1 truncate text-[13px] font-semibold text-ops-ink">{r.title}</span>
                <span className="truncate text-[12px] text-ops-muted">{r.sub}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Sidebar({ nav, pathname, onNavigate, me }: { nav: NavItem[]; pathname: string; onNavigate?: () => void; me?: Me }) {
  const router = useRouter();
  const live = useLiveFleet();
  const vehicles = live.data ?? []; // the ones with a tracker
  const total = useVehicles().data?.length;
  const reporting = vehicles.filter((v) => v.connectivity === "online" || v.status === "parked").length;
  const isDemo = vehicles.some((v) => v.is_demo) || me?.is_demo;
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2.5 px-4 pb-4 pt-4">
        <span className="grid h-9 w-9 place-items-center rounded-lg bg-[#111827] ring-1 ring-ops-line">
          <LogoMark size={24} base={false} />
        </span>
        <span className="leading-tight">
          <span className="block text-[15px] font-bold tracking-[-0.01em] text-ops-ink">Intrafleet</span>
          <span className="block text-[10px] font-semibold uppercase tracking-[0.12em] text-ops-faint">Fleet intelligence</span>
        </span>
      </div>

      <div className="mx-3 mb-4 flex items-center gap-3 rounded-lg border border-ops-line bg-ops-panel px-3 py-2.5">
        <span className="grid h-8 w-8 shrink-0 place-items-center rounded-md bg-ops-bluesoft text-[11px] font-bold text-ops-blue">
          {(me?.organization ?? "Intrafleet").split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase()}
        </span>
        <span className="min-w-0">
          <span className="block truncate text-[13px] font-semibold text-ops-ink">{me?.organization ?? "Intrafleet Tech"}</span>
          <span className="block text-[11.5px] text-ops-muted">{total == null ? "Loading vehicles…" : `${total} vehicle${total === 1 ? "" : "s"}`}</span>
        </span>
      </div>

      <p className="px-4 pb-1.5 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-ops-faint">Workspace</p>
      <nav aria-label="Main" className="flex-1 overflow-y-auto px-2">
        <ul className="space-y-0.5">
          {nav.map((n) => {
            const active = n.href === NAV_BASE ? pathname === NAV_BASE : pathname.startsWith(n.href);
            const Icon = n.icon;
            return (
              <li key={n.href}>
                <Link
                  href={n.href}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  className={`flex min-h-[40px] items-center gap-3 rounded-md px-3 text-[13.5px] transition-colors ${
                    active
                      ? "border border-ops-line bg-ops-panel font-semibold text-ops-blue shadow-[0_1px_2px_rgba(19,31,55,0.06)]"
                      : "border border-transparent text-ops-ink2 hover:bg-ops-panel/70 hover:text-ops-ink"
                  }`}
                >
                  <Icon size={18} />
                  <span className="flex-1">{n.label}</span>
                  {!!n.badge && (
                    <span
                      className={`grid h-5 min-w-[20px] place-items-center rounded px-1 text-[11px] font-bold ${
                        n.badgeTone === "coral" ? "bg-ops-coralsoft text-ops-coral" : "bg-ops-ambersoft text-ops-amber"
                      }`}
                    >
                      {n.badge}
                    </span>
                  )}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="space-y-2 p-3">
        <div className="rounded-lg border border-ops-line bg-ops-panel px-3 py-2.5">
          <p className="flex items-center gap-2 text-[12.5px] font-semibold text-ops-ink">
            <span className={`h-2 w-2 rounded-full ${live.isError ? "bg-ops-coral" : "bg-ops-green"}`} aria-hidden />
            {isDemo ? "Demo fleet (simulated)" : live.isError ? "Tracking server unreachable" : "Traccar connected"}
          </p>
          <p className="mt-0.5 text-[11.5px] text-ops-muted">
            {reporting} / {vehicles.length} units reporting
            {live.dataUpdatedAt > 0 && ` · ${new Date(live.dataUpdatedAt).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}`}
          </p>
        </div>
        <div className="flex items-center gap-2.5 px-1">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-ops-ink text-[11px] font-bold text-ops-panel">
            {(me?.full_name ?? me?.email ?? "U").slice(0, 2).toUpperCase()}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[12.5px] font-semibold text-ops-ink">{me?.full_name ?? "Signed in"}</span>
            <span className="block truncate text-[11px] text-ops-muted">{me?.email ?? ""}</span>
          </span>
          <button
            type="button"
            onClick={async () => {
              await logout();
              router.push("/login");
            }}
            className="grid h-9 w-9 place-items-center rounded-md text-ops-muted hover:bg-ops-panel hover:text-ops-ink"
            aria-label="Sign out"
            title="Sign out"
          >
            <IconLogout size={17} />
          </button>
        </div>
      </div>
    </div>
  );
}

const TITLES: Record<string, string> = {
  "": "Overview",
  live: "Live fleet",
  replay: "Replay",
  usage: "Distance & speed",
  alerts: "Alerts",
  drivers: "Drivers",
  routes: "Routes",
  maintenance: "Maintenance",
  fuel: "Fuel & energy",
  reports: "Reports",
  analytics: "Analytics",
  records: "Records",
  team: "Team",
};

function ViewingBanner({ name }: { name: string }) {
  const [busy, setBusy] = useState(false);
  return (
    <div role="status" className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-ops-amber/30 bg-ops-ambersoft px-3 py-2 text-[13px] text-ops-ink sm:px-5">
      <span className="min-w-0 flex-1">
        You&rsquo;re viewing <strong className="font-semibold">{name}</strong> as an Intrafleet admin. Changes you make are recorded under your name.
      </span>
      <button
        type="button"
        disabled={busy}
        onClick={() => {
          setBusy(true);
          viewAs(null).catch(() => setBusy(false));
        }}
        className="min-h-[32px] rounded-md border border-ops-line bg-ops-panel px-3 font-semibold text-ops-ink hover:bg-ops-canvas disabled:opacity-60"
      >
        Back to Admin
      </button>
    </div>
  );
}

export default function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname() ?? NAV_BASE;
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/auth/me"), staleTime: 300_000, retry: false });
  const [drawer, setDrawer] = useState(false);

  const rec = useFleetRecords();
  const workshopOrDue = rec.workshopOrOverdue;
  const live = useLiveFleet();
  const highOpen = useMemo(() => fleetExceptions(rec, live.data ?? []).filter((e) => e.severity === "High").length, [rec, live.data]);
  const trips = useTrips();
  // trips under way past their arrival time, or not yet left past their departure time
  const delayed = (trips.data ?? []).filter((t) => (t.status === "in_progress" || t.status === "scheduled") && tripView(t).group === "Delayed").length;
  const nonCompliant = rec.nonCompliant;
  const openAlerts = useQuery({
    queryKey: ["alerts-count"],
    queryFn: () => api<{ open: number }>("/alerts/count"),
    refetchInterval: 30_000,
    retry: false,
  }).data?.open;

  const nav: NavItem[] = [
    { href: NAV_BASE, label: "Overview", icon: IconOverview },
    { href: `${NAV_BASE}/live`, label: "Live fleet", icon: IconTruck },
    { href: `${NAV_BASE}/replay`, label: "Replay", icon: IconPlay },
    { href: `${NAV_BASE}/usage`, label: "Distance & speed", icon: IconGauge },
    { href: `${NAV_BASE}/alerts`, label: "Alerts", icon: IconAlert, badge: openAlerts, badgeTone: "coral" },
    { href: `${NAV_BASE}/drivers`, label: "Drivers", icon: IconDrivers, badge: nonCompliant, badgeTone: "coral" },
    { href: `${NAV_BASE}/routes`, label: "Routes", icon: IconRoute, badge: delayed, badgeTone: "amber" },
    { href: `${NAV_BASE}/maintenance`, label: "Maintenance", icon: IconWrench, badge: workshopOrDue, badgeTone: "amber" },
    { href: `${NAV_BASE}/fuel`, label: "Fuel & energy", icon: IconFuel },
    { href: `${NAV_BASE}/reports`, label: "Reports", icon: IconReport },
    { href: `${NAV_BASE}/analytics`, label: "Analytics", icon: IconAnalytics },
    { href: `${NAV_BASE}/records`, label: "Records", icon: IconEdit },
    ...(me.data?.role === "company_admin" || me.data?.role === "super_admin" ? [{ href: `${NAV_BASE}/team`, label: "Team", icon: IconTeam }] : []),
  ];
  const section = pathname.replace(NAV_BASE, "").split("/").filter(Boolean)[0] ?? "";

  useEffect(() => setDrawer(false), [pathname]);

  return (
    <div className="ops-root flex min-h-dvh font-ops text-[14px]">
      <a href="#ops-main" className="sr-only z-50 rounded bg-ops-panel px-3 py-2 focus:not-sr-only focus:fixed focus:left-3 focus:top-3">
        Skip to content
      </a>
      <aside className="sticky top-0 hidden h-dvh w-[252px] shrink-0 border-r border-ops-line bg-ops-nav lg:block">
        <Sidebar nav={nav} pathname={pathname} me={me.data} />
      </aside>

      {drawer && (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <button type="button" className="absolute inset-0 bg-[#0b1220]/50" aria-label="Close menu" onClick={() => setDrawer(false)} />
          <div className="absolute inset-y-0 left-0 w-[280px] max-w-[85vw] bg-ops-nav shadow-overlay">
            <button type="button" onClick={() => setDrawer(false)} className="absolute right-2 top-3 grid h-10 w-10 place-items-center rounded-md text-ops-muted hover:bg-ops-panel" aria-label="Close menu">
              <IconClose size={18} />
            </button>
            <Sidebar nav={nav} pathname={pathname} onNavigate={() => setDrawer(false)} me={me.data} />
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-3 border-b border-ops-line bg-ops-panel/95 px-3 shadow-bar backdrop-blur sm:px-5">
          <button type="button" onClick={() => setDrawer(true)} className="grid h-10 w-10 place-items-center rounded-md text-ops-ink2 hover:bg-ops-canvas lg:hidden" aria-label="Open menu">
            <IconMenu size={20} />
          </button>
          <nav aria-label="Breadcrumb" className="hidden min-w-0 items-center gap-2 text-[13px] md:flex">
            <span className="text-ops-muted">Operations</span>
            <span className="text-ops-faint" aria-hidden>›</span>
            <span className="truncate font-semibold text-ops-ink">{TITLES[section] ?? "Overview"}</span>
          </nav>
          <div className="mx-auto flex min-w-0 flex-1 justify-center md:px-6">
            <GlobalSearch />
          </div>
          <LiveState />
          <ThemeToggle />
          <NotificationBell urgent={highOpen} />
        </header>
        {me.data?.viewing_client && <ViewingBanner name={me.data.viewing_client.name} />}
        <main id="ops-main" className="min-w-0 flex-1">
          {children}
        </main>
        <AlertToasts />
      </div>
    </div>
  );
}
