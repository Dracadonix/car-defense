"use client";
import { useId, useState, type ReactNode } from "react";
import { cx, date, money, toNumber, type Num } from "./format";

const pad = (lo: number, hi: number, by = 0.08): [number, number] => {
  const span = hi - lo || Math.max(Math.abs(hi) * 0.05, 1);
  return [lo - span * by, hi + span * by];
};

/** Spreads label centers so that none overlap. Input and output are percentages of the width. */
export function spread(positions: number[], gap: number): number[] {
  const order = positions.map((p, i) => ({ p, i })).sort((a, b) => a.p - b.p);
  const half = gap / 2;
  let prev = -Infinity;
  for (const o of order) {
    o.p = Math.max(o.p, prev + gap, half);
    prev = o.p;
  }
  let next = Infinity;
  for (const o of [...order].reverse()) {
    o.p = Math.min(o.p, next - gap, 100 - half);
    next = o.p;
  }
  const out: number[] = [];
  for (const o of order) out[o.i] = o.p;
  return out;
}

export interface RailMark { label: string; value: Num; kind: "offer" | "first" | "target" | "max" | "counter" }

/**
 * One price line for one dealership: where the offer started, where it is now,
 * and where the buyer's target and maximum sit.
 */
export function DealRail({ marks, caption }: { marks: RailMark[]; caption: string }) {
  const pts = marks.map((m) => ({ ...m, n: toNumber(m.value) })).filter((m): m is RailMark & { n: number } => m.n !== null);
  if (pts.length < 2) return null;
  const [lo, hi] = pad(Math.min(...pts.map((p) => p.n)), Math.max(...pts.map((p) => p.n)));
  const x = (n: number) => ((n - lo) / (hi - lo)) * 100;
  const first = pts.find((p) => p.kind === "first");
  const offer = pts.find((p) => p.kind === "offer");
  const max = pts.find((p) => p.kind === "max");
  const top = pts.filter((p) => p.kind === "offer" || p.kind === "first" || p.kind === "counter");
  const bottom = pts.filter((p) => p.kind === "target" || p.kind === "max");
  const topX = spread(top.map((p) => x(p.n)), 30);
  const bottomX = spread(bottom.map((p) => x(p.n)), 30);
  const label = (p: RailMark & { n: number }, at: number, below?: boolean) => (
    <div key={p.label} className={cx("absolute w-[30%] -translate-x-1/2 text-center text-xs leading-tight", below ? "top-0" : "bottom-0")} style={{ left: `${at}%` }}>
      <span className="text-muted">{p.label}</span>
      <span className={cx("num block text-sm", p.kind === "offer" && "font-semibold")}>{money(p.n)}</span>
    </div>
  );
  return (
    <figure aria-label={`${caption}. ${pts.map((p) => `${p.label} ${money(p.n)}`).join(", ")}.`} role="img">
      <div aria-hidden>
        <div className="relative h-9">{top.map((p, i) => label(p, topX[i]!))}</div>
        <div className="relative my-1 h-6">
          <div className="absolute inset-x-0 top-1/2 h-1 -translate-y-1/2 rounded-full bg-line" />
          {max && <div className="absolute top-1/2 right-0 h-1 -translate-y-1/2 rounded-r-full bg-bad/50" style={{ left: `${x(max.n)}%` }} />}
          {first && offer && <div className="absolute top-1/2 h-1 -translate-y-1/2" style={{ left: `${x(Math.min(first.n, offer.n))}%`, width: `${Math.abs(x(first.n) - x(offer.n))}%`, background: "var(--series-1)" }} />}
          {pts.map((p) => (
            <div key={p.label} className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2" style={{ left: `${x(p.n)}%` }}>
              {p.kind === "offer" && <div className="size-4 rounded-full ring-2 ring-surface" style={{ background: "var(--series-1)" }} />}
              {p.kind === "first" && <div className="size-3 rounded-full border-2 bg-surface" style={{ borderColor: "var(--series-1)" }} />}
              {p.kind === "counter" && <div className="size-2.5 rotate-45 border-2 border-ink bg-surface" />}
              {(p.kind === "target" || p.kind === "max") && <div className={cx("h-6 w-0.5", p.kind === "max" ? "bg-bad" : "bg-ink")} />}
            </div>
          ))}
        </div>
        <div className="relative h-9">{bottom.map((p, i) => label(p, bottomX[i]!, true))}</div>
      </div>
    </figure>
  );
}

export interface PriceDot { id: string; value: number; label: string }

/** Comparable asking prices as dots, with the usual range shaded and this car marked. */
export function PriceStrip({ dots, low, high, estimate, subject }: { dots: PriceDot[]; low: Num; high: Num; estimate: Num; subject: Num }) {
  const [hover, setHover] = useState<PriceDot | null>(null);
  const [l, h, e, s] = [low, high, estimate, subject].map(toNumber);
  const all = [...dots.map((d) => d.value), ...[l, h, s].filter((v): v is number => v !== null && v !== undefined)];
  if (!all.length) return null;
  const [lo, hi] = pad(Math.min(...all), Math.max(...all));
  const x = (n: number) => ((n - lo) / (hi - lo)) * 100;
  // Stack dots that would touch.
  const placed: { d: PriceDot; row: number }[] = [];
  for (const d of [...dots].sort((a, b) => a.value - b.value)) {
    let row = 0;
    while (placed.some((p) => p.row === row && Math.abs(x(p.d.value) - x(d.value)) < 2.6)) row += 1;
    placed.push({ d, row });
  }
  const rows = Math.max(1, ...placed.map((p) => p.row + 1));
  const height = 20 + rows * 14;
  const refs = [...(e != null ? [{ t: "Middle", n: e }] : []), ...(s != null ? [{ t: "This car", n: s }] : [])];
  const refX = spread(refs.map((r) => x(r.n)), 26);
  return (
    <figure>
      <div role="img" aria-label={`${dots.length} comparable asking prices. ${l != null && h != null ? `Usual range ${money(l)} to ${money(h)}. ` : ""}${s != null ? `This car is ${money(s)}.` : ""}`}>
        <div className="relative h-9 text-center text-xs leading-tight">
          {refs.map((r, i) => <div key={r.t} className="absolute w-[26%] -translate-x-1/2" style={{ left: `${refX[i]}%` }}><span className="text-muted">{r.t}</span><span className={cx("num block text-sm", r.t === "This car" && "font-semibold")}>{money(r.n)}</span></div>)}
        </div>
        <div className="relative border-b border-line-strong" style={{ height }} onMouseLeave={() => setHover(null)}>
          {l != null && h != null && <div className="absolute inset-y-0 bg-raised" style={{ left: `${x(l)}%`, width: `${x(h) - x(l)}%` }} />}
          {e != null && <div className="absolute inset-y-0 w-px bg-line-strong" style={{ left: `${x(e)}%` }} />}
          {placed.map(({ d, row }) => (
            <div key={d.id} onMouseEnter={() => setHover(d)} className="absolute flex size-6 -translate-x-1/2 items-center justify-center" style={{ left: `${x(d.value)}%`, bottom: row * 14 - 4 }}>
              <span className={cx("size-2.5 rounded-full ring-2 ring-surface", hover?.id === d.id ? "bg-ink" : "bg-muted")} />
            </div>
          ))}
          {s != null && <div className="absolute inset-y-0 w-0.5 -translate-x-1/2" style={{ left: `${x(s)}%`, background: "var(--series-1)" }} />}
        </div>
        <div className="relative mt-1 h-5 text-xs text-muted">
          {l != null && h != null && [l, h].map((n, i) => <span key={i} className="num absolute -translate-x-1/2" style={{ left: `${spread([x(l), x(h)], 14)[i]}%` }}>{money(n)}</span>)}
        </div>
      </div>
      <figcaption className="min-h-6 text-sm text-muted">{hover ? <span className="num text-ink">{hover.label}: {money(hover.value)}</span> : l != null && h != null ? "The shaded band is the usual range of asking prices." : ""}</figcaption>
    </figure>
  );
}

export interface Series { name: string; points: { x: number; y: number }[] }
const COLORS = ["var(--series-1)", "var(--series-2)", "var(--series-3)"];
const W = 640;
const H = 220;
const M = { t: 12, r: 12, b: 26, l: 58 };

/** Up to three lines on one axis, with a crosshair and a table for the same data. */
export function LineChart({ series, xLabel, formatX = String, caption, zero, step }: { series: Series[]; xLabel: string; formatX?: (x: number) => string; caption: string; zero?: boolean; step?: boolean }) {
  const id = useId();
  const [at, setAt] = useState<number | null>(null);
  const lines = series.slice(0, 3).filter((s) => s.points.length);
  const xs = [...new Set(lines.flatMap((s) => s.points.map((p) => p.x)))].sort((a, b) => a - b);
  const ys = lines.flatMap((s) => s.points.map((p) => p.y));
  if (xs.length < 2) return null;
  const [y0, y1] = zero ? [0, Math.max(...ys) * 1.05] : pad(Math.min(...ys), Math.max(...ys), 0.15);
  const [x0, x1] = [xs[0]!, xs[xs.length - 1]!];
  const px = (v: number) => M.l + ((v - x0) / (x1 - x0)) * (W - M.l - M.r);
  const py = (v: number) => H - M.b - ((v - y0) / (y1 - y0 || 1)) * (H - M.t - M.b);
  const path = (pts: Series["points"]) => pts.map((p, i) => (i === 0 ? `M${px(p.x)},${py(p.y)}` : step ? `H${px(p.x)}V${py(p.y)}` : `L${px(p.x)},${py(p.y)}`)).join("");
  const ticks = [0, 0.5, 1].map((f) => y0 + (y1 - y0) * f);
  const valueAt = (s: Series, x: number) => [...s.points].reverse().find((p) => p.x <= x)?.y;
  const move = (clientX: number, box: DOMRect) => {
    const v = x0 + (((clientX - box.left) / box.width) * W - M.l) / (W - M.l - M.r) * (x1 - x0);
    setAt(xs.reduce((a, b) => (Math.abs(b - v) < Math.abs(a - v) ? b : a)));
  };
  const key = (s: Series, i: number, extra?: ReactNode) => <span key={s.name} className="inline-flex items-center gap-1.5"><span aria-hidden className="h-0.5 w-4" style={{ background: COLORS[i] }} />{s.name}{extra}</span>;
  return (
    <figure aria-labelledby={id}>
      <figcaption id={id} className="mb-2 text-sm text-muted">{caption}</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full touch-pan-y" role="img" aria-label={caption} onPointerMove={(e) => move(e.clientX, e.currentTarget.getBoundingClientRect())} onPointerLeave={() => setAt(null)}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={M.l} x2={W - M.r} y1={py(t)} y2={py(t)} stroke="var(--line)" />
            <text x={M.l - 8} y={py(t) + 4} textAnchor="end" fontSize="12" fill="var(--muted)" className="num">{money(t)}</text>
          </g>
        ))}
        {[x0, x1].map((v, i) => <text key={v} x={px(v)} y={H - 6} textAnchor={i ? "end" : "start"} fontSize="12" fill="var(--muted)">{formatX(v)}</text>)}
        {lines.map((s, i) => <path key={s.name} d={path(s.points)} fill="none" stroke={COLORS[i]} strokeWidth="2" strokeLinejoin="round" />)}
        {at !== null && <line x1={px(at)} x2={px(at)} y1={M.t} y2={H - M.b} stroke="var(--line-strong)" />}
        {at !== null && lines.map((s, i) => { const v = valueAt(s, at); return v === undefined ? null : <circle key={s.name} cx={px(at)} cy={py(v)} r="4.5" fill={COLORS[i]} stroke="var(--surface)" strokeWidth="2" />; })}
      </svg>
      <div className="mt-1 flex min-h-6 flex-wrap gap-x-4 gap-y-1 text-sm">
        {(at !== null || lines.length > 1) && lines.map((s, i) => key(s, i, at !== null ? <strong className="num">{money(valueAt(s, at) ?? null, { empty: "Paid off" })}</strong> : null))}
        {at !== null && <span className="text-muted">{xLabel} {formatX(at)}</span>}
      </div>
      <details className="mt-1 text-sm">
        <summary className="link w-fit">View as a table</summary>
        <div className="mt-2 max-h-64 overflow-auto" tabIndex={0} role="region" aria-label={`${caption} table`}>
          <table className="w-full"><thead><tr className="text-left text-muted"><th scope="col" className="py-1 pr-4 font-medium">{xLabel}</th>{lines.map((s) => <th key={s.name} scope="col" className="py-1 pr-4 text-right font-medium">{s.name}</th>)}</tr></thead>
            <tbody>{xs.map((x) => <tr key={x} className="border-t border-line"><th scope="row" className="py-1 pr-4 text-left font-normal">{formatX(x)}</th>{lines.map((s) => <td key={s.name} className="num py-1 pr-4 text-right">{money(s.points.find((p) => p.x === x)?.y, { empty: "" })}</td>)}</tr>)}</tbody></table>
        </div>
      </details>
    </figure>
  );
}

/** Principal and extra cost for each option, on one shared scale. */
export function CostBars({ rows, caption }: { rows: { name: string; parts: { label: string; value: number }[]; note?: string }[]; caption: string }) {
  const total = (r: { parts: { value: number }[] }) => r.parts.reduce((a, p) => a + Math.max(p.value, 0), 0);
  const max = Math.max(1, ...rows.map(total));
  const labels = [...new Set(rows.flatMap((r) => r.parts.map((p) => p.label)))];
  return (
    <figure aria-label={caption}>
      <div className="mb-3 flex flex-wrap gap-x-4 text-sm">{labels.map((l, i) => <span key={l} className="inline-flex items-center gap-1.5"><span aria-hidden className="size-3 rounded-sm" style={{ background: COLORS[i] }} />{l}</span>)}</div>
      <ul className="space-y-3">
        {rows.map((r) => (
          <li key={r.name}>
            <div className="flex justify-between gap-4 text-[0.95rem]"><span>{r.name}</span><strong className="num">{money(total(r))}</strong></div>
            <div className="mt-1 flex h-4 gap-0.5" style={{ width: `${(total(r) / max) * 100}%` }}>
              {r.parts.filter((p) => p.value > 0).map((p) => <div key={p.label} title={`${p.label}: ${money(p.value)}`} className="h-full min-w-0.5 last:rounded-r-sm" style={{ flexGrow: p.value, flexBasis: 0, background: COLORS[labels.indexOf(p.label)] }} />)}
            </div>
            <p className="text-sm text-muted">{r.parts.filter((p) => p.value > 0).map((p) => `${p.label} ${money(p.value)}`).join(", ")}{r.note ? `. ${r.note}` : ""}</p>
          </li>
        ))}
      </ul>
    </figure>
  );
}

export const shortDate = (ms: number): string => date(new Date(ms).toISOString()).replace(/, \d{4}$/, "");
