/** Histogram (E1 uncertainty) on uPlot bars: neutral bars, an optional limit line. */
import { useEffect, useRef } from "react";
import uPlot from "uplot";
import "uplot/dist/uPlot.min.css";
import { useSettings } from "../../app/settings";

interface Props {
  samples: number[];
  bins?: number;
  unit?: string;
  limit?: number | null;
  height?: number;
}

export function binSamples(samples: number[], bins: number): { edges: number[]; counts: number[] } {
  const lo = Math.min(...samples);
  const hi = Math.max(...samples);
  const w = (hi - lo) / bins || 1;
  const counts = new Array(bins).fill(0);
  for (const s of samples) counts[Math.min(bins - 1, Math.floor((s - lo) / w))]++;
  return { edges: Array.from({ length: bins }, (_, i) => lo + (i + 0.5) * w), counts };
}

export function Histogram({ samples, bins = 16, unit = "", limit = null, height = 180 }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const { locale } = useSettings();
  useEffect(() => {
    const el = host.current;
    if (!el || samples.length < 2) return;
    const { edges, counts } = binSamples(samples, bins);
    const nf = new Intl.NumberFormat(locale === "tr" ? "tr-TR" : "en-US", { maximumSignificantDigits: 6 });
    const axis = { stroke: "#a1a1aa", grid: { stroke: "rgba(255,255,255,0.06)" }, ticks: { stroke: "rgba(255,255,255,0.12)" }, font: "11px Geist Mono Variable, monospace", values: (_u: uPlot, vals: number[]) => vals.map((v) => (v === null ? "" : nf.format(v))) };
    const bars = uPlot.paths.bars!({ size: [0.86, 64] });
    const u = new uPlot(
      {
        width: el.clientWidth || 420,
        height,
        legend: { show: false },
        cursor: { show: false },
        scales: { x: { time: false } },
        axes: [{ ...axis, label: unit, labelFont: "11px Geist Variable, sans-serif", labelSize: 18 }, { ...axis, size: 40 }],
        series: [{}, { stroke: "rgba(244,244,245,0.9)", fill: "rgba(244,244,245,0.35)", width: 1, paths: bars, points: { show: false } }],
        hooks: {
          drawAxes: [
            (p) => {
              if (limit === null) return;
              const x = p.valToPos(limit, "x", true);
              const { top, height: h } = p.bbox;
              p.ctx.save();
              p.ctx.strokeStyle = "rgba(248,113,113,0.85)";
              p.ctx.setLineDash([5 * devicePixelRatio, 4 * devicePixelRatio]);
              p.ctx.beginPath();
              p.ctx.moveTo(x, top);
              p.ctx.lineTo(x, top + h);
              p.ctx.stroke();
              p.ctx.restore();
            },
          ],
        },
      },
      [edges, counts],
      el,
    );
    const ro = new ResizeObserver(() => u.setSize({ width: el.clientWidth, height }));
    ro.observe(el);
    return () => {
      ro.disconnect();
      u.destroy();
    };
  }, [samples, bins, unit, limit, height, locale]);
  return <div ref={host} className="chart chart-hist" />;
}
