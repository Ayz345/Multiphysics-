import { STATIONS, type Station } from "../api";

/**
 * Five station dots: 5 px circles 5 px apart; the passed ones
 * .72 white, the one reached white with a soft glow, the ones ahead .18. A
 * live run: the dot reached breathes slowly (1.6 s); with reduced motion it
 * stays still (the reduce-motion switch ends every animation at once).
 */
export function StationDots({ at, live = false, label }: { at: Station | null; live?: boolean; label?: string }) {
  const i = at ? STATIONS.indexOf(at) : -1;
  return (
    <span className={`station-dots ${live ? "is-live" : ""}`} role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true} title={label}>
      {STATIONS.map((s, k) => (
        <span key={s} className={k < i ? "is-done" : k === i ? "is-here" : ""} />
      ))}
    </span>
  );
}
