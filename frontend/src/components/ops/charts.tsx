"use client";
// Hand-drawn SVG charts sized to their container. No chart library at build time.
import { useEffect, useRef, useState } from "react";

const v = (name: string) => `rgb(var(--ops-${name}))`;
/**
 * Chart colours. Each one points at a theme variable, so dark mode swaps the whole set at once and
 * the meaning never changes: blue = the main measure, green = good, amber = watch, red = bad,
 * grey = a reference series. Grid, axis and target lines follow the panel they sit on.
 */
export const C = {
  blue: v("blue"),
  green: v("green"),
  amber: v("amberbar"),
  coral: v("coral"),
  grey: v("faint"),
  grid: v("soft"),
  axis: v("faint"),
  axisStrong: v("muted"),
  target: v("ink"),
  targetText: v("ink2"),
  halo: v("panel"),
  cursor: v("strong"),
} as const;

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [w, setW] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.floor(e?.contentRect.width ?? 0)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

function niceTicks(lo: number, hi: number, n = 4) {
  if (hi === lo) hi = lo + 1;
  const raw = (hi - lo) / n;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const start = Math.floor(lo / step) * step;
  const end = Math.ceil(hi / step - 1e-9) * step;
  const ticks: number[] = [];
  for (let v = start; v <= end + step * 0.001; v += step) ticks.push(Number(v.toFixed(6)));
  return ticks;
}

export type Series = { name: string; color: string; values: number[] };

export function LineChart({
  labels,
  series,
  target,
  format = (v) => String(v),
  height = 220,
  yMin,
  yMax,
  ariaLabel,
}: {
  labels: string[];
  series: Series[];
  target?: { value: number; label: string };
  format?: (v: number) => string;
  height?: number;
  yMin?: number;
  yMax?: number;
  ariaLabel: string;
}) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const all = series.flatMap((s) => s.values).concat(target ? [target.value] : []);
  const lo0 = yMin ?? Math.min(...all);
  const hi0 = yMax ?? Math.max(...all);
  const pad = (hi0 - lo0) * 0.12 || 1;
  const ticks = niceTicks(yMin ?? lo0 - pad, yMax ?? hi0 + pad);
  const lo = ticks[0]!;
  const hi = ticks[ticks.length - 1]!;
  const m = { l: 44, r: 12, t: 10, b: 24 };
  const iw = Math.max(0, W - m.l - m.r);
  const ih = height - m.t - m.b;
  const n = labels.length;
  const x = (i: number) => m.l + (n <= 1 ? iw / 2 : (i / (n - 1)) * iw);
  const y = (v: number) => m.t + ih - ((v - lo) / (hi - lo)) * ih;
  const every = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(iw / 70))));

  return (
    <div ref={ref} className="relative w-full" style={{ height }}>
      {W > 0 && (
        <svg
          width={W}
          height={height}
          role="img"
          aria-label={ariaLabel}
          onMouseLeave={() => setHover(null)}
          onMouseMove={(e) => {
            const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
            const i = Math.round(((e.clientX - r.left - m.l) / (iw || 1)) * (n - 1));
            setHover(Math.max(0, Math.min(n - 1, i)));
          }}
        >
          {ticks.map((t) => (
            <g key={t}>
              <line x1={m.l} x2={W - m.r} y1={y(t)} y2={y(t)} style={{ stroke: C.grid }} />
              <text x={m.l - 8} y={y(t) + 4} textAnchor="end" fontSize="11" style={{ fill: C.axis }}>
                {format(t)}
              </text>
            </g>
          ))}
          {labels.map((l, i) =>
            (i % every === 0 && n - 1 - i >= every * 0.6) || i === n - 1 ? (
              <text key={i} x={x(i)} y={height - 6} textAnchor={i === 0 ? "start" : i === n - 1 ? "end" : "middle"} fontSize="11" style={{ fill: C.axis }}>
                {l}
              </text>
            ) : null,
          )}
          {target && (
            <g>
              <line x1={m.l} x2={W - m.r} y1={y(target.value)} y2={y(target.value)} strokeDasharray="4 4" strokeWidth="1.25" style={{ stroke: C.target }} />
              <text x={m.l + 6} y={y(target.value) - 5} fontSize="11" fontWeight="600" strokeWidth="3" paintOrder="stroke" style={{ fill: C.targetText, stroke: C.halo }}>
                {target.label}
              </text>
            </g>
          )}
          {series.map((s) => (
            <polyline key={s.name} fill="none" style={{ stroke: s.color }} strokeWidth="2" strokeLinejoin="round" points={s.values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />
          ))}
          {hover !== null && (
            <g>
              <line x1={x(hover)} x2={x(hover)} y1={m.t} y2={m.t + ih} style={{ stroke: C.cursor }} />
              {series.map((s) => (
                <circle key={s.name} cx={x(hover)} cy={y(s.values[hover] ?? 0)} r="3.5" strokeWidth="2" style={{ fill: C.halo, stroke: s.color }} />
              ))}
            </g>
          )}
        </svg>
      )}
      {hover !== null && W > 0 && (
        <div
          className="pointer-events-none absolute top-1 z-10 rounded-md border border-ops-line bg-ops-panel px-2.5 py-1.5 text-[12px] shadow-float"
          style={{ left: Math.min(Math.max(x(hover) + 10, 0), W - 170) }}
        >
          <p className="font-semibold text-ops-ink">{labels[hover]}</p>
          {series.map((s) => (
            <p key={s.name} className="tnum flex items-center gap-1.5 text-ops-ink2">
              <span className="h-2 w-2 rounded-full" style={{ background: s.color }} aria-hidden />
              {s.name}: <span className="font-semibold text-ops-ink">{format(s.values[hover] ?? 0)}</span>
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

export function BarChart({
  labels,
  values,
  color = C.blue,
  highlightLast = true,
  target,
  format = (v) => String(v),
  height = 200,
  ariaLabel,
}: {
  labels: string[];
  values: number[];
  color?: string;
  highlightLast?: boolean;
  target?: { value: number; label: string };
  format?: (v: number) => string;
  height?: number;
  ariaLabel: string;
}) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const ticks = niceTicks(0, Math.max(...values, target?.value ?? 0) * 1.1);
  const hi = ticks[ticks.length - 1]!;
  const m = { l: 44, r: 8, t: 10, b: 24 };
  const iw = Math.max(0, W - m.l - m.r);
  const ih = height - m.t - m.b;
  const n = values.length;
  const slot = iw / Math.max(n, 1);
  const bw = Math.max(3, Math.min(26, slot * 0.62));
  const y = (v: number) => m.t + ih - (v / hi) * ih;
  const every = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(iw / 56))));
  return (
    <div ref={ref} className="relative w-full" style={{ height }}>
      {W > 0 && (
        <svg width={W} height={height} role="img" aria-label={ariaLabel} onMouseLeave={() => setHover(null)}>
          {ticks.map((t) => (
            <g key={t}>
              <line x1={m.l} x2={W - m.r} y1={y(t)} y2={y(t)} style={{ stroke: C.grid }} />
              <text x={m.l - 8} y={y(t) + 4} textAnchor="end" fontSize="11" style={{ fill: C.axis }}>
                {format(t)}
              </text>
            </g>
          ))}
          {values.map((v, i) => {
            const cx = m.l + slot * i + slot / 2;
            const active = hover === i || (hover === null && highlightLast && i === n - 1);
            return (
              <g key={i} onMouseEnter={() => setHover(i)}>
                <rect x={m.l + slot * i} y={m.t} width={slot} height={ih} fill="transparent" />
                <rect x={cx - bw / 2} y={y(v)} width={bw} height={Math.max(0, m.t + ih - y(v))} rx="2" style={{ fill: color }} opacity={active ? 1 : 0.55} />
                {((i % every === 0 && n - 1 - i >= every * 0.6) || i === n - 1) && (
                  <text x={cx} y={height - 6} textAnchor="middle" fontSize="11" style={{ fill: C.axis }}>
                    {labels[i]}
                  </text>
                )}
              </g>
            );
          })}
          {target && (
            <g>
              <line x1={m.l} x2={W - m.r} y1={y(target.value)} y2={y(target.value)} strokeDasharray="4 4" strokeWidth="1.25" style={{ stroke: C.target }} />
              <text x={m.l + 6} y={y(target.value) - 5} fontSize="11" fontWeight="600" strokeWidth="3" paintOrder="stroke" style={{ fill: C.targetText, stroke: C.halo }}>
                {target.label}
              </text>
            </g>
          )}
        </svg>
      )}
      {hover !== null && W > 0 && (
        <div
          className="pointer-events-none absolute top-1 z-10 rounded-md border border-ops-line bg-ops-panel px-2.5 py-1.5 text-[12px] shadow-float"
          style={{ left: Math.min(Math.max(m.l + slot * hover + slot / 2 + 8, 0), W - 140) }}
        >
          <p className="font-semibold text-ops-ink">{labels[hover]}</p>
          <p className="tnum font-semibold text-ops-ink">{format(values[hover] ?? 0)}</p>
        </div>
      )}
    </div>
  );
}

export function Donut({ parts, size = 132, center, sub }: { parts: { label: string; value: number; color: string }[]; size?: number; center: string; sub: string }) {
  const total = parts.reduce((s, p) => s + p.value, 0) || 1;
  const r = size / 2 - 9;
  const c = 2 * Math.PI * r;
  let offset = 0;
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label={parts.map((p) => `${p.label} ${p.value}`).join(", ")}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth="12" style={{ stroke: C.grid }} />
      {parts.map((p) => {
        const len = (p.value / total) * c;
        const el = (
          <circle
            key={p.label}
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            style={{ stroke: p.color }}
            strokeWidth="12"
            strokeDasharray={`${Math.max(0, len - 2)} ${c}`}
            strokeDashoffset={-offset}
            transform={`rotate(-90 ${size / 2} ${size / 2})`}
          />
        );
        offset += len;
        return el;
      })}
      <text x="50%" y="48%" textAnchor="middle" fontSize="26" fontWeight="650" style={{ fill: C.target }}>
        {center}
      </text>
      <text x="50%" y="63%" textAnchor="middle" fontSize="11" style={{ fill: C.axisStrong }}>
        {sub}
      </text>
    </svg>
  );
}
