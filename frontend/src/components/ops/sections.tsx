"use client";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";

const BASE = "/dashboard";
const records = (tab: string) => `${BASE}/records?tab=${tab}`;

export type Badge = { count?: number; tone: "amber" | "coral" };
export type BadgeKey = "drivers" | "trips" | "maintenance";
/** `tab`: the Records tab with the same subject, so both light up one tab here. */
type Page = { label: string; href: string; tab?: string; badge?: BadgeKey };
type Section = { label: string; pages: Page[] };

/** Pages that share one entry in the sidebar, shown as tabs above the page. */
export const SECTIONS = {
  tracking: {
    label: "Tracking",
    pages: [
      { label: "Live map", href: `${BASE}/live` },
      { label: "Replay", href: `${BASE}/replay` },
      { label: "Distance & speed", href: `${BASE}/usage` },
    ],
  },
  fleet: {
    label: "Fleet",
    pages: [
      { label: "Vehicles", href: records("vehicles"), tab: "vehicles" },
      { label: "Drivers", href: `${BASE}/drivers`, tab: "drivers", badge: "drivers" },
      { label: "Trips", href: `${BASE}/routes`, tab: "trips", badge: "trips" },
      { label: "Maintenance", href: `${BASE}/maintenance`, tab: "maintenance", badge: "maintenance" },
      { label: "Fuel", href: `${BASE}/fuel`, tab: "fuel" },
      { label: "Expenses", href: records("expenses"), tab: "expenses" },
      { label: "Zones", href: records("zones"), tab: "zones" },
    ],
  },
  reports: {
    label: "Reports",
    pages: [
      { label: "Report", href: `${BASE}/reports` },
      { label: "Analytics", href: `${BASE}/analytics` },
    ],
  },
} satisfies Record<string, Section>;

const pathOf = (href: string) => href.split("?")[0]!;

/** Is this page one of the section's? Records belongs to Fleet. */
export const inSection = (s: Section, pathname: string) => s.pages.some((p) => pathname.startsWith(pathOf(p.href)));

function useWhere(): { section?: Section; page?: Page } {
  const pathname = usePathname() ?? "";
  const tab = useSearchParams().get("tab");
  const section = Object.values<Section>(SECTIONS).find((s) => inSection(s, pathname));
  const onRecords = pathname.startsWith(`${BASE}/records`);
  const page = onRecords
    ? (section?.pages.find((p) => p.tab === tab) ?? section?.pages[0])
    : section?.pages.find((p) => pathname.startsWith(pathOf(p.href)));
  return { section, page };
}

export function Count({ badge }: { badge?: Badge }) {
  if (!badge?.count) return null;
  return (
    <span
      className={`grid h-5 min-w-[20px] place-items-center rounded px-1 text-[11px] font-bold ${
        badge.tone === "coral" ? "bg-ops-coralsoft text-ops-coral" : "bg-ops-ambersoft text-ops-amber"
      }`}
    >
      {badge.count}
    </span>
  );
}

export function SectionTabs({ badges }: { badges: Record<BadgeKey, Badge> }) {
  const { section, page } = useWhere();
  const current = useRef<HTMLAnchorElement>(null);
  // on a phone the row scrolls: keep the current tab in view
  useEffect(() => {
    current.current?.scrollIntoView({ block: "nearest", inline: "nearest" }); // Chrome returns a promise: don't pass it on
  }, [page]);
  if (!section) return null;
  return (
    <nav aria-label={section.label} className="flex h-11 shrink-0 gap-1 overflow-x-auto overflow-y-hidden border-b border-ops-line bg-ops-panel px-2 sm:px-4">
      {section.pages.map((p) => {
        const on = p === page;
        return (
          <Link
            key={p.href}
            ref={on ? current : undefined}
            href={p.href}
            aria-current={on ? "page" : undefined}
            className={`flex items-center gap-1.5 whitespace-nowrap border-b-2 px-3 text-[13.5px] font-semibold transition-colors ${
              on ? "border-ops-blue text-ops-ink" : "border-transparent text-ops-muted hover:text-ops-ink"
            }`}
          >
            {p.label}
            <Count badge={p.badge && badges[p.badge]} />
          </Link>
        );
      })}
    </nav>
  );
}

const ALONE: Record<string, string> = { alerts: "Alerts", team: "Team" };

export function Breadcrumb() {
  const { section, page } = useWhere();
  const pathname = usePathname() ?? "";
  return (
    <nav aria-label="Breadcrumb" className="hidden min-w-0 items-center gap-2 text-[13px] md:flex">
      <span className="text-ops-muted">{section?.label ?? "Operations"}</span>
      <span className="text-ops-faint" aria-hidden>›</span>
      <span className="truncate font-semibold text-ops-ink">{page?.label ?? ALONE[pathname.split("/")[2] ?? ""] ?? "Overview"}</span>
    </nav>
  );
}
