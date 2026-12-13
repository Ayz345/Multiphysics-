/**
 * The trace chart (D2, E1, E2) on uPlot: one or more series, a limit line with
 * the bad side tinted, and flagged regions (waiting: grey band; held: dashed).
 * Colour is data: series are white/grey; only the verdict tint is red.
 * uPlot draws only when data or size change: nothing runs while idle.
 */
import { useEffect, useRef } from "react";
import uPlot from "uplot";
import "uplot/dist/uPlot.min.css";
import { useSettings } from "../../app/settings";

export interface Series {
  label: string;
  t: number[];
  v: (number | null)[];
  /** dashed after this time (held) */
  heldFrom?: number | null;
}

export interface Region {
  from: number;
  to: number;
  kind: "waiting" | "flag";
}

/** Where the plot area sits in the chart's box (CSS px), for marks drawn over it (E1). */
export interface ChartGeometry {
  left: number;
  top: number;
  width: number;
  height: number;
  x(v: number): number;
  y(v: number): number;
}

interface Props {
  series: Series[];
  limit?: { value: number; sense: "not_above" | "not_below" } | null;
  regions?: Region[];
  unit?: string;
  xLabel?: string;
  height?: number;
  /** E1: the verdict colours the limit line (pass green, fail red); a pass leaves the bad side neutral */
  verdict?: "pass" | "fail" | null;
  /** called after each draw (data or size change), never in a loop */
  onGeometry?: (g: ChartGeometry) => void;
}

const GREYS = ["#f4f4f5", "#a1a1aa", "#71717a"];
const FAIL = "rgba(248,113,113,";
const PASS = "rgba(74,222,128,";

export function LineChart({ series, limit, regions = [], unit = "", xLabel = "s", height = 200, verdict = null, onGeometry }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const plot = useRef<uPlot | null>(null);
  const geometry = useRef(onGeometry);
  geometry.current = onGeometry;
  const { locale } = useSettings();

  useEffect(() => {
    const el = host.current;
    if (!el || !series.length) return;
    const xs = series[0].t;
    // a held series is drawn solid up to heldFrom and dashed after it (two uPlot series)
    const cols: (number | null)[][] = [];
    const specs: uPlot.Series[] = [];
    series.forEach((s, i) => {
      const stroke = GREYS[i % GREYS.length];
      if (s.heldFrom === null || s.heldFrom === undefined) {
        cols.push(s.v);
        specs.push({ label: s.label, stroke, width: 1.5, points: { show: false } });
      } else {
        const h = s.heldFrom;
        cols.push(s.v.map((v, k) => (xs[k] <= h ? v : null)));
        cols.push(s.v.map((v, k) => (xs[k] >= h ? v : null)));
        specs.push({ label: s.label, stroke, width: 1.5, points: { show: false } });
        specs.push({ label: `${s.label} (held)`, stroke, width: 1.5, dash: [5, 4], points: { show: false } });
      }
    });
    const data: uPlot.AlignedData = [xs, ...cols];
    const drawExtras = (u: uPlot) => {
      const ctx = u.ctx;
      const { left, top, width, height: h } = u.bbox;
      ctx.save();
      for (const r of regions) {
        const x0 = u.valToPos(r.from, "x", true);
        const x1 = u.valToPos(r.to, "x", true);
        ctx.fillStyle = r.kind === "waiting" ? "rgba(255,255,255,0.05)" : "rgba(251,191,36,0.10)";
        ctx.fillRect(Math.max(left, x0), top, Math.min(left + width, x1) - Math.max(left, x0), h);
      }
      if (limit) {
        const y = u.valToPos(limit.value, "y", true);
        ctx.fillStyle = verdict === "pass" ? "rgba(255,255,255,0.035)" : FAIL + "0.10)";
        if (limit.sense === "not_above") ctx.fillRect(left, top, width, Math.max(0, y - top));
        else ctx.fillRect(left, y, width, Math.max(0, top + h - y));
        ctx.strokeStyle = (verdict === "pass" ? PASS : FAIL) + "0.85)";
        ctx.setLineDash([5 * devicePixelRatio, 4 * devicePixelRatio]);
        ctx.lineWidth = devicePixelRatio;
        ctx.beginPath();
        ctx.moveTo(left, y);
        ctx.lineTo(left + width, y);
        ctx.stroke();
      }
      ctx.restore();
    };
    const nf = new Intl.NumberFormat(locale === "tr" ? "tr-TR" : "en-US", { maximumSignificantDigits: 6 });
    const axis = {
      stroke: "#a1a1aa",
      grid: { stroke: "rgba(255,255,255,0.06)", width: 1 },
      ticks: { stroke: "rgba(255,255,255,0.12)", width: 1 },
      font: "11px Geist Mono Variable, monospace",
      values: (_u: uPlot, vals: number[]) => vals.map((v) => (v === null ? "" : nf.format(v))),
    };
    const opts: uPlot.Options = {
      width: el.clientWidth || 480,
      height,
      legend: { show: false },
      cursor: { drag: { x: false, y: false }, points: { size: 6 } },
      // the limit is always on the chart, also when the trace stays far from it (E1: "never crossed")
      scales: {
        x: { time: false },
        ...(limit
          ? {
              y: {
                range: (_u: uPlot, min: number, max: number): uPlot.Range.MinMax => {
                  const lo = Math.min(min, limit.value);
                  const hi = Math.max(max, limit.value);
                  const pad = (hi - lo) * 0.08 || Math.abs(hi) * 0.05 || 1;
                  return [lo - pad, hi + pad];
                },
              },
            }
          : {}),
      },
      axes: [
        { ...axis, label: xLabel, labelFont: "11px Geist Variable, sans-serif", labelSize: 18 },
        { ...axis, label: unit, labelFont: "11px Geist Variable, sans-serif", labelSize: 18, size: 56 },
      ],
      series: [{}, ...specs],
      hooks: {
        drawAxes: [drawExtras],
        draw: [
          (u: uPlot) => {
            if (!geometry.current) return;
            const o = u.over.getBoundingClientRect();
            const r = el.getBoundingClientRect();
            geometry.current({ left: o.left - r.left, top: o.top - r.top, width: o.width, height: o.height, x: (v) => u.valToPos(v, "x"), y: (v) => u.valToPos(v, "y") });
          },
        ],
      },
    };
    plot.current?.destroy();
    plot.current = new uPlot(opts, data, el);
    const ro = new ResizeObserver(() => plot.current?.setSize({ width: el.clientWidth, height }));
    ro.observe(el);
    return () => {
      ro.disconnect();
      plot.current?.destroy();
      plot.current = null;
    };
  }, [series, limit, regions, unit, xLabel, height, locale, verdict]);

  return <div ref={host} className="chart chart-line" />;
}
