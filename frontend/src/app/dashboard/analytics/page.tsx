"use client";
import Link from "next/link";
import { useMemo, type ReactNode } from "react";
import { LineChart, C } from "@/components/ops/charts";
import { BarRow, Empty, PageHeader, Panel, fmtDay, fmtNum } from "@/components/ops/ui";
import { spendLines, useFleetRecords } from "@/lib/ops/fleetRecords";
import { deliveryRate, onTimeRate, startOfDay, tripKm } from "@/lib/ops/trips";
import { money, useOrgCurrency, useTrips, type TripRec } from "@/lib/records";

const DAY = 86_400_000;
const WEEKS = 12;
const ON_TIME_TARGET = 92;
const DELIVERY_TARGET = 98;
const USE_TARGET = 75;

type Week = { start: Date; end: Date; label: string };

function lastWeeks(n: number): Week[] {
  const today = startOfDay();
  const monday = new Date(today.getTime() - ((today.getDay() + 6) % 7) * DAY);
  return Array.from({ length: n }, (_, i) => {
    const start = new Date(monday.getTime() - (n - 1 - i) * 7 * DAY);
    return { start, end: new Date(start.getTime() + 7 * DAY), label: fmtDay(start) };
  });
}

/** Trips that finished (arrived) within [start, end). */
const finishedIn = (trips: TripRec[], start: Date, end: Date) =>
  trips.filter((t) => t.status === "completed" && t.actual_arrival && new Date(t.actual_arrival) >= start && new Date(t.actual_arrival) < end);

export default function AnalyticsPage() {
  const trips = useTrips();
  const rec = useFleetRecords();
  const currency = useOrgCurrency();
  const all = useMemo(() => trips.data ?? [], [trips.data]);
  const weeks = useMemo(() => lastWeeks(WEEKS), []);
  const fleetSize = rec.vehicles.length;

  const rows = useMemo(() => {
    const spend = spendLines(rec).filter((l) => l.currency === currency);
    return weeks.map((w) => {
      const done = finishedIn(all, w.start, w.end);
      const ot = onTimeRate(done);
      const dr = deliveryRate(done);
      const km = done.reduce((s, t) => s + tripKm(t), 0);
      // vehicle-days with at least one trip, out of every vehicle on every day of the week (so far)
      const days = Math.max(1, Math.min(7, Math.ceil((Date.now() - w.start.getTime()) / DAY)));
      const used = new Set(
        all
          .filter((t) => t.actual_departure && new Date(t.actual_departure) >= w.start && new Date(t.actual_departure) < w.end)
          .map((t) => `${t.vehicle_id}:${new Date(t.actual_departure!).toDateString()}`),
      ).size;
      const cost = spend.filter((l) => l.date >= w.start && l.date < w.end).reduce((s, l) => s + l.amount, 0);
      return {
        ...w,
        trips: done.length,
        onTime: ot.pct,
        delivery: dr.pct,
        km,
        use: fleetSize ? Math.round((used / (fleetSize * days)) * 1000) / 10 : 0,
        cost,
        costPerKm: km > 0 && cost > 0 ? cost / km : null,
      };
    });
  }, [all, weeks, rec, currency, fleetSize]);

  const series = (pick: (r: (typeof rows)[number]) => number | null) => {
    const pts = rows.filter((r) => pick(r) != null);
    return { labels: pts.map((r) => r.label), values: pts.map((r) => pick(r)!) };
  };
  const onTime = series((r) => r.onTime);
  const delivery = series((r) => r.delivery);
  const use = series((r) => (r.trips || r.use ? r.use : null));
  const cpk = series((r) => r.costPerKm);
  const lastOf = (s: { values: number[] }) => s.values[s.values.length - 1];

  // last 30 days, per driver and per vehicle
  const since = new Date(Date.now() - 30 * DAY);
  const recent = finishedIn(all, since, new Date(Date.now() + DAY));
  const byDriver = [...new Set(recent.filter((t) => t.driver_id).map((t) => t.driver_id!))]
    .map((id) => {
      const mine = recent.filter((t) => t.driver_id === id);
      const r = onTimeRate(mine);
      return { id, name: mine[0]!.driver_name ?? "Driver", trips: mine.length, pct: r.pct ?? 0, onTime: r.onTime };
    })
    .sort((a, b) => b.pct - a.pct || b.trips - a.trips);
  const byVehicle = [...new Set(recent.map((t) => t.vehicle_id))]
    .map((id) => {
      const mine = recent.filter((t) => t.vehicle_id === id);
      return { id, reg: mine[0]!.registration ?? "?", km: mine.reduce((s, t) => s + tripKm(t), 0), trips: mine.length };
    })
    .sort((a, b) => b.km - a.km);

  const nothing = !trips.isLoading && all.filter((t) => t.status === "completed").length === 0;

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Reports / Analytics"
        title={`Trends over ${WEEKS} weeks`}
        sub={`Weekly, Monday to Sunday, from ${fmtDay(weeks[0]!.start)}. Worked out from recorded trips and costs; the latest week is still running. Dashed lines are targets; weeks with nothing to measure are left out.`}
      />

      {nothing && (
        <Panel>
          <Empty>
            No finished trips yet. Trends appear once trips are recorded on the{" "}
            <Link href="/dashboard/routes" className="font-semibold text-ops-blue hover:underline">
              Trips
            </Link>{" "}
            page or in the{" "}
            <Link href="/dashboard/records?tab=trips" className="font-semibold text-ops-blue hover:underline">
              trip records
            </Link>
            .
          </Empty>
        </Panel>
      )}

      <div className="grid gap-5 xl:grid-cols-2">
        <Trend
          eyebrow="Service"
          title={onTime.values.length ? `On-time arrivals ${lastOf(onTime)}% in the latest week` : "On-time arrivals"}
          empty="Needs finished trips in at least two weeks."
          s={onTime}
          color={C.blue}
          name="On time"
          target={ON_TIME_TARGET}
          fmt={(v) => `${v.toFixed(0)}%`}
          yMax={100}
        />
        <Trend
          eyebrow="Deliveries"
          title={delivery.values.length ? `Delivery success ${lastOf(delivery)}%` : "Delivery success"}
          empty="Needs trips with delivered or failed drops recorded in at least two weeks."
          s={delivery}
          color={C.green}
          name="Delivered"
          target={DELIVERY_TARGET}
          fmt={(v) => `${v.toFixed(0)}%`}
          yMax={100}
        />
        <Trend
          eyebrow="Asset use"
          title={use.values.length ? `Vehicles in use ${lastOf(use)}% of days` : "Vehicles in use"}
          sub={`Share of vehicle-days with at least one trip, across ${fleetSize} vehicles.`}
          empty="Needs trips in at least two weeks."
          s={use}
          color={C.blue}
          name="In use"
          target={USE_TARGET}
          fmt={(v) => `${v.toFixed(0)}%`}
          yMin={0}
          yMax={100}
        />
        <Trend
          eyebrow="Cost"
          title={cpk.values.length ? `${money(lastOf(cpk)!, currency)} per km` : "Cost per km"}
          sub={`Refuels, maintenance and expenses in ${currency}, over the distance of finished trips that week.`}
          empty="Needs costs and finished trips in the same week, in at least two weeks."
          s={cpk}
          color={C.amber}
          name="Cost per km"
          fmt={(v) => v.toFixed(2)}
          yMin={0}
        />
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel eyebrow="Drivers, last 30 days" title="On-time arrivals by driver" sub={`Target ${ON_TIME_TARGET}%. Trips without a driver are left out.`}>
          {byDriver.length === 0 ? (
            <Empty>No finished trips with a driver in the last 30 days.</Empty>
          ) : (
            <div className="space-y-3">
              {byDriver.map((d) => (
                <BarRow
                  key={d.id}
                  label={d.name}
                  sub={`${d.onTime} of ${d.trips} trip${d.trips === 1 ? "" : "s"} on time`}
                  value={d.pct}
                  max={100}
                  refValue={ON_TIME_TARGET}
                  valueText={`${d.pct}%`}
                  tone={d.pct >= ON_TIME_TARGET ? "good" : d.pct >= ON_TIME_TARGET - 7 ? "watch" : "bad"}
                />
              ))}
            </div>
          )}
        </Panel>
        <Panel eyebrow="Vehicles, last 30 days" title="Distance on finished trips" sub="Odometer difference where both readings were taken, otherwise the planned distance.">
          {byVehicle.length === 0 ? (
            <Empty>No finished trips in the last 30 days.</Empty>
          ) : (
            <div className="space-y-3">
              {byVehicle.map((v) => (
                <BarRow
                  key={v.id}
                  label={<span className="tnum">{v.reg}</span>}
                  sub={`${v.trips} trip${v.trips === 1 ? "" : "s"}`}
                  value={v.km}
                  max={byVehicle[0]!.km || 1}
                  valueText={`${fmtNum(v.km)} km`}
                />
              ))}
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
}

function Trend({
  eyebrow,
  title,
  sub,
  empty,
  s,
  color,
  name,
  target,
  fmt,
  yMin,
  yMax,
}: {
  eyebrow: string;
  title: string;
  sub?: ReactNode;
  empty: string;
  s: { labels: string[]; values: number[] };
  color: string;
  name: string;
  target?: number;
  fmt: (v: number) => string;
  yMin?: number;
  yMax?: number;
}) {
  const lo = yMin ?? (target != null ? Math.max(0, Math.floor((Math.min(target, ...s.values) - 10) / 10) * 10) : undefined);
  return (
    <Panel eyebrow={eyebrow} title={title} sub={sub}>
      {s.values.length < 2 ? (
        <Empty>{empty}</Empty>
      ) : (
        <LineChart
          ariaLabel={`${name} per week (labelled by the Monday it starts)${target != null ? `, with the ${fmt(target)} target` : ""}`}
          labels={s.labels}
          series={[{ name, color, values: s.values }]}
          target={target != null ? { value: target, label: `Target ${fmt(target)}` } : undefined}
          format={fmt}
          yMin={lo}
          yMax={yMax}
        />
      )}
    </Panel>
  );
}
