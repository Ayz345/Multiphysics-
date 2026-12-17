/**
 * Two small graphs drawn as plain SVG at the width they are given (no chart library):
 * the time profile of an effect, and a limit on its bar.
 */
import { useLayoutEffect, useRef, useState, type RefObject } from "react";

/** the element's width, followed by a ResizeObserver (no loop) */
function useWidth(ref: RefObject<Element>, fallback: number): number {
  const [w, setW] = useState(fallback);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const read = () => {
      const x = Math.round(el.getBoundingClientRect().width);
      if (x > 0) setW(x);
    };
    read();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, [ref]);
  return w;
}

export interface CurvePoint {
  /** time, any unit (only proportions are drawn) */
  t: number;
  /** value */
  v: number;
}

export interface MiniCurveProps {
  /** the profile's corners in time order; two points at one t draw a step */
  points: readonly CurvePoint[];
  /** under the baseline's left end (default "0") */
  startLabel?: string;
  /** under the baseline's right end ("30 min") */
  endLabel?: string;
  /** over the highest point ("500 W") */
  peakLabel?: string;
  height?: number;
  /** what the graph shows, for a screen reader */
  label?: string;
}

/** The small time-profile line: a white line on a hairline baseline, end labels and the peak. */
export function MiniCurve({ points, startLabel = "0", endLabel, peakLabel, height = 86, label }: MiniCurveProps) {
  const ref = useRef<SVGSVGElement>(null);
  const w = useWidth(ref, 640);
  const base = height - 14;
  const top = 14;
  const ts = points.map((p) => p.t);
  const vs = points.map((p) => p.v);
  const t0 = Math.min(...ts);
  const t1 = Math.max(...ts);
  const v0 = Math.min(0, ...vs);
  const v1 = Math.max(...vs);
  const x = (t: number) => (t1 > t0 ? ((t - t0) / (t1 - t0)) * w : 0);
  const y = (v: number) => (v1 > v0 ? base - ((v - v0) / (v1 - v0)) * (base - top) : base);
  const d = points.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)} ${y(p.v).toFixed(1)}`).join(" ");
  const peak = points.find((p) => p.v === v1);
  const px = peak ? Math.min(x(peak.t) + 3, w - 60) : 0;
  return (
    <svg ref={ref} className="tc-curve" width="100%" height={height} viewBox={`0 0 ${w} ${height}`} fill="none" role="img" aria-label={label} aria-hidden={label ? undefined : true}>
      <line x1="0" y1={base} x2={w} y2={base} stroke="rgba(255,255,255,.14)" />
      {points.length > 1 ? <path d={d} stroke="#f4f4f5" strokeWidth="1.6" strokeLinejoin="round" /> : null}
      <text x="0" y={height - 2} fontSize="10.5" fill="#94949d">
        {startLabel}
      </text>
      {peakLabel && peak ? (
        <text x={px} y="10" fontSize="10.5" fill="#c4c4cc">
          {peakLabel}
        </text>
      ) : null}
      {endLabel ? (
        <text x={w} y={height - 2} fontSize="10.5" fill="#94949d" textAnchor="end">
          {endLabel}
        </text>
      ) : null}
    </svg>
  );
}

export interface LimitBarProps {
  /** the bar's ends, in the unit shown */
  min: number;
  max: number;
  limit: number;
  /** "upper": above the limit fails; "lower": below it */
  sense: "upper" | "lower";
  /** a marked starting value (the start temperature) */
  start?: number | null;
  startLabel?: string;
  limitLabel?: string;
  /** under the right end */
  maxLabel?: string;
  height?: number;
  label?: string;
}

/**
 * A limit on its bar: the failing side tinted in the verdict colour (--fail), the limit as a
 * dashed line with a white knob, a faint marker at the start.
 */
export function LimitBar({ min, max, limit, sense, start = null, startLabel, limitLabel, maxLabel, height = 42, label }: LimitBarProps) {
  const ref = useRef<SVGSVGElement>(null);
  const w = useWidth(ref, 640);
  const x = (v: number) => (max > min ? Math.min(w, Math.max(0, ((v - min) / (max - min)) * w)) : 0);
  const lx = x(limit);
  const ty = height - 5;
  return (
    <svg ref={ref} className="tc-limit" width="100%" height={height} viewBox={`0 0 ${w} ${height}`} fill="none" role="img" aria-label={label} aria-hidden={label ? undefined : true}>
      <rect x="0" y="14" width={w} height="5" rx="2.5" fill="rgba(255,255,255,.10)" />
      <rect x={sense === "upper" ? lx : 0} y="14" width={sense === "upper" ? w - lx : lx} height="5" rx="2.5" style={{ fill: "var(--fail)" }} fillOpacity="0.26" />
      {start !== null ? <circle cx={x(start)} cy="16.5" r="4" fill="#94949d" /> : null}
      <line x1={lx} y1="6" x2={lx} y2="27" style={{ stroke: "var(--fail)" }} strokeWidth="1.6" strokeDasharray="3 2" />
      <circle cx={lx} cy="16.5" r="5" fill="#f4f4f5" />
      {start !== null && startLabel ? (
        <text x={Math.max(0, x(start) - 14)} y={ty} fontSize="11" fill="#94949d">
          {startLabel}
        </text>
      ) : null}
      {limitLabel ? (
        <text x={lx} y={ty} fontSize="11" fill="#f4f4f5" textAnchor="middle">
          {limitLabel}
        </text>
      ) : null}
      {maxLabel ? (
        <text x={w - 6} y={ty} fontSize="11" fill="#94949d" textAnchor="end">
          {maxLabel}
        </text>
      ) : null}
    </svg>
  );
}
