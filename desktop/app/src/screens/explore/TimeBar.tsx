/**
 * The one time bar along the bottom. A slider (Tab to it): Left/Right one
 * step, Shift ten, PageUp/PageDown a tenth of the run, Home/End, Space plays
 * and pauses. Marks above the track are the run's events (crossings, held
 * answers, a cancellation); grey regions are waiting (before a signal's first
 * answer). Clicking a mark moves the clock there.
 */
import { useRef } from "react";
import { useSettings } from "../../app/settings";
import type { Clock } from "./clock";
import type { TimeFmt } from "./format";

export interface BarMark {
  t: number;
  kind: "crossing" | "held" | "cancelled" | "message" | "extreme";
  label: string;
}

export interface BarRegion {
  from: number;
  to: number;
  label: string;
}

export function TimeBar({ clock, marks, regions, tf }: { clock: Clock; marks: BarMark[]; regions: BarRegion[]; tf: TimeFmt }) {
  const { t } = useSettings();
  const track = useRef<HTMLDivElement>(null);
  const drag = useRef(false);
  const span = clock.t1 - clock.t0 || 1;
  const pct = (x: number) => `${(100 * (x - clock.t0)) / span}%`;

  const at = (clientX: number) => {
    const r = track.current?.getBoundingClientRect();
    if (!r) return;
    clock.set(clock.t0 + (Math.min(r.width, Math.max(0, clientX - r.left)) / r.width) * span);
  };

  const onKey = (e: React.KeyboardEvent) => {
    const big = e.shiftKey ? 10 : 1;
    let handled = true;
    if (e.key === "ArrowRight" || e.key === "ArrowUp") clock.step(big);
    else if (e.key === "ArrowLeft" || e.key === "ArrowDown") clock.step(-big);
    else if (e.key === "PageUp") clock.step(20);
    else if (e.key === "PageDown") clock.step(-20);
    else if (e.key === "Home") clock.set(clock.t0);
    else if (e.key === "End") clock.set(clock.t1);
    else if (e.key === " " || e.key === "k") clock.toggle();
    else handled = false;
    if (handled) {
      e.preventDefault();
      e.stopPropagation();
      if (e.key !== " " && e.key !== "k") clock.pause();
    }
  };

  return (
    <div className="ex-timebar" data-playing={clock.playing || undefined}>
      <button type="button" className="ex-play" aria-label={clock.playing ? t("explore.clock.pause") : t("explore.clock.play")} onClick={clock.toggle}>
        {clock.playing ? (
          <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
            <rect x="2" y="1.5" width="2.6" height="9" rx="0.8" fill="currentColor" />
            <rect x="7.4" y="1.5" width="2.6" height="9" rx="0.8" fill="currentColor" />
          </svg>
        ) : (
          <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
            <path d="M3 1.6 L10.4 6 L3 10.4 Z" fill="currentColor" />
          </svg>
        )}
      </button>
      <span className="ex-time num" title={tf.exact(clock.t)} data-time={clock.t}>
        {tf.full(clock.t)}
      </span>
      <div className="ex-track-wrap">
        <div className="ex-marks" aria-hidden="true">
          {marks.map((m, i) => (
            <button
              key={`${m.kind}-${i}`}
              type="button"
              tabIndex={-1}
              className={`ex-mark ex-mark-${m.kind}`}
              style={{ left: pct(m.t) }}
              title={`${m.label} · ${tf.full(m.t)}`}
              onClick={() => {
                clock.pause();
                clock.set(m.t);
              }}
            />
          ))}
        </div>
        <div
          ref={track}
          className="ex-track"
          role="slider"
          tabIndex={0}
          aria-label={t("explore.clock.label")}
          aria-valuemin={clock.t0}
          aria-valuemax={clock.t1}
          aria-valuenow={clock.t}
          aria-valuetext={tf.full(clock.t)}
          onKeyDown={onKey}
          onPointerDown={(e) => {
            drag.current = true;
            (e.target as HTMLElement).setPointerCapture?.(e.pointerId);
            clock.pause();
            at(e.clientX);
          }}
          onPointerMove={(e) => drag.current && at(e.clientX)}
          onPointerUp={() => (drag.current = false)}
          onPointerCancel={() => (drag.current = false)}
        >
          <div className="ex-track-line" />
          {regions.map((r, i) => (
            <div key={i} className="ex-track-wait" style={{ left: pct(r.from), width: `${(100 * (r.to - r.from)) / span}%` }} title={r.label} />
          ))}
          <div className="ex-track-fill" style={{ width: pct(clock.t) }} />
          <div className="ex-thumb" style={{ left: pct(clock.t) }} />
        </div>
        <div className="ex-track-ends num" aria-hidden="true">
          <span>{tf.full(clock.t0)}</span>
          {regions.length ? <span className="ex-wait-word">{regions[0].label}</span> : null}
          <span>{tf.full(clock.t1)}</span>
        </div>
      </div>
      <span className="ex-keys" aria-hidden="true">
        <kbd>←</kbd>
        <kbd>→</kbd>
        <kbd>Space</kbd>
      </span>
    </div>
  );
}
