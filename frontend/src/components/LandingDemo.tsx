"use client";
import { useEffect, useState } from "react";
import FleetMap from "./FleetMap";
import { StatusDot } from "./fleet";
import type { LiveVehicle } from "@/lib/api";
import { DEMO_ROUTE_ATTRIBUTION, DEMO_ROUTE_SOURCE, simulateLive } from "@/lib/demoFleet";
import { STATUS_LABEL, kmh } from "@/lib/format";
import { useTrails } from "@/lib/useTrails";

const TICK_MS = 1000;

export default function LandingDemo() {
  const [vehicles, setVehicles] = useState<LiveVehicle[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const trails = useTrails(vehicles, 80);

  useEffect(() => {
    setVehicles(simulateLive());
    const t = setInterval(() => setVehicles(simulateLive()), TICK_MS);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="overflow-hidden rounded-md border border-line">
      <div className="grid md:grid-cols-[240px_1fr]">
        <ul className="hidden max-h-[520px] divide-y divide-line overflow-y-auto border-r border-line bg-panel md:block">
          {vehicles.map((v) => (
            <li key={v.vehicle_id}>
              <button
                type="button"
                onClick={() => setSelectedId(v.vehicle_id === selectedId ? null : v.vehicle_id)}
                className={`flex w-full items-center gap-3 px-3 py-2 text-left ${
                  v.vehicle_id === selectedId ? "bg-raised shadow-[inset_2px_0_0_#d3af37]" : "hover:bg-raised/60"
                }`}
              >
                <StatusDot status={v.status} />
                <span className="flex-1 font-mono text-xs">{v.registration}</span>
                <span className="font-mono text-[11px] text-muted">
                  {v.status === "moving" ? kmh(v.speed_kmh) : STATUS_LABEL[v.status]}
                </span>
              </button>
            </li>
          ))}
        </ul>
        <FleetMap
          className="h-[420px] md:h-[520px]"
          vehicles={vehicles}
          trails={trails}
          selectedId={selectedId}
          onSelect={setSelectedId}
          glideMs={TICK_MS}
          scrollZoom={false}
        />
      </div>
      <p className="border-t border-line bg-panel px-3 py-2 text-[11px] text-muted">
        Demo fleet: {vehicles.length} simulated vehicles around Harare, running in your browser. Not real GPS data.
        {DEMO_ROUTE_SOURCE === "osrm" && <span className="text-faint"> {DEMO_ROUTE_ATTRIBUTION}.</span>}
      </p>
    </div>
  );
}
