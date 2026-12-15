import type { Kpi } from "./demoOps";

export type KpiStatus = "good" | "watch" | "bad";

/** actual relative to target, where 1 = exactly on target and above 1 = better than target */
export function attainment(k: Kpi): number {
  if (k.better === "higher") return k.target ? k.actual / k.target : 0;
  if (k.actual === 0) return k.target === 0 ? 1 : 2;
  return k.target / k.actual;
}

export function kpiStatus(k: Kpi): KpiStatus {
  const a = attainment(k);
  return a >= 1 ? "good" : a >= 0.95 ? "watch" : "bad";
}

export const STATUS_TEXT: Record<KpiStatus, string> = { good: "On target", watch: "Near target", bad: "Off target" };

export function fmtValue(k: Kpi, v: number): string {
  const d = k.decimals ?? 0;
  const n = v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  switch (k.unit) {
    case "%": return `${n}%`;
    case "USD/km": return `$${n}/km`;
    case "USD": return `$${n}`;
    case "h": return `${n} h`;
    case "min": return `${n} min`;
    case "L/100km": return `${n} L/100 km`;
    default: return n;
  }
}

export const targetText = (k: Kpi) => `${k.better === "higher" ? "≥" : "≤"} ${fmtValue(k, k.target)}`;

/**
 * The reading shown large on a card, always a percentage. Percent KPIs show the percentage itself.
 * Other units show actual as a share of the target: "of target" when higher is better (100% or more
 * is good), "of limit" when lower is better (100% or less is good).
 */
export function reading(k: Kpi): { value: string; suffix: string } {
  if (k.unit === "%") return { value: k.actual.toFixed(k.decimals ?? 0), suffix: "%" };
  const share = k.target ? (k.actual / k.target) * 100 : 0;
  return { value: Math.round(share).toString(), suffix: k.better === "higher" ? "% of target" : "% of limit" };
}

/** Scale for the bullet bar: [0, max] with the actual and target positioned on it. */
export function bulletScale(k: Kpi): { max: number; actualPct: number; targetPct: number } {
  const max = k.unit === "%" && k.better === "higher" ? 100 : Math.max(k.actual, k.target) * 1.35 || 1;
  const clamp = (x: number) => Math.max(0, Math.min(100, (x / max) * 100));
  return { max, actualPct: clamp(k.actual), targetPct: clamp(k.target) };
}
