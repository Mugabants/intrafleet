"use client";
import Link from "next/link";
import type { LiveVehicle, VehicleStatus } from "@/lib/api";
import { STATUS_COLOR, STATUS_LABEL, UNAVAILABLE, ago, compass, kmh } from "@/lib/format";

/** Road name if known, else Traccar's address, else Unavailable. */
export function roadText(v: LiveVehicle): string {
  return v.road ?? v.address ?? UNAVAILABLE;
}

/** Standing vehicles keep the road they last drove on, which may not be the one nearest to where they stand. */
export const onRoadNow = (v: LiveVehicle) => v.status === "moving" || v.status === "idling";

export function StatusDot({ status, className = "" }: { status: VehicleStatus; className?: string }) {
  return (
    <span
      aria-hidden
      className={`inline-block h-2 w-2 shrink-0 rounded-full ${className}`}
      style={{ background: STATUS_COLOR[status] }}
    />
  );
}

/** A parked tracker reports about once an hour, so silence in between is normal. */
function deviceLabel(v: LiveVehicle) {
  if (v.connectivity === "online") return "Online";
  if (v.status === "parked") return "Parked, reports hourly";
  return v.connectivity === "offline" || v.status === "offline" ? "Offline" : "Unknown";
}

export const FILTERABLE: VehicleStatus[] = ["moving", "idling", "parked", "offline"];

export function StatusFilter({
  vehicles,
  active,
  onToggle,
}: {
  vehicles: LiveVehicle[];
  active: Set<VehicleStatus>;
  onToggle: (s: VehicleStatus) => void;
}) {
  return (
    <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by status">
      {FILTERABLE.map((s) => {
        const n = vehicles.filter((v) => v.status === s).length;
        const on = active.size === 0 || active.has(s);
        return (
          <button
            key={s}
            type="button"
            aria-pressed={active.has(s)}
            onClick={() => onToggle(s)}
            className={`flex items-center gap-1.5 rounded border px-1.5 py-1 text-[11px] transition-colors ${
              active.has(s) ? "border-ops-blue/40 bg-ops-bluesoft text-ops-blue" : "border-ops-line text-ops-muted hover:text-ops-ink"
            } ${on ? "" : "opacity-50"}`}
          >
            <StatusDot status={s} />
            {STATUS_LABEL[s]}
            <span className="font-mono text-ops-faint">{n}</span>
          </button>
        );
      })}
    </div>
  );
}

export function VehicleList({
  vehicles,
  selectedId,
  onSelect,
  now,
}: {
  vehicles: LiveVehicle[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  now: number;
}) {
  if (!vehicles.length) return <p className="px-4 py-6 text-sm text-ops-muted">No vehicles match.</p>;
  return (
    <ul className="divide-y divide-ops-soft">
      {vehicles.map((v) => {
        const sel = v.vehicle_id === selectedId;
        return (
          <li key={v.vehicle_id}>
            <button
              type="button"
              onClick={() => onSelect(v.vehicle_id)}
              aria-current={sel}
              className={`grid w-full grid-cols-[auto_1fr_auto] items-center gap-x-3 px-4 py-2.5 text-left transition-colors ${
                sel ? "bg-ops-bluesoft/60 shadow-[inset_3px_0_0_rgb(var(--ops-blue))]" : "hover:bg-ops-canvas"
              }`}
            >
              <StatusDot status={v.status} />
              <span className="min-w-0">
                <span className="block font-mono text-[13px] text-ops-ink">{v.registration}</span>
                <span className="block truncate text-xs text-ops-muted">{v.name ?? "—"}</span>
              </span>
              <span className="text-right">
                <span className="block font-mono text-xs text-ops-ink">
                  {v.status === "moving" ? kmh(v.speed_kmh) : STATUS_LABEL[v.status]}
                </span>
                <span className="block text-[11px] text-ops-faint">{ago(v.last_device_update, now)}</span>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function Row({ k, v, mono = true }: { k: string; v: React.ReactNode; mono?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-1.5">
      <dt className="text-xs text-ops-muted">{k}</dt>
      <dd className={`text-right text-[13px] ${mono ? "font-mono" : ""}`}>{v}</dd>
    </div>
  );
}

export function VehicleDetail({
  v,
  now,
  follow,
  onFollow,
  onClose,
  driver,
  engine,
}: {
  driver?: string | null;
  /** the engine's state and cut-off button (EngineControl) */
  engine?: React.ReactNode;
  v: LiveVehicle;
  now: number;
  follow: boolean;
  onFollow: (f: boolean) => void;
  onClose: () => void;
}) {
  return (
    <section aria-label={`Vehicle ${v.registration}`} className="w-72 rounded-md border border-ops-line bg-ops-panel/95 shadow-float backdrop-blur">
      <header className="flex items-start justify-between border-b border-ops-line px-4 py-3">
        <div className="min-w-0">
          <p className="font-mono text-base">{v.registration}</p>
          <p className="text-xs text-ops-muted">{v.name ?? "Unnamed vehicle"}</p>
        </div>
        <button type="button" onClick={onClose} className="-mr-1 px-1 text-lg leading-none text-ops-muted hover:text-ops-ink" aria-label="Close">
          ×
        </button>
      </header>
      <dl className="divide-y divide-ops-soft px-4 py-1">
        <Row
          k="Status"
          mono={false}
          v={
            <span className="inline-flex items-center gap-1.5">
              <StatusDot status={v.status} />
              {STATUS_LABEL[v.status]}
            </span>
          }
        />
        <Row k={v.road ? (onRoadNow(v) ? "Road" : "Last road") : v.address ? "Address" : "Road"} mono={false} v={<span className="block max-w-[11rem] break-words">{roadText(v)}</span>} />
        {v.area && <Row k="Area" mono={false} v={<span className="block max-w-[11rem] break-words">{v.area}</span>} />}
        {driver !== undefined && <Row k="Driver" mono={false} v={driver ?? "Unassigned"} />}
        <Row k="Speed" v={v.speed_kmh === null ? UNAVAILABLE : kmh(v.speed_kmh)} />
        <Row k="Heading" v={compass(v.course)} />
        <Row k="Ignition" mono={false} v={v.ignition === null ? "Not reported" : v.ignition ? "On" : "Off"} />
        <Row k="Device" mono={false} v={deviceLabel(v)} />
        {v.battery_level !== null && <Row k="Battery" v={`${v.battery_level.toFixed(0)}%`} />}
        <Row k="Position" v={v.lat !== null && v.lon !== null ? `${v.lat.toFixed(5)}, ${v.lon.toFixed(5)}` : UNAVAILABLE} />
        <Row k="Last report" mono={false} v={ago(v.last_device_update, now)} />
      </dl>
      <footer className="border-t border-ops-line px-4 py-3">
        <label className="flex cursor-pointer items-center justify-between text-xs text-ops-muted">
          Keep centred on this vehicle
          <input
            type="checkbox"
            checked={follow}
            onChange={(e) => onFollow(e.target.checked)}
            className="h-4 w-4 accent-ops-blue"
          />
        </label>
        <Link href={`/dashboard/replay?v=${v.vehicle_id}`} className="mt-3 flex min-h-[34px] items-center justify-center rounded-md border border-ops-line text-[12.5px] font-semibold text-ops-ink hover:bg-ops-canvas">
          Replay last drive
        </Link>
        {engine && <div className="mt-3 border-t border-ops-soft pt-3 empty:hidden">{engine}</div>}
      </footer>
    </section>
  );
}

/** Phone layout: the selected vehicle as a compact strip docked under the map, so it never covers it. */
export function VehicleSheet({
  v,
  now,
  follow,
  onFollow,
  onClose,
  driver,
  engine,
}: {
  driver?: string | null;
  /** the engine's state and cut-off button (EngineControl) */
  engine?: React.ReactNode;
  v: LiveVehicle;
  now: number;
  follow: boolean;
  onFollow: (f: boolean) => void;
  onClose: () => void;
}) {
  const stat = (k: string, val: React.ReactNode) => (
    <div className="min-w-0">
      <p className="text-[11px] text-ops-muted">{k}</p>
      <p className="truncate font-mono text-[13px]">{val}</p>
    </div>
  );
  return (
    <section aria-label={`Vehicle ${v.registration}`} className="border-b border-ops-line bg-ops-panel px-4 pb-3 pt-2.5 shadow-[inset_0_2px_0_rgb(var(--ops-blue))]">
      <div className="flex items-center gap-3">
        <StatusDot status={v.status} />
        <p className="min-w-0 flex-1 truncate">
          <span className="font-mono text-[15px]">{v.registration}</span>
          <span className="ml-2 text-xs text-ops-muted">{v.name ?? ""}</span>
        </p>
        <button
          type="button"
          aria-pressed={follow}
          onClick={() => onFollow(!follow)}
          className={`rounded border px-2.5 py-1.5 text-xs ${
            follow ? "border-ops-blue bg-ops-blue font-semibold text-ops-onblue" : "border-ops-line text-ops-muted"
          }`}
        >
          {follow ? "Following" : "Follow"}
        </button>
        <button type="button" onClick={onClose} aria-label="Close" className="-mr-2 grid h-9 w-9 place-items-center text-xl leading-none text-ops-muted">
          ×
        </button>
      </div>
      <p className="mt-1 pl-5 text-xs text-ops-muted">
        {v.road ? (
          <>
            {onRoadNow(v) ? "On" : "Last road:"} <span className="text-ops-ink">{v.road}</span>
          </>
        ) : v.address ? (
          <span className="text-ops-ink">{v.address}</span>
        ) : (
          "Road unavailable"
        )}
        {v.area && <span className="block">Area: <span className="text-ops-ink">{v.area}</span></span>}
      </p>
      <div className="mt-2 grid grid-cols-4 gap-3">
        {stat("Status", STATUS_LABEL[v.status])}
        {stat("Speed", v.speed_kmh === null ? "—" : kmh(v.speed_kmh))}
        {stat("Ignition", v.ignition === null ? "N/A" : v.ignition ? "On" : "Off")}
        {stat("Reported", ago(v.last_device_update, now).replace(" ago", ""))}
      </div>
      <details className="mt-2 text-xs text-ops-muted">
        <summary className="cursor-pointer select-none py-1">More details</summary>
        <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          {driver !== undefined && (
            <>
              <dt>Driver</dt>
              <dd className="text-right text-ops-ink">{driver ?? "Unassigned"}</dd>
            </>
          )}
          <dt>Heading</dt>
          <dd className="text-right font-mono text-ops-ink">{compass(v.course)}</dd>
          <dt>Device</dt>
          <dd className="text-right text-ops-ink">{deviceLabel(v)}</dd>
          <dt>Position</dt>
          <dd className="text-right font-mono text-ops-ink">
            {v.lat !== null && v.lon !== null ? `${v.lat.toFixed(5)}, ${v.lon.toFixed(5)}` : UNAVAILABLE}
          </dd>
          {v.battery_level !== null && (
            <>
              <dt>Battery</dt>
              <dd className="text-right font-mono text-ops-ink">{v.battery_level.toFixed(0)}%</dd>
            </>
          )}
        </dl>
      </details>
      <Link href={`/dashboard/replay?v=${v.vehicle_id}`} className="mt-1 inline-flex min-h-[36px] items-center text-[12.5px] font-semibold text-ops-blue">
        Replay last drive
      </Link>
      {engine && <div className="mt-2 border-t border-ops-soft pt-2.5 empty:hidden">{engine}</div>}
    </section>
  );
}
