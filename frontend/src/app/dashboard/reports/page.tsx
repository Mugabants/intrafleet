"use client";
import { useState } from "react";
import { LineChart, C } from "@/components/ops/charts";
import { IconDownload, IconReport } from "@/components/ops/icons";
import { BarRow, Button, PageHeader, Panel, Pill, SampleBadge, Segmented, Table, Td, fmtDate, fmtDay, fmtTime, fmtUsd } from "@/components/ops/ui";
import type { Kpi } from "@/lib/ops/demoOps";
import { STATUS_TEXT, attainment, fmtValue, kpiStatus, reading, targetText } from "@/lib/ops/kpi";
import { useOps } from "@/lib/ops/useOps";

const SEVERITIES = ["All", "High", "Low"] as const;
type Sev = (typeof SEVERITIES)[number];

function csvCell(v: string) {
  return /[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v;
}

export default function ReportsPage() {
  const ops = useOps();
  const [sev, setSev] = useState<Sev>("All");
  const k = ops.kpis;
  const readings: { group: string; k: Kpi }[] = [
    { group: "Operations", k: k.onTime },
    { group: "Operations", k: k.deliverySuccess },
    { group: "Operations", k: k.utilization },
    { group: "Maintenance", k: k.availability },
    { group: "Maintenance", k: k.downtime },
    { group: "Fuel & energy", k: k.idle },
    { group: "Fuel & energy", k: k.costPerKm },
    { group: "Drivers", k: k.compliance },
    { group: "Finance", k: k.budget },
    { group: "Safety", k: k.highAlerts },
  ];

  const exportCsv = () => {
    const rows = [
      ["Area", "Metric", "Actual", "Target", "Reading", "Status"],
      ...readings.map(({ group, k }) => {
        const r = reading(k);
        return [group, k.label, fmtValue(k, k.actual), targetText(k), `${r.value}${r.suffix}`, STATUS_TEXT[kpiStatus(k)]];
      }),
    ];
    const blob = new Blob([rows.map((r) => r.map(csvCell).join(",")).join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `intrafleet-readings-${ops.now.toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  const alerts = ops.alerts.filter((a) => sev === "All" || a.severity === sev);
  const high = ops.alerts.filter((a) => a.severity === "High");
  const low = ops.alerts.filter((a) => a.severity === "Low");
  const completed = ops.trips.filter((t) => t.status === "Completed");
  const delivered = completed.reduce((s, t) => s + t.delivered, 0);
  const failed = completed.reduce((s, t) => s + t.failed, 0);
  const maxExp = Math.max(...ops.expenses.map((e) => Math.max(e.actual, e.budget)));

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <PageHeader
        eyebrow="Reporting / Daily report"
        title="Operations report"
        sub={`${fmtDate(ops.now)}. Every reading is a percentage, shown with its actual value and target.`}
        actions={
          <>
            <SampleBadge what="Sample figures" />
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
                <Td>
                  <Pill tone={s}>{STATUS_TEXT[s]}</Pill>
                  <span className="sr-only">, {Math.round(attainment(k) * 100)}% of target</span>
                </Td>
              </tr>
            );
          })}
        </Table>
      </Panel>

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel eyebrow="Delivery success" title={`${k.deliverySuccess.actual}% today · target ≥ ${k.deliverySuccess.target}%`} sub={`${delivered} drops delivered, ${failed} failed on completed trips.`}>
          <LineChart
            ariaLabel="Delivery success percentage per day for 30 days, with the 98% target"
            labels={ops.trends.map((p) => fmtDay(p.date))}
            series={[{ name: "Delivery success", color: C.green, values: ops.trends.map((p) => p.deliverySuccess) }]}
            target={{ value: k.deliverySuccess.target, label: `Target ${k.deliverySuccess.target}%` }}
            format={(v) => `${v.toFixed(0)}%`}
            yMin={90}
            yMax={100}
          />
        </Panel>

        <Panel id="expenses" eyebrow="Expenses, month to date" title={`${fmtUsd(ops.expensesTotal)} spent · budget ${fmtUsd(ops.budgetTotal)} (${k.budget.actual}%)`} sub="Bars show spend; the mark on each bar is the budget to date.">
          <div className="space-y-3.5">
            {ops.expenses.map((e) => (
              <BarRow
                key={e.category}
                label={e.category}
                value={e.actual}
                max={maxExp * 1.08}
                refValue={e.budget}
                valueText={`${fmtUsd(e.actual)} · ${Math.round((e.actual / Math.max(e.budget, 1)) * 100)}%`}
                tone={e.actual <= e.budget ? "good" : e.actual <= e.budget * 1.05 ? "watch" : "bad"}
              />
            ))}
          </div>
        </Panel>
      </div>

      <Panel
        id="alerts"
        eyebrow="Alerts, last 24 hours"
        title={`${high.length} high · ${low.length} low`}
        sub="High: needs action now (speeding, geofence, tracker offline, overdue service). Low: watch and coach (harsh driving, idling, documents expiring)."
        actions={<Segmented label="Severity" value={sev} options={SEVERITIES} onChange={setSev} />}
        flush
      >
        <Table head={["Time", "Severity", "Event", "Vehicle", "Detail", "Status"]} minWidth={800}>
          {alerts.map((a) => (
            <tr key={a.id}>
              <Td mono>{fmtTime(a.time)}</Td>
              <Td>
                <Pill tone={a.severity === "High" ? "bad" : "watch"}>{a.severity}</Pill>
              </Td>
              <Td className="font-semibold text-ops-ink">{a.type}</Td>
              <Td mono>{a.registration}</Td>
              <Td wrap className="text-ops-ink2">{a.detail}</Td>
              <Td>
                <Pill tone={a.status === "Open" ? "bad" : a.status === "Acknowledged" ? "info" : "neutral"}>{a.status}</Pill>
              </Td>
            </tr>
          ))}
        </Table>
      </Panel>
    </div>
  );
}
