/**
 * Tornado (E1 sensitivity): each input's low and high effect around the base
 * value, widest on top. Two neutral greys: which side is "low" is data, not a
 * verdict, so it takes no colour.
 */
import { useSettings } from "../../app/settings";
import { formatValue } from "../Readout";

export interface TornadoRow {
  label: string;
  low: number;
  high: number;
}

export function Tornado({ rows, base, unit = "" }: { rows: TornadoRow[]; base: number; unit?: string }) {
  const { locale } = useSettings();
  const sorted = [...rows].sort((a, b) => Math.abs(b.high - b.low) - Math.abs(a.high - a.low));
  const ext = Math.max(...sorted.flatMap((r) => [Math.abs(r.low - base), Math.abs(r.high - base)]), 1e-12);
  const pct = (v: number) => 50 + ((v - base) / ext) * 48;
  return (
    <div className="tornado" role="img" aria-label={sorted.map((r) => `${r.label}: ${formatValue(r.low, locale)} to ${formatValue(r.high, locale)} ${unit}`).join("; ")}>
      {sorted.map((r) => {
        const a = pct(r.low);
        const b = pct(r.high);
        return (
          <div key={r.label} className="tornado-row">
            <span className="tornado-label">{r.label}</span>
            <span className="tornado-track">
              <span className="tornado-bar is-low" style={{ left: `${Math.min(a, 50)}%`, width: `${Math.abs(50 - a)}%` }} />
              <span className="tornado-bar is-high" style={{ left: `${Math.min(b, 50)}%`, width: `${Math.abs(b - 50)}%` }} />
              <span className="tornado-base" />
            </span>
            <span className="tornado-range num">
              {formatValue(r.low, locale, 3)} … {formatValue(r.high, locale, 3)}
            </span>
          </div>
        );
      })}
      <div className="tornado-axis num">
        <span>{formatValue(base - ext, locale, 3)}</span>
        <span>
          {formatValue(base, locale, 3)} {unit}
        </span>
        <span>{formatValue(base + ext, locale, 3)}</span>
      </div>
    </div>
  );
}
