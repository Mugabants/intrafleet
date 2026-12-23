"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { BarChart, C } from "@/components/ops/charts";
import { IconDownload, IconReport } from "@/components/ops/icons";
import { BarRow, Button, Empty, PageHeader, Panel, Pill, Segmented, Table, Td, fmtDate } from "@/components/ops/ui";
import type { Kpi } from "@/lib/ops/demoOps";
import { STATUS_TEXT, attainment, fmtValue, kpiStatus, reading, targetText } from "@/lib/ops/kpi";
import { fleetExceptions, fleetKpis, spendByCurrency, spendLines, startOfMonth, useFleetRecords } from "@/lib/ops/fleetRecords";
import { useLiveFleet } from "@/lib/ops/useOps";
import { money, todayIso, useOrgCurrency } from "@/lib/records";

const SEVERITIES = ["All", "Urgent", "Watch"] as const;
type Sev = (typeof SEVERITIES)[number];
const PERIODS = ["This month", "Last month", "Last 90 days"] as const;
type Period = (typeof PERIODS)[number];
const MONTHS = 6;

function csvCell(v: string) {
  return /[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v;
}

function download(name: string, rows: string[][]) {
  // the leading mark tells Excel the file is UTF-8; without it ≥ and · come out garbled
  const blob = new Blob(["\ufeff" + rows.map((r) => r.map(csvCell).join(",")).join("\n")], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  URL.revokeObjectURL(a.href);
}

export default function ReportsPage() {
  const rec = useFleetRecords();
  const live = useLiveFleet();
  const orgCurrency = useOrgCurrency();
  const [sev, setSev] = useState<Sev>("All");
  const [period, setPeriod] = useState<Period>("This month");
  const today = new Date();

  const k = fleetKpis(rec);
  const readings: { group: string; k: Kpi }[] = [
    { group: "Maintenance", k: k.availability },
    { group: "Maintenance", k: k.onSchedule },
    { group: "Drivers", k: k.licences },
    { group: "Drivers", k: k.assigned },
    { group: "Compliance", k: k.documents },
    { group: "Fuel", k: k.fuel },
  ];

  const exceptions = useMemo(() => fleetExceptions(rec, live.data ?? []), [rec, live.data]);
  const urgent = exceptions.filter((e) => e.severity === "High");
  const shown = exceptions.filter((e) => sev === "All" || (sev === "Urgent") === (e.severity === "High"));

  const lines = useMemo(() => spendLines(rec), [rec]);
  const [from, to] =
    period === "This month"
      ? [startOfMonth(today), null]
      : period === "Last month"
        ? [startOfMonth(today, 1), startOfMonth(today)]
        : [new Date(today.getFullYear(), today.getMonth(), today.getDate() - 89), null];
  const inPeriod = lines.filter((l) => l.date >= from && (!to || l.date < to));
  const spend = spendByCurrency(inPeriod);

  // monthly totals in the organisation's currency; other currencies are never converted
  const monthly = Array.from({ length: MONTHS }, (_, i) => {
    const start = startOfMonth(today, MONTHS - 1 - i);
    const end = startOfMonth(today, MONTHS - 2 - i);
    const total = lines.filter((l) => l.currency === orgCurrency && l.date >= start && l.date < end).reduce((s, l) => s + l.amount, 0);
    return { label: start.toLocaleDateString("en-GB", { month: "short" }), total };
  });
  const otherCurrencies = [...new Set(lines.map((l) => l.currency))].filter((c) => c !== orgCurrency);

  const stamp = todayIso();
  const exportCsv = () =>
    download(`intrafleet-report-${stamp}.csv`, [
      ["Area", "Metric", "Actual", "Target", "Reading", "Status", "Note"],
      ...readings.map(({ group, k }) => {
        const r = reading(k);
        return [group, k.label, fmtValue(k, k.actual), targetText(k), `${r.value}${r.suffix}`, STATUS_TEXT[kpiStatus(k)], k.note ?? ""];
      }),
      [],
      [`Spend, ${period.toLowerCase()}`, "Category", "Amount", "Currency"],
      ...spend.flatMap((c) => c.categories.map((x) => ["", x.category, x.amount.toFixed(2), c.currency])),
      [],
      ["Needs attention", "Item", "Vehicle or driver", "Detail"],
      ...exceptions.map((e) => [e.severity === "High" ? "Urgent" : "Watch", e.kind, e.subject, e.detail]),
    ]);

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Reporting"
        title="Operations report"
        sub={`${fmtDate(today)}. Worked out from the vehicles, drivers, refuels, maintenance and expenses your team records.`}
        actions={
          <>
            <Button icon={<IconReport size={16} />} onClick={() => window.print()}>
              Print
            </Button>
            <Button variant="primary" icon={<IconDownload size={16} />} onClick={exportCsv}>
              Export CSV
            </Button>
          </>
        }
      />

      <Panel eyebrow="Performance readings" title="Actual against target" flush>
        <Table head={["Area", "Metric", "Actual", "Target", "Reading", "Status"]} minWidth={720}>
          {readings.map(({ group, k }) => {
            const r = reading(k);
            const s = kpiStatus(k);
            return (
              <tr key={k.id}>
                <Td className="text-ops-muted">{group}</Td>
                <Td wrap>
                  <span className="block font-semibold text-ops-ink">{k.label}</span>
                  {k.note && <span className="block text-[12px] text-ops-muted">{k.note}</span>}
                </Td>
                <Td mono>{fmtValue(k, k.actual)}</Td>
                <Td mono>{targetText(k)}</Td>
                <Td>
                  <span className="tnum font-semibold text-ops-ink">
                    {r.value}
                    {r.suffix === "%" ? "%" : <span className="ml-1 text-[12px] font-medium text-ops-muted">{r.suffix}</span>}
                  </span>
                </Td>
                <Td className="relative">
                  <Pill tone={s}>{STATUS_TEXT[s]}</Pill>
                  <span className="sr-only">, {Math.round(attainment(k) * 100)}% of target</span>
                </Td>
              </tr>
            );
          })}
        </Table>
      </Panel>

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel
          eyebrow={`Spend per month, ${orgCurrency}`}
          title={`${money(monthly.reduce((s, m) => s + m.total, 0), orgCurrency)} over ${MONTHS} months`}
          sub={otherCurrencies.length ? `Costs in ${otherCurrencies.join(", ")} are listed in the breakdown, not converted.` : "Refuels, maintenance and expenses together."}
        >
          {monthly.every((m) => m.total === 0) ? (
            <Empty>No costs recorded in {orgCurrency} yet.</Empty>
          ) : (
            <BarChart
              ariaLabel={`Total spend in ${orgCurrency} for each of the last ${MONTHS} months`}
              labels={monthly.map((m) => m.label)}
              values={monthly.map((m) => Math.round(m.total))}
              color={C.blue}
              format={(v) => (v >= 1000 ? `${(v / 1000).toLocaleString("en-US", { maximumFractionDigits: 1 })}k` : v.toLocaleString("en-US"))}
            />
          )}
        </Panel>

        <Panel
          id="spend"
          eyebrow="Spend breakdown"
          title={spend.length ? spend.map((c) => money(c.total, c.currency)).join(" · ") : "Nothing recorded"}
          sub="By category. Each currency is kept separate."
          actions={<Segmented label="Period" value={period} options={PERIODS} onChange={setPeriod} />}
        >
          {spend.length === 0 ? (
            <Empty>No costs recorded for {period.toLowerCase()}.</Empty>
          ) : (
            <div className="space-y-5">
              {spend.map((c) => (
                <div key={c.currency} className="space-y-3.5">
                  {spend.length > 1 && <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ops-faint">{c.currency}</p>}
                  {c.categories.map((x) => (
                    <BarRow
                      key={x.category}
                      label={x.category}
                      value={x.amount}
                      max={c.categories[0]!.amount * 1.08}
                      valueText={`${money(x.amount, c.currency)} · ${Math.round((x.amount / c.total) * 100)}%`}
                      tone="info"
                    />
                  ))}
                </div>
              ))}
            </div>
          )}
        </Panel>
      </div>

      <Panel
        id="exceptions"
        eyebrow="Needs attention"
        title={`${urgent.length} urgent · ${exceptions.length - urgent.length} to watch`}
        sub="Urgent: overdue services, expired licences or insurance, trackers silent for over an hour. Watch: things due within 30 days, vehicles in the workshop, missing dates."
        actions={<Segmented label="Severity" value={sev} options={SEVERITIES} onChange={setSev} />}
        flush
      >
        {shown.length === 0 ? (
          <Empty>{rec.loading ? "Checking records…" : "Nothing in this list."}</Empty>
        ) : (
          <Table head={["Severity", "Item", "Vehicle or driver", "Detail", ""]} minWidth={760}>
            {shown.map((e) => (
              <tr key={e.id}>
                <Td>
                  <Pill tone={e.severity === "High" ? "bad" : "watch"}>{e.severity === "High" ? "Urgent" : "Watch"}</Pill>
                </Td>
                <Td className="font-semibold text-ops-ink">{e.kind}</Td>
                <Td>{e.subject}</Td>
                <Td wrap className="text-ops-ink2">{e.detail}</Td>
                <Td className="text-right">
                  <Link href={e.href} className="text-[12.5px] font-semibold text-ops-blue hover:text-ops-blue2">
                    Open
                  </Link>
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Panel>
    </div>
  );
}
