"use client";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { CutEngineSheet, EngineControl } from "@/components/EngineControl";
import FleetMap from "@/components/FleetMap";
import { useOpsTheme } from "@/lib/ops/theme";
import { StatusFilter, VehicleDetail, VehicleList, VehicleSheet } from "@/components/fleet";
import type { VehicleStatus } from "@/lib/api";
import { useFleetRecords } from "@/lib/ops/fleetRecords";
import { POLL_MS, useFleetTrails, useLiveFleet, useNow } from "@/lib/ops/useOps";
import { useTrails } from "@/lib/useTrails";

function LiveFleet() {
  const mapTheme = useOpsTheme();
  const params = useSearchParams();
  const now = useNow();
  const live = useLiveFleet();
  const rec = useFleetRecords();
  const [selectedId, setSelectedId] = useState<string | null>(params?.get("v") ?? null);
  const [follow, setFollow] = useState(false);
  const [cutId, setCutId] = useState<string | null>(null); // whose engine is about to be cut off
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Set<VehicleStatus>>(new Set());

  // a vehicle picked in the top search bar while this page is open
  const fromSearch = params?.get("v") ?? null;
  useEffect(() => {
    if (fromSearch) setSelectedId(fromSearch);
  }, [fromSearch]);

  const vehicles = useMemo(() => live.data ?? [], [live.data]);
  const trails = useTrails(live.data, undefined, useFleetTrails().data);
  const isDemo = vehicles.some((x) => x.is_demo);
  const selected = vehicles.find((v) => v.vehicle_id === selectedId) ?? null;
  const driver = selected ? rec.driverByVehicle.get(selected.vehicle_id)?.full_name ?? null : undefined;

  const engine = selected && <EngineControl key={selected.vehicle_id} v={selected} now={now} onCut={() => setCutId(selected.vehicle_id)} />;
  const toCut = vehicles.find((v) => v.vehicle_id === cutId);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return vehicles.filter(
      (v) =>
        (filter.size === 0 || filter.has(v.status)) &&
        (!q || v.registration.toLowerCase().includes(q) || (v.name ?? "").toLowerCase().includes(q)),
    );
  }, [vehicles, query, filter]);
  const visible = useMemo(() => (filter.size || query ? new Set(shown.map((v) => v.vehicle_id)) : undefined), [shown, filter, query]);
  const noPosition = vehicles.filter((v) => v.lat === null || v.lon === null).length;

  function select(id: string | null) {
    setSelectedId(id);
    if (!id) setFollow(false);
  }

  return (
    <div className="flex h-[calc(100dvh-6.25rem)] flex-col">
      {isDemo && (
        <div role="status" className="shrink-0 border-b border-ops-amber/25 bg-ops-ambersoft px-4 py-1.5 text-[12px] text-ops-ink2">
          <strong className="font-semibold text-ops-amber">Demo fleet.</strong>
          <span className="hidden sm:inline"> Positions are simulated around Harare. Nothing here comes from a real GPS device.</span>
          <span className="sm:hidden"> Simulated positions, not real GPS.</span>
        </div>
      )}
      <div className="flex min-h-0 flex-1 flex-col-reverse lg:flex-row">
        <aside className="flex min-h-0 flex-1 flex-col border-ops-line bg-ops-panel lg:w-80 lg:flex-none lg:border-r">
          {selected && (
            <div className="lg:hidden">
              <VehicleSheet v={selected} now={now} follow={follow} onFollow={setFollow} onClose={() => select(null)} driver={driver} engine={engine} />
            </div>
          )}
          <div className={`space-y-3 border-b border-ops-line p-4 ${selected ? "hidden lg:block" : ""}`}>
            <div className="flex items-baseline justify-between">
              <h1 className="text-[14px] font-semibold text-ops-ink">Vehicles</h1>
              <span className="tnum font-mono text-[12px] text-ops-muted">
                {shown.length}/{vehicles.length}
              </span>
            </div>
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Registration or name"
              aria-label="Filter vehicles"
              className="h-9 w-full rounded-md border border-ops-line bg-ops-panel px-3 text-[13.5px] placeholder:text-ops-faint"
            />
            <StatusFilter
              vehicles={vehicles}
              active={filter}
              onToggle={(s) =>
                setFilter((prev) => {
                  const n = new Set(prev);
                  if (n.has(s)) n.delete(s);
                  else n.add(s);
                  return n;
                })
              }
            />
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto">
            <VehicleList vehicles={shown} selectedId={selectedId} onSelect={select} now={now} />
          </div>
          {noPosition > 0 && (
            <p className="border-t border-ops-line px-4 py-2 text-[11.5px] text-ops-faint">
              {noPosition} vehicle{noPosition > 1 ? "s have" : " has"} no reported position and {noPosition > 1 ? "are" : "is"} not on the map.
            </p>
          )}
        </aside>
        <section aria-label="Map" className="relative h-[42dvh] shrink-0 lg:h-auto lg:flex-1">
          <FleetMap
            key={mapTheme}
            theme={mapTheme}
            accent={mapTheme === "dark" ? "#7fa1ff" : undefined}
            className="h-full w-full"
            vehicles={vehicles}
            trails={trails}
            selectedId={selectedId}
            onSelect={select}
            follow={follow}
            glideMs={POLL_MS}
            visible={visible}
          />
          {selected && (
            <div className="absolute right-3 top-3 z-10 hidden lg:block">
              <VehicleDetail v={selected} now={now} follow={follow} onFollow={setFollow} onClose={() => select(null)} driver={driver} engine={engine} />
            </div>
          )}
        </section>
      </div>
      {toCut && (
        <CutEngineSheet key={toCut.vehicle_id} v={toCut} now={now} driver={rec.driverByVehicle.get(toCut.vehicle_id)?.full_name} onClose={() => setCutId(null)} />
      )}
    </div>
  );
}

export default function LivePage() {
  return (
    <Suspense>
      <LiveFleet />
    </Suspense>
  );
}
