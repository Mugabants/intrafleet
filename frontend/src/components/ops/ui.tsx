"use client";
import type { ReactNode } from "react";
import type { Kpi } from "@/lib/ops/demoOps";
import { STATUS_TEXT, bulletScale, fmtValue, kpiStatus, reading, targetText, type KpiStatus } from "@/lib/ops/kpi";

// ---------- formatting ----------
export const fmtTime = (d: Date) => d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
export const fmtDate = (d: Date) => d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
export const fmtDay = (d: Date) => d.toLocaleDateString("en-GB", { day: "numeric", month: "short" });
export const fmtUsd = (n: number, d = 0) => `$${n.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d })}`;
export const fmtNum = (n: number, d = 0) => n.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });

export const TONE = {
  good: { text: "text-ops-green", bg: "bg-ops-greensoft", bar: "rgb(var(--ops-green))", border: "border-ops-green/30" },
  watch: { text: "text-ops-amber", bg: "bg-ops-ambersoft", bar: "rgb(var(--ops-amberbar))", border: "border-ops-amber/30" },
  bad: { text: "text-ops-coral", bg: "bg-ops-coralsoft", bar: "rgb(var(--ops-coral))", border: "border-ops-coral/30" },
  info: { text: "text-ops-blue", bg: "bg-ops-bluesoft", bar: "rgb(var(--ops-blue))", border: "border-ops-blue/30" },
  neutral: { text: "text-ops-ink2", bg: "bg-ops-nav", bar: "rgb(var(--ops-faint))", border: "border-ops-line" },
} as const;
export type Tone = keyof typeof TONE;

// ---------- layout ----------
export function PageHeader({
  eyebrow,
  title,
  sub,
  actions,
}: {
  eyebrow: string;
  title: string;
  sub?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-ops-blue">{eyebrow}</p>
        <h1 className="mt-1 text-[25px] font-semibold leading-tight tracking-[-0.01em] text-ops-ink">{title}</h1>
        {sub && <p className="mt-1 max-w-2xl text-[13px] leading-relaxed text-ops-muted">{sub}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Panel({
  eyebrow,
  title,
  sub,
  actions,
  children,
  className = "",
  flush = false,
  id,
}: {
  eyebrow?: string;
  title?: string;
  sub?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  flush?: boolean;
  id?: string;
}) {
  return (
    <section id={id} className={`min-w-0 scroll-mt-20 rounded-lg border border-ops-line bg-ops-panel shadow-[0_1px_2px_rgba(19,31,55,0.04)] ${className}`}>
      {(title || eyebrow) && (
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-ops-soft px-4 py-3">
          <div className="min-w-0">
            {eyebrow && <p className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-ops-faint">{eyebrow}</p>}
            {title && <h2 className="text-[14px] font-semibold text-ops-ink">{title}</h2>}
            {sub && <p className="mt-0.5 text-[12px] text-ops-muted">{sub}</p>}
          </div>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={flush ? "" : "p-4"}>{children}</div>
    </section>
  );
}

export function Pill({ tone = "neutral", children, icon }: { tone?: Tone; children: ReactNode; icon?: ReactNode }) {
  const t = TONE[tone];
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded border px-1.5 py-0.5 text-[11px] font-semibold ${t.text} ${t.bg} ${t.border}`}>
      {icon}
      {children}
    </span>
  );
}

/** Marks figures that are generated sample data, not records. */
export function SampleBadge({ what = "Sample data" }: { what?: string }) {
  return (
    <span
      title="Generated for the demo. Replace with real records as they are connected."
      className="inline-flex items-center gap-1.5 rounded-md border border-dashed border-ops-amber/50 bg-ops-ambersoft px-2 py-1 text-[11.5px] font-semibold text-ops-amber"
    >
      <span className="h-1.5 w-1.5 rounded-full bg-ops-amber" aria-hidden />
      {what}
    </span>
  );
}

export function Button({
  children,
  onClick,
  icon,
  variant = "default",
  type = "button",
}: {
  children: ReactNode;
  onClick?: () => void;
  icon?: ReactNode;
  variant?: "default" | "primary";
  type?: "button" | "submit";
}) {
  return (
    <button
      type={type}
      onClick={onClick}
      className={`inline-flex min-h-[36px] items-center gap-1.5 rounded-md border px-3 text-[13px] font-semibold transition-colors ${
        variant === "primary"
          ? "border-ops-blue bg-ops-blue text-ops-onblue hover:bg-ops-blue2"
          : "border-ops-line bg-ops-panel text-ops-ink hover:border-ops-strong hover:bg-ops-canvas"
      }`}
    >
      {icon}
      {children}
    </button>
  );
}

export function Segmented<T extends string>({ value, options, onChange, label }: { value: T; options: readonly T[]; onChange: (v: T) => void; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-md border border-ops-line bg-ops-canvas p-0.5">
      {options.map((o) => (
        <button
          key={o}
          type="button"
          role="radio"
          aria-checked={o === value}
          onClick={() => onChange(o)}
          className={`min-h-[30px] rounded-[5px] px-2.5 text-[12px] font-semibold transition-colors ${
            o === value ? "bg-ops-panel text-ops-ink shadow-sm" : "text-ops-muted hover:text-ops-ink"
          }`}
        >
          {o}
        </button>
      ))}
    </div>
  );
}

// ---------- KPI: reading as a percentage, with actual and target ----------
export function KpiCard({ k }: { k: Kpi }) {
  const status: KpiStatus = kpiStatus(k);
  const tone = TONE[status];
  const r = reading(k);
  const b = bulletScale(k);
  return (
    <div className="flex min-w-0 flex-col gap-2 bg-ops-panel px-4 py-3.5">
      <div className="flex items-center justify-between gap-2">
        <p className="truncate text-[10.5px] font-semibold uppercase tracking-[0.08em] text-ops-muted">{k.label}</p>
        <span className={`flex shrink-0 items-center gap-1 text-[10.5px] font-semibold uppercase tracking-[0.06em] ${tone.text}`}>
          <span className="h-1.5 w-1.5 rounded-full" style={{ background: tone.bar }} aria-hidden />
          {STATUS_TEXT[status]}
        </span>
      </div>
      <p className="tnum flex items-baseline gap-1.5 text-ops-ink">
        <span className="text-[26px] font-semibold leading-none tracking-[-0.02em]">{r.value}</span>
        <span className="text-[12px] font-medium text-ops-muted">{r.suffix}</span>
      </p>
      <div
        className="relative h-[5px] rounded-full bg-ops-soft"
        role="img"
        aria-label={`${k.label}: actual ${fmtValue(k, k.actual)}, target ${targetText(k)}`}
      >
        <div className="absolute inset-y-0 left-0 rounded-full" style={{ width: `${b.actualPct}%`, background: tone.bar }} />
        <div className="absolute -top-[3px] h-[11px] w-[2px] rounded bg-ops-ink" style={{ left: `calc(${b.targetPct}% - 1px)` }} title={`Target ${targetText(k)}`} />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-0.5 text-[11.5px]">
        <span className="text-ops-muted">
          Actual <span className="tnum font-semibold text-ops-ink">{fmtValue(k, k.actual)}</span>
        </span>
        <span className="tnum font-mono text-[11px] text-ops-ink2">Target {targetText(k)}</span>
      </div>
      {k.note && <p className="truncate text-[11px] text-ops-faint" title={k.note}>{k.note}</p>}
    </div>
  );
}

/** A strip of KPI cards with hairlines between them, like a control-room readout. */
export function KpiStrip({ kpis, cols = 3 }: { kpis: Kpi[]; cols?: 2 | 3 | 4 }) {
  const grid = cols === 4 ? "sm:grid-cols-2 xl:grid-cols-4" : cols === 2 ? "sm:grid-cols-2" : "sm:grid-cols-2 xl:grid-cols-3";
  return (
    <div className={`grid grid-cols-1 gap-px overflow-hidden rounded-lg border border-ops-line bg-ops-line ${grid}`}>
      {kpis.map((k) => (
        <KpiCard key={k.id} k={k} />
      ))}
    </div>
  );
}

/** One row of a horizontal bar list: label, bar against a reference, value. */
export function BarRow({ label, value, max, refValue, valueText, tone = "info", sub }: { label: ReactNode; value: number; max: number; refValue?: number; valueText: string; tone?: Tone; sub?: ReactNode }) {
  const pct = max ? Math.min(100, (value / max) * 100) : 0;
  const refPct = refValue !== undefined && max ? Math.min(100, (refValue / max) * 100) : null;
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-1">
      <div className="min-w-0 truncate text-[13px] text-ops-ink">{label}</div>
      <div className="tnum text-right text-[13px] font-semibold text-ops-ink">{valueText}</div>
      <div className="relative col-span-2 h-[6px] rounded-full bg-ops-soft">
        <div className="absolute inset-y-0 left-0 rounded-full" style={{ width: `${pct}%`, background: TONE[tone].bar }} />
        {refPct !== null && <div className="absolute -top-[3px] h-[12px] w-[2px] rounded bg-ops-ink" style={{ left: `calc(${refPct}% - 1px)` }} />}
      </div>
      {sub && <div className="col-span-2 text-[11.5px] text-ops-muted">{sub}</div>}
    </div>
  );
}

// ---------- tables ----------
export function Table({ head, children, minWidth = 640 }: { head: ReactNode[]; children: ReactNode; minWidth?: number }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left text-[13px]" style={{ minWidth }}>
        <thead>
          <tr className="border-b border-ops-line bg-ops-canvas/60">
            {head.map((h, i) => (
              <th key={i} scope="col" className="whitespace-nowrap px-3 py-2 text-[10.5px] first:pl-4 last:pr-4 font-semibold uppercase tracking-[0.07em] text-ops-muted">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-ops-soft">{children}</tbody>
      </table>
    </div>
  );
}
/** Table cell. Cells don't wrap (registrations, names, times stay on one line); pass wrap for prose. */
export const Td = ({ children, className = "", mono = false, wrap = false }: { children: ReactNode; className?: string; mono?: boolean; wrap?: boolean }) => (
  <td className={`px-3 py-2.5 align-middle first:pl-4 last:pr-4 ${wrap ? "min-w-[200px]" : "whitespace-nowrap"} ${mono ? "tnum font-mono text-[12px]" : ""} ${className}`}>{children}</td>
);

export function Empty({ children }: { children: ReactNode }) {
  return <p className="px-4 py-8 text-center text-[13px] text-ops-muted">{children}</p>;
}
