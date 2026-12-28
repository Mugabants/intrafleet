"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, type ReactNode } from "react";
import DriversTab from "@/components/records/DriversTab";
import ExpensesTab from "@/components/records/ExpensesTab";
import FuelTab from "@/components/records/FuelTab";
import MaintenanceTab from "@/components/records/MaintenanceTab";
import TripsTab from "@/components/records/TripsTab";
import VehiclesTab from "@/components/records/VehiclesTab";
import ZonesTab from "@/components/records/ZonesTab";
import { PageHeader, Pill } from "@/components/ops/ui";
import { useCanEdit, useMe } from "@/lib/records";

type Tab = { id: string; label: string; body: () => ReactNode; sub: string; summary?: string };
/** What the team enters, one page per subject. The tabs above come from components/ops/sections.tsx; `summary` is the
 *  page that works these records out into figures. */
const TABS: [Tab, ...Tab[]] = [
  { id: "vehicles", label: "Vehicles", body: VehiclesTab, sub: "Every vehicle, with its driver, tracker and documents." },
  { id: "zones", label: "Zones", body: ZonesTab, sub: "Areas you draw on the map, to get an alert when a vehicle leaves one or comes back." },
  { id: "drivers", label: "Driver records", body: DriversTab, sub: "Add drivers, their licences, and who drives which vehicle.", summary: "/dashboard/drivers" },
  { id: "trips", label: "Trip records", body: TripsTab, sub: "Every trip, planned and finished.", summary: "/dashboard/routes" },
  { id: "fuel", label: "Fuel records", body: FuelTab, sub: "Every refuel your team has entered.", summary: "/dashboard/fuel" },
  { id: "maintenance", label: "Maintenance records", body: MaintenanceTab, sub: "Every service and repair your team has entered.", summary: "/dashboard/maintenance" },
  { id: "expenses", label: "Expenses", body: ExpensesTab, sub: "Running costs other than fuel and maintenance." },
];

function Records() {
  const params = useSearchParams();
  const me = useMe();
  const canEdit = useCanEdit();
  const active = TABS.find((t) => t.id === params.get("tab")) ?? TABS[0];
  const Body = active.body;

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow={`Fleet / ${active.label}`}
        title={active.label}
        sub={active.sub}
        actions={
          <>
            {me.data && !canEdit && <Pill tone="neutral">View only</Pill>}
            {active.summary && (
              <Link href={active.summary} className="inline-flex min-h-[36px] items-center rounded-md border border-ops-line bg-ops-panel px-3 text-[13px] font-semibold text-ops-ink hover:bg-ops-canvas">
                Back to summary
              </Link>
            )}
          </>
        }
      />
      <Body />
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
