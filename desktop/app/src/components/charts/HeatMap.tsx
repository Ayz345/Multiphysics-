/**
 * Heat map (E1 map, E2 profile carpet): a grid of values on the one value
 * scale, drawn once into a canvas (redrawn on data or size change only), with
 * its legend.
 */
import { useEffect, useRef } from "react";
import { scaleGradient, scaleRgb } from "../../stage/colorScale";
import { formatValue } from "../Readout";
import { useSettings } from "../../app/settings";

interface Props {
  /** rows of values, z[row][col] */
  z: (number | null)[][];
  xLabel?: string;
  yLabel?: string;
  unit?: string;
  height?: number;
}

export function HeatMap({ z, xLabel, yLabel, unit = "", height = 180 }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const { locale } = useSettings();
  const flat = z.flat().filter((v): v is number => v !== null && Number.isFinite(v));
  const lo = Math.min(...flat);
  const hi = Math.max(...flat);

  useEffect(() => {
    const c = canvas.current;
    if (!c || !z.length) return;
    const draw = () => {
      const w = c.clientWidth;
      const dpr = window.devicePixelRatio || 1;
      c.width = Math.round(w * dpr);
      c.height = Math.round(height * dpr);
      const g = c.getContext("2d")!;
      const rows = z.length;
      const cols = z[0].length;
      const cw = c.width / cols;
      const ch = c.height / rows;
      for (let r = 0; r < rows; r++)
        for (let k = 0; k < cols; k++) {
          const v = z[r][k];
          if (v === null || !Number.isFinite(v)) g.fillStyle = "rgba(255,255,255,0.04)";
          else {
            const [R, G, B] = scaleRgb((v - lo) / (hi - lo || 1));
            g.fillStyle = `rgb(${R | 0},${G | 0},${B | 0})`;
          }
          g.fillRect(Math.floor(k * cw), Math.floor((rows - 1 - r) * ch), Math.ceil(cw), Math.ceil(ch));
        }
    };
    draw();
    const ro = new ResizeObserver(draw);
    ro.observe(c);
    return () => ro.disconnect();
  }, [z, height, lo, hi]);

  return (
    <figure className="chart chart-heat">
      {yLabel ? <span className="chart-heat-y">{yLabel}</span> : null}
      <canvas ref={canvas} style={{ width: "100%", height }} />
      {xLabel ? <span className="chart-heat-x">{xLabel}</span> : null}
      <figcaption className="chart-legend">
        <span className="num">{formatValue(lo, locale, 3)}</span>
        <span className="chart-legend-ramp" style={{ background: scaleGradient() }} />
        <span className="num">
          {formatValue(hi, locale, 3)} {unit}
        </span>
      </figcaption>
    </figure>
  );
}
