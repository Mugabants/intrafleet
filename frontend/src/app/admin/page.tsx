"use client";
import { useState } from "react";
import AdminsTab from "@/components/admin/AdminsTab";
import ClientsTab from "@/components/admin/ClientsTab";
import TrackersTab from "@/components/admin/TrackersTab";

const TABS = [
  { key: "clients", label: "Clients", Body: ClientsTab },
  { key: "trackers", label: "Trackers", Body: TrackersTab },
  { key: "admins", label: "Admins", Body: AdminsTab },
] as const;

export default function AdminPage() {
  const [tab, setTab] = useState<(typeof TABS)[number]["key"]>("clients");
  const Body = TABS.find((t) => t.key === tab)!.Body;
  return (
    <div className="space-y-5 p-4 sm:p-6">
      <div role="tablist" aria-label="Admin sections" className="flex gap-1 border-b border-ops-line">
        {TABS.map((t) => (
          <button
            key={t.key}
            role="tab"
            type="button"
            aria-selected={tab === t.key}
            onClick={() => setTab(t.key)}
            className={`-mb-px min-h-[40px] border-b-2 px-3 text-[13.5px] font-semibold ${
              tab === t.key ? "border-ops-blue text-ops-ink" : "border-transparent text-ops-muted hover:text-ops-ink"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>
      <Body />
    </div>
  );
}
