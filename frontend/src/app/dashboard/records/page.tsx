"use client";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import DriversTab from "@/components/records/DriversTab";
import ExpensesTab from "@/components/records/ExpensesTab";
import FuelTab from "@/components/records/FuelTab";
import MaintenanceTab from "@/components/records/MaintenanceTab";
import TripsTab from "@/components/records/TripsTab";
import VehiclesTab from "@/components/records/VehiclesTab";
import ZonesTab from "@/components/records/ZonesTab";
import { PageHeader, Pill } from "@/components/ops/ui";
import { useCanEdit, useMe } from "@/lib/records";

const TABS = [
  { id: "vehicles", label: "Vehicles", body: VehiclesTab },
  { id: "zones", label: "Zones", body: ZonesTab },
  { id: "drivers", label: "Drivers", body: DriversTab },
  { id: "trips", label: "Trips", body: TripsTab },
  { id: "fuel", label: "Fuel", body: FuelTab },
  { id: "maintenance", label: "Maintenance", body: MaintenanceTab },
  { id: "expenses", label: "Expenses", body: ExpensesTab },
] as const;

function Records() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const me = useMe();
  const canEdit = useCanEdit();
  const active = TABS.find((t) => t.id === params.get("tab")) ?? TABS[0];
  const Body = active.body;

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Records"
        title="Fleet records"
        sub="Vehicles, drivers, refuels, maintenance and running costs your team enters. These are real records, not sample data."
        actions={me.data && !canEdit && <Pill tone="neutral">View only</Pill>}
      />
      <div role="tablist" aria-label="Record type" className="flex gap-1 overflow-x-auto overflow-y-hidden border-b border-ops-line">
        {TABS.map((t) => {
          const on = t.id === active.id;
          return (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={on}
              onClick={() => router.replace(`${pathname}?tab=${t.id}`, { scroll: false })}
              className={`-mb-px min-h-[40px] whitespace-nowrap border-b-2 px-3 text-[13.5px] font-semibold transition-colors ${
                on ? "border-ops-blue text-ops-ink" : "border-transparent text-ops-muted hover:text-ops-ink"
              }`}
            >
              {t.label}
            </button>
          );
        })}
      </div>
      <div role="tabpanel" aria-label={active.label}>
        <Body />
      </div>
    </div>
  );
}

export default function RecordsPage() {
  return (
    <Suspense>
      <Records />
    </Suspense>
  );
}
