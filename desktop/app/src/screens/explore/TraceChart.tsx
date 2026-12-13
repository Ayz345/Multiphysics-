/**
 * A trace chart that follows the one clock. uPlot draws the axes and the grid;
 * the lines, the flags and the cursor are drawn in its draw hook from each
 * line's own samples (no alignment, no interpolation):
 *   - a null sample breaks the line (a non-finite sample, never bridged);
 *   - held: the line after `heldFrom` is dashed;
 *   - waiting: a grey region before the first answer, labelled;
 *   - min and max over every sample: small marks with their value;
 *   - ±1σ as a faint band where the service gives noise;
 *   - the clock: a vertical line; a click or drag on the chart moves it.
 * Moving the clock redraws (u.redraw), it never rebuilds the plot. Nothing
 * runs while idle.
 */
import { useEffect, useRef } from "react";
import uPlot from "uplot";
import "uplot/dist/uPlot.min.css";
import { useSettings } from "../../app/settings";
import { fmtNum, type TimeFmt } from "./format";

export interface TraceLine {
  key: string;
  label: string;
  t: number[];
  v: (number | null)[];
  heldFrom?: number | null;
  /** waiting: no answer before this time */
  waitingUntil?: number | null;
  /** 0, 1, 2: neutral tones (colour is data, never decoration) */
  tone?: number;
  /** "solid" | "dotted": side by side tells two runs apart by line style */
  style?: "solid" | "dotted";
  sigma?: number | null;
  min?: { t: number; v: number } | null;
  max?: { t: number; v: number } | null;
}

interface Props {
  lines: TraceLine[];
  t0: number;
  t1: number;
  time: number;
  unit: string;
  height: number;
  onTime?(t: number): void;
  limit?: { value: number; compare: string } | null;
  /** vertical marks (crossings) */
  events?: { t: number; label: string }[];
  waitingLabel?: string;
  /** draw a zero line (the difference axis) */
  zero?: boolean;
  /** dashed segments are the held answer; legend words for the marks */
  words: { max: string; min: string };
  ariaLabel: string;
  /** the run's time unit (ticks are numbers in it, the axis names it) */
  tf: TimeFmt;
  /** significant digits the values support (mark labels) */
  digits?: number;
}

export const TONES = ["#f4f4f5", "#a1a1aa", "#7c7c86"];

export function TraceChart({ lines, t0, t1, time, unit, height, onTime, limit, events = [], waitingLabel, zero, words, ariaLabel, tf, digits = 5 }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const plot = useRef<uPlot | null>(null);
  const timeRef = useRef(time);
  timeRef.current = time;
  const onTimeRef = useRef(onTime);
  onTimeRef.current = onTime;
  const { locale } = useSettings();

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    let lo = Infinity;
    let hi = -Infinity;
    for (const l of lines)
      for (const v of l.v)
        if (v !== null && Number.isFinite(v)) {
          const s = l.sigma ?? 0;
          if (v - s < lo) lo = v - s;
          if (v + s > hi) hi = v + s;
        }
    if (limit && Number.isFinite(limit.value)) {
      lo = Math.min(lo, limit.value);
      hi = Math.max(hi, limit.value);
    }
    if (zero) {
      lo = Math.min(lo, 0);
      hi = Math.max(hi, 0);
    }
    if (!Number.isFinite(lo)) {
      lo = 0;
      hi = 1;
    }
    if (hi - lo < 1e-12 * Math.max(1, Math.abs(hi))) {
      const pad = Math.abs(hi) * 0.01 || 1;
      lo -= pad;
      hi += pad;
    }
    const pad = (hi - lo) * 0.08;
    const dpr = devicePixelRatio || 1;
    const nf = (v: number) => fmtNum(v, locale, digits);

    const draw = (u: uPlot) => {
      const ctx = u.ctx;
      const { left, top, width, height: h } = u.bbox;
      const X = (t: number) => u.valToPos(t, "x", true);
      const Y = (v: number) => u.valToPos(v, "y", true);
      ctx.save();
      ctx.textAlign = "left"; // uPlot's axes leave their own alignment behind
      ctx.textBaseline = "alphabetic";
      ctx.beginPath();
      ctx.rect(left, top, width, h);
      ctx.clip();
      // waiting: grey region before the first answer, with its word
      for (const l of lines) {
        if (l.waitingUntil === null || l.waitingUntil === undefined) continue;
        const x1 = X(l.waitingUntil);
        ctx.fillStyle = "rgba(255,255,255,0.075)";
        ctx.fillRect(left, top, Math.max(0, x1 - left), h);
        if (waitingLabel && x1 - left > 40 * dpr) {
          ctx.fillStyle = "#a1a1aa";
          ctx.font = `${11 * dpr}px Geist Variable, sans-serif`;
          ctx.fillText(waitingLabel, left + 6 * dpr, top + 14 * dpr);
        }
      }
      if (zero) {
        ctx.strokeStyle = "rgba(255,255,255,0.28)";
        ctx.lineWidth = dpr;
        ctx.beginPath();
        ctx.moveTo(left, Y(0));
        ctx.lineTo(left + width, Y(0));
        ctx.stroke();
      }
      if (limit && Number.isFinite(limit.value)) {
        const y = Y(limit.value);
        ctx.fillStyle = "rgba(248,113,113,0.07)";
        if (limit.compare === "max") ctx.fillRect(left, top, width, Math.max(0, y - top));
        else ctx.fillRect(left, y, width, Math.max(0, top + h - y));
        ctx.strokeStyle = "rgba(248,113,113,0.8)";
        ctx.setLineDash([2 * dpr, 3 * dpr]);
        ctx.lineWidth = dpr;
        ctx.beginPath();
        ctx.moveTo(left, y);
        ctx.lineTo(left + width, y);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      for (const ev of events) {
        const x = X(ev.t);
        ctx.strokeStyle = "rgba(255,255,255,0.22)";
        ctx.lineWidth = dpr;
        ctx.setLineDash([1 * dpr, 3 * dpr]);
        ctx.beginPath();
        ctx.moveTo(x, top);
        ctx.lineTo(x, top + h);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      // the lines, each from its own samples
      lines.forEach((l, li) => {
        const stroke = TONES[(l.tone ?? li) % TONES.length];
        if (l.sigma) {
          ctx.fillStyle = "rgba(255,255,255,0.08)";
          let open = false;
          const upper: [number, number][] = [];
          const lower: [number, number][] = [];
          const flush = () => {
            if (upper.length > 1) {
              ctx.beginPath();
              upper.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
              for (let i = lower.length - 1; i >= 0; i--) ctx.lineTo(lower[i][0], lower[i][1]);
              ctx.closePath();
              ctx.fill();
            }
            upper.length = 0;
            lower.length = 0;
          };
          for (let i = 0; i < l.t.length; i++) {
            const v = l.v[i];
            if (v === null) {
              if (open) flush();
              open = false;
              continue;
            }
            open = true;
            upper.push([X(l.t[i]), Y(v + l.sigma)]);
            lower.push([X(l.t[i]), Y(v - l.sigma)]);
          }
          flush();
        }
        ctx.strokeStyle = stroke;
        ctx.lineWidth = (li === 0 ? 1.75 : 1.5) * dpr;
        ctx.lineJoin = "round";
        ctx.lineCap = l.style === "dotted" ? "round" : "butt";
        const base = l.style === "dotted" ? [0.5 * dpr, 3.5 * dpr] : [];
        const held = l.heldFrom ?? Infinity;
        const seg = (dashed: boolean, from: number, to: number) => {
          ctx.setLineDash(dashed ? [6 * dpr, 4 * dpr] : base);
          ctx.beginPath();
          let pen = false;
          for (let i = from; i <= to; i++) {
            const v = l.v[i];
            if (v === null || !Number.isFinite(v)) {
              pen = false;
              continue;
            }
            const x = X(l.t[i]);
            const y = Y(v);
            if (pen) ctx.lineTo(x, y);
            else ctx.moveTo(x, y);
            pen = true;
          }
          ctx.stroke();
        };
        let split = l.t.findIndex((x) => x > held);
        if (split < 0) split = l.t.length;
        seg(false, 0, Math.min(l.t.length - 1, split));
        if (split < l.t.length) seg(true, Math.max(0, split - 1), l.t.length - 1);
        ctx.setLineDash([]);
        // extremes over every sample
        ctx.font = `${10.5 * dpr}px Geist Mono Variable, monospace`;
        for (const [m, up] of [
          [l.max, true],
          [l.min, false],
        ] as const) {
          if (!m) continue;
          const x = X(m.t);
          const y = Y(m.v);
          ctx.fillStyle = stroke;
          ctx.beginPath();
          const s = 3.5 * dpr;
          if (up) {
            ctx.moveTo(x - s, y - s * 2.2);
            ctx.lineTo(x + s, y - s * 2.2);
            ctx.lineTo(x, y - s * 0.6);
          } else {
            ctx.moveTo(x - s, y + s * 2.2);
            ctx.lineTo(x + s, y + s * 2.2);
            ctx.lineTo(x, y + s * 0.6);
          }
          ctx.closePath();
          ctx.fill();
          if (li === 0 || lines.length === 1) {
            const text = `${up ? words.max : words.min} ${nf(m.v)}`;
            const w = ctx.measureText(text).width;
            // beside its mark, on the side with room
            const tx = x + s * 2 + w < left + width ? x + s * 2 : Math.max(left + 2 * dpr, x - s * 2 - w);
            const ty = Math.min(top + h - 4 * dpr, Math.max(top + 11 * dpr, up ? y - s * 0.7 : y + s * 2.4));
            ctx.fillStyle = "rgba(8,8,11,0.78)";
            ctx.fillRect(tx - 3 * dpr, ty - 9.5 * dpr, w + 6 * dpr, 13 * dpr);
            ctx.fillStyle = "#c4c4cc";
            ctx.fillText(text, tx, ty);
          }
        }
      });
      // the clock
      const xc = X(timeRef.current);
      ctx.strokeStyle = "rgba(255,255,255,0.85)";
      ctx.lineWidth = dpr;
      ctx.beginPath();
      ctx.moveTo(xc, top);
      ctx.lineTo(xc, top + h);
      ctx.stroke();
      for (const [li, l] of lines.entries()) {
        const i = nearest(l.t, timeRef.current);
        const v = i >= 0 ? l.v[i] : null;
        if (v === null || v === undefined || Math.abs(l.t[i] - timeRef.current) > (t1 - t0) / 40) continue;
        ctx.fillStyle = TONES[(l.tone ?? li) % TONES.length];
        ctx.beginPath();
        ctx.arc(X(l.t[i]), Y(v), 3 * dpr, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    };

    const axis = {
      stroke: "#a1a1aa",
      grid: { stroke: "rgba(255,255,255,0.05)", width: 1 },
      ticks: { stroke: "rgba(255,255,255,0.1)", width: 1, size: 4 },
      font: "10.5px Geist Mono Variable, monospace",
    };
    const opts: uPlot.Options = {
      width: Math.max(120, el.clientWidth),
      height,
      legend: { show: false },
      cursor: { show: false },
      select: { show: false, left: 0, top: 0, width: 0, height: 0 },
      scales: { x: { time: false, range: [t0, t1] }, y: { range: [lo - pad, hi + pad] } },
      axes: [
        { ...axis, size: 40, splits: (u) => timeSplits(t0, t1, u.bbox.width / (devicePixelRatio || 1)), values: (_u, vals) => vals.map((v) => (v === null ? "" : tf.num(v))), label: tf.word, labelSize: 14, labelFont: "11px Geist Variable, sans-serif" },
        {
          ...axis,
          // as wide as its longest tick label
          size: (_u: uPlot, vals: string[]) => (vals && vals.length ? Math.max(40, Math.max(...vals.map((v) => (v ?? "").length)) * 6.6 + 16) : 58),
          values: (_u, vals) => vals.map((v) => (v === null ? "" : nf(v))),
          label: unit,
          labelSize: 14,
          labelFont: "11px Geist Variable, sans-serif",
        },
      ],
      series: [{}, { stroke: "transparent", points: { show: false } }],
      hooks: { draw: [draw] },
    };
    plot.current?.destroy();
    const u = new uPlot(opts, [
      [t0, t1],
      [null, null],
    ], el);
    plot.current = u;
    const over = u.over;
    let down = false;
    const move = (e: PointerEvent) => {
      if (!onTimeRef.current) return;
      const r = over.getBoundingClientRect();
      onTimeRef.current(u.posToVal(Math.min(r.width, Math.max(0, e.clientX - r.left)), "x"));
    };
    const pd = (e: PointerEvent) => {
      down = true;
      over.setPointerCapture?.(e.pointerId);
      move(e);
    };
    const pm = (e: PointerEvent) => down && move(e);
    const pu = () => (down = false);
    over.addEventListener("pointerdown", pd);
    over.addEventListener("pointermove", pm);
    over.addEventListener("pointerup", pu);
    let lastW = el.clientWidth;
    const ro = new ResizeObserver(() => {
      if (Math.abs(el.clientWidth - lastW) < 1) return;
      lastW = el.clientWidth;
      u.setSize({ width: Math.max(120, el.clientWidth), height });
    });
    ro.observe(el);
    return () => {
      ro.disconnect();
      over.removeEventListener("pointerdown", pd);
      over.removeEventListener("pointermove", pm);
      over.removeEventListener("pointerup", pu);
      u.destroy();
      plot.current = null;
    };
  }, [lines, t0, t1, unit, height, limit, events, waitingLabel, zero, words, locale, tf, digits]);

  // the clock moved: one redraw, no rebuild
  useEffect(() => {
    plot.current?.redraw(false, false);
  }, [time]);

  return <div ref={host} className="ex-chart" role="img" aria-label={ariaLabel} />;
}

const STEPS_S = [0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200, 86400, 172800, 432000, 864000, 2592000];

/** time ticks on round clock steps (1 min, 15 min, 1 h, 1 d...), about one per 90 px */
export function timeSplits(t0: number, t1: number, px: number): number[] {
  const span = t1 - t0;
  if (!(span > 0)) return [t0];
  const want = Math.max(2, Math.floor(px / 90));
  const step = STEPS_S.find((s) => span / s <= want) ?? span / want;
  const out: number[] = [];
  for (let x = Math.ceil(t0 / step) * step; x <= t1 + 1e-9; x += step) out.push(x);
  return out;
}

function nearest(t: number[], x: number): number {
  if (!t.length) return -1;
  let lo = 0;
  let hi = t.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (t[mid] <= x) lo = mid;
    else hi = mid;
  }
  return Math.abs(t[lo] - x) <= Math.abs(t[hi] - x) ? lo : hi;
}
