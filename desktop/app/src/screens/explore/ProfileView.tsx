/**
 * A 1-D profile (a body's cells, 0-1 along its axis): the steps at the clock's
 * time with their true widths, and the carpet of the whole history (time
 * across, position up, colour the value on the one value scale, its range the
 * whole run's). Canvas, drawn when the data or the clock change, never in a loop.
 */
import { useEffect, useMemo, useRef } from "react";
import { useSettings } from "../../app/settings";
import { scaleGradient, scaleHex } from "../../stage/colorScale";
import { call, useAsk, type ProfileData, type ProfileStep } from "./data";
import { digitsFor, fmtNum, shownUnit, toShown, type TimeFmt } from "./format";
import { Value } from "./Value";

interface Props {
  folder: string;
  name: string;
  label: string;
  t0: number;
  t1: number;
  time: number;
  tf: TimeFmt;
  onTime(t: number): void;
  prov(at: number): { source: string; detail?: string };
}

export function ProfileView({ folder, name, label, t0, t1, time, tf, onTime, prov }: Props) {
  const { t, locale } = useSettings();
  const got = useAsk(() => call<ProfileData>(folder, "result.profile", { signal: name, max_steps: 200 }), [folder, name]);
  const raw = got.data;
  const unit = raw?.unit ?? null;
  // drawn in the unit a person reads (°C for a temperature); the service's numbers stay in the readout's hover
  const p = useMemo(() => {
    if (!raw) return null;
    const c = toShown(raw.unit);
    return {
      ...raw,
      steps: raw.steps.map((s) => ({ ...s, values: s.values.map(c) })),
      carpet: { ...raw.carpet, values: raw.carpet.values.map((r) => r.map(c)) },
    };
  }, [raw]);
  const shownU = shownUnit(unit, t("explore.unit.none"));
  const range = useMemo(() => {
    if (!p) return null;
    let lo = Infinity;
    let hi = -Infinity;
    for (const row of p.carpet.values) for (const v of row) if (Number.isFinite(v)) (lo = Math.min(lo, v)), (hi = Math.max(hi, v));
    return Number.isFinite(lo) ? { lo, hi: hi > lo ? hi : lo + 1 } : null;
  }, [p]);
  // the recorded step at or before the clock (a profile is not interpolated)
  const step = useMemo(() => {
    if (!p || !p.steps.length) return null;
    let k = 0;
    for (let i = 0; i < p.steps.length; i++) if (p.steps[i].t <= time + 1e-9) k = i;
    return p.steps[k];
  }, [p, time]);

  if (got.error) return <p className="ex-said">{got.error}</p>;
  if (!p || !raw || !range || !step) return <p className="ex-quiet">{t("explore.loading.profile")}</p>;
  const hottest = step.values.reduce((a, v, i) => (v > step.values[a] ? i : a), 0);
  const rawStep = raw.steps[p.steps.indexOf(step)];
  const digits = digitsFor(range.hi, unit);

  return (
    <section className="ex-view ex-profile" aria-label={label} data-profile={name}>
      <header className="ex-view-head">
        <span className="ex-view-title">{label}</span>
        <span className="ex-view-sub num">
          {t("explore.profile.at", { t: tf.full(step.t) })} · {t("explore.profile.of", { n: p.steps.length, of: p.of })}
        </span>
      </header>
      <Steps step={step} range={range} unit={shownU} digits={digits} axisWord={t("explore.profile.axis", { axis: step.axis })} />
      <p className="ex-readline">
        <span className="ex-k">{t("explore.profile.highest")}</span>
        <Value v={rawStep.values[hottest]} unit={unit} prov={prov(step.t)} />
        <span className="ex-k num">
          {t("explore.profile.cell", { n: hottest + 1, from: fmtNum(step.edges[hottest], locale, 3), to: fmtNum(step.edges[hottest] + step.widths[hottest], locale, 3) })}
        </span>
      </p>
      <Carpet p={p} range={range} t0={t0} t1={t1} time={time} onTime={onTime} label={t("explore.profile.carpet")} />
      <div className="ex-ramp-row num">
        <span>{fmtNum(range.lo, locale, digits)}</span>
        <span className="ex-ramp" style={{ background: scaleGradient() }} />
        <span>
          {fmtNum(range.hi, locale, digits)} {shownU}
        </span>
      </div>
    </section>
  );
}

function useCanvas(draw: (ctx: CanvasRenderingContext2D, w: number, h: number) => void, deps: unknown[]) {
  const ref = useRef<HTMLCanvasElement>(null);
  const drawRef = useRef(draw);
  drawRef.current = draw;
  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const paint = () => {
      const dpr = devicePixelRatio || 1;
      const w = c.clientWidth;
      const h = c.clientHeight;
      if (c.width !== Math.round(w * dpr)) c.width = Math.round(w * dpr);
      if (c.height !== Math.round(h * dpr)) c.height = Math.round(h * dpr);
      const ctx = c.getContext("2d");
      if (!ctx) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      drawRef.current(ctx, w, h);
    };
    paint();
    let lastW = c.clientWidth;
    const ro = new ResizeObserver(() => {
      if (Math.abs(c.clientWidth - lastW) < 1) return;
      lastW = c.clientWidth;
      paint();
    });
    ro.observe(c);
    return () => ro.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return ref;
}

function Steps({ step, range, unit, digits, axisWord }: { step: ProfileStep; range: { lo: number; hi: number }; unit: string; digits: number; axisWord: string }) {
  const { locale } = useSettings();
  const ref = useCanvas(
    (ctx, w, h) => {
      const L = 52;
      const R = 6;
      const T = 6;
      const B = 18;
      const X = (x: number) => L + x * (w - L - R);
      const Y = (v: number) => T + (1 - (v - range.lo) / (range.hi - range.lo)) * (h - T - B);
      ctx.strokeStyle = "rgba(255,255,255,0.08)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(L, T);
      ctx.lineTo(L, h - B);
      ctx.lineTo(w - R, h - B);
      ctx.stroke();
      ctx.fillStyle = "#a1a1aa";
      ctx.font = "10.5px Geist Mono Variable, monospace";
      ctx.textAlign = "right";
      ctx.fillText(fmtNum(range.hi, locale, digits), L - 6, T + 8);
      ctx.fillText(fmtNum(range.lo, locale, digits), L - 6, h - B);
      ctx.fillText(unit, L - 6, (T + h - B) / 2 + 4);
      ctx.textAlign = "left";
      ctx.fillText("0", L, h - 4);
      ctx.textAlign = "right";
      ctx.fillText("1", w - R, h - 4);
      ctx.textAlign = "center";
      ctx.font = "11px Geist Variable, sans-serif";
      ctx.fillText(axisWord, (L + w - R) / 2, h - 4);
      ctx.textAlign = "left";
      // each cell as wide as it is
      ctx.strokeStyle = "#f4f4f5";
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      for (let i = 0; i < step.values.length; i++) {
        const x0 = X(step.edges[i]);
        const x1 = X(step.edges[i] + step.widths[i]);
        const y = Y(step.values[i]);
        if (i === 0) ctx.moveTo(x0, y);
        else ctx.lineTo(x0, y);
        ctx.lineTo(x1, y);
      }
      ctx.stroke();
      // cell boundaries, faint
      ctx.fillStyle = "rgba(255,255,255,0.18)";
      for (let i = 0; i <= step.values.length; i++) {
        const e = i < step.values.length ? step.edges[i] : step.edges[i - 1] + step.widths[i - 1];
        ctx.fillRect(X(e), h - B, 1, 3);
      }
    },
    [step, range, unit, digits, axisWord, locale],
  );
  return <canvas ref={ref} className="ex-steps" aria-hidden="true" />;
}

function Carpet({ p, range, t0, t1, time, onTime, label }: { p: ProfileData; range: { lo: number; hi: number }; t0: number; t1: number; time: number; onTime(t: number): void; label: string }) {
  const L = 52;
  const R = 6;
  const ref = useCanvas(
    (ctx, w, h) => {
      const T = 2;
      const B = 2;
      const X = (t: number) => L + ((t - t0) / (t1 - t0 || 1)) * (w - L - R);
      const Y = (x: number) => T + (1 - x) * (h - T - B);
      const times = p.carpet.times;
      for (let k = 0; k < times.length; k++) {
        const xa = X(times[k]);
        const xb = k + 1 < times.length ? X(times[k + 1]) : X(t1);
        const edges = p.carpet.edges ?? p.steps[k].edges;
        const widths = p.steps[k].widths;
        const row = p.carpet.values[k];
        for (let i = 0; i < row.length; i++) {
          const e0 = edges[i];
          const e1 = edges[i] + widths[i];
          ctx.fillStyle = scaleHex((row[i] - range.lo) / (range.hi - range.lo));
          const ya = Y(e1);
          const yb = Y(e0);
          ctx.fillRect(Math.floor(xa), Math.floor(ya), Math.ceil(xb - xa) + 1, Math.ceil(yb - ya) + 1);
        }
      }
      ctx.fillStyle = "#a1a1aa";
      ctx.font = "10.5px Geist Mono Variable, monospace";
      ctx.textAlign = "right";
      ctx.fillText("1", L - 6, T + 9);
      ctx.fillText("0", L - 6, h - B);
      ctx.textAlign = "left";
      const xc = X(time);
      ctx.strokeStyle = "rgba(255,255,255,0.9)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(xc, T);
      ctx.lineTo(xc, h - B);
      ctx.stroke();
    },
    [p, range, t0, t1, time],
  );
  const drag = useRef(false);
  const at = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const f = Math.min(1, Math.max(0, (e.clientX - r.left - L) / (r.width - L - R)));
    onTime(t0 + f * (t1 - t0));
  };
  return (
    <canvas
      ref={ref}
      className="ex-carpet"
      role="img"
      aria-label={label}
      onPointerDown={(e) => {
        drag.current = true;
        e.currentTarget.setPointerCapture(e.pointerId);
        at(e);
      }}
      onPointerMove={(e) => drag.current && at(e)}
      onPointerUp={() => (drag.current = false)}
    />
  );
}
