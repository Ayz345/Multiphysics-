/**
 * The limit: a horizontal scale with a draggable marker; the bad
 * side is tinted (a verdict colour, so it is allowed: colour is data). Ghost
 * marks stand where the material or the catalogue puts a limit; a click takes
 * one. A ghost that is only a placeholder carries a yellow dot (warning).
 * The same line returns on E1's chart in the same place.
 */
import { useRef, type KeyboardEvent, type PointerEvent } from "react";
import { useSettings } from "../app/settings";
import { formatValue } from "./Readout";

export type Sense = "not_above" | "not_below";

export interface LimitGhost {
  value: number;
  label: string;
  /** the full name on hover (B3.name.*), when the label on the line is short */
  title?: string;
  placeholder?: boolean;
}

interface Props {
  label: string;
  min: number;
  max: number;
  value: number | null;
  sense: Sense;
  unit: string;
  ghosts?: LimitGhost[];
  onChange(v: number): void;
  onSense?(s: Sense): void;
  step?: number;
}

export function LimitLine({ label, min, max, value, sense, unit, ghosts = [], onChange, onSense, step }: Props) {
  const { t, locale } = useSettings();
  const track = useRef<HTMLDivElement>(null);
  const span = max - min || 1;
  const pct = (v: number) => Math.min(100, Math.max(0, ((v - min) / span) * 100));
  const at = value ?? (min + max) / 2;
  const fromX = (clientX: number) => {
    const r = track.current!.getBoundingClientRect();
    const k = Math.min(1, Math.max(0, (clientX - r.left) / r.width));
    const raw = min + k * span;
    const st = step ?? niceStep(span / 200);
    return Math.round(raw / st) * st;
  };
  const onDown = (e: PointerEvent<HTMLDivElement>) => {
    (e.target as Element).setPointerCapture(e.pointerId);
    onChange(fromX(e.clientX));
  };
  const onMove = (e: PointerEvent<HTMLDivElement>) => {
    if (e.buttons & 1) onChange(fromX(e.clientX));
  };
  const onKey = (e: KeyboardEvent) => {
    const st = step ?? niceStep(span / 100);
    const big = e.shiftKey ? 10 : 1;
    if (e.key === "ArrowRight" || e.key === "ArrowUp") onChange(Math.min(max, at + st * big));
    else if (e.key === "ArrowLeft" || e.key === "ArrowDown") onChange(Math.max(min, at - st * big));
    else if (e.key === "Home") onChange(min);
    else if (e.key === "End") onChange(max);
    else return;
    e.preventDefault();
  };
  const badLeft = sense === "not_below";
  const p = pct(at);
  // two marks closer than a label's width never share a row: the later one steps down (left to right, nearest first)
  const rows = (() => {
    const order = ghosts.map((g, i) => ({ i, p: pct(g.value) })).sort((a, b) => a.p - b.p);
    const out: number[] = new Array(ghosts.length).fill(0);
    const lastAt: number[] = [];
    for (const { i, p } of order) {
      let r = 0;
      while (lastAt[r] !== undefined && p - lastAt[r] < 16) r++;
      lastAt[r] = p;
      out[i] = r;
    }
    return out;
  })();
  return (
    <div className="limit">
      {onSense ? (
        <div className="segmented limit-sense" role="radiogroup" aria-label={label}>
          {(["not_above", "not_below"] as Sense[]).map((s) => (
            <button key={s} type="button" role="radio" aria-checked={s === sense} className={`seg ${s === sense ? "is-on" : ""}`} onClick={() => onSense(s)}>
              {t(s === "not_above" ? "limit.not_above" : "limit.not_below")}
            </button>
          ))}
        </div>
      ) : null}
      <div className={`limit-track ${rows.some((r) => r > 0) ? "has-rows" : ""}`} ref={track} onPointerDown={onDown} onPointerMove={onMove}>
        <div className="limit-bad" style={badLeft ? { left: 0, width: `${p}%` } : { left: `${p}%`, right: 0 }} title={t("limit.bad_side")} />
        <div className="limit-axis" />
        {ghosts.map((g, i) => (
          <button
            key={`${g.label}-${g.value}`}
            type="button"
            className={`limit-ghost ${g.placeholder ? "is-placeholder" : ""}`}
            style={{ left: `${pct(g.value)}%`, ["--row" as string]: rows[i] }}
            onPointerDown={(e) => e.stopPropagation()}
            onClick={() => onChange(g.value)}
            title={`${g.title ?? g.label}: ${formatValue(g.value, locale)} ${unit}${g.placeholder ? ` (${t("limit.placeholder")})` : ""}`}
          >
            <span className="limit-ghost-tick" />
            <span className="limit-ghost-label">{g.label}</span>
          </button>
        ))}
        <div
          className="limit-marker"
          role="slider"
          tabIndex={0}
          aria-label={label}
          aria-valuemin={min}
          aria-valuemax={max}
          aria-valuenow={at}
          aria-valuetext={`${formatValue(at, locale)} ${unit}`}
          style={{ left: `${p}%` }}
          onKeyDown={onKey}
        >
          <span className="limit-marker-value num">
            {formatValue(at, locale)} <span className="limit-unit">{unit}</span>
          </span>
        </div>
      </div>
      <div className="limit-ends num">
        <span>{formatValue(min, locale)}</span>
        <span>{formatValue(max, locale)}</span>
      </div>
    </div>
  );
}

function niceStep(x: number): number {
  const p = Math.pow(10, Math.floor(Math.log10(Math.max(x, 1e-12))));
  const m = x / p;
  return (m < 1.5 ? 1 : m < 3.5 ? 2 : m < 7.5 ? 5 : 10) * p;
}
