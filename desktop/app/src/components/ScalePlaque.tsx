import { scaleGradient } from "../stage/colorScale";

/**
 * The value scale as a plaque's last lines: what the colour
 * is ("temperature, at 2 h") and one row: the lowest, a 96 px plasma bar, the
 * highest and the unit. Home's plaque and the Answer's scale plaque are this
 * same part. Every figure is passed in already formatted from a real call.
 */
export function ScaleLines({ title, min, max, unit }: { title: string; min: string; max: string; unit: string }) {
  return (
    <span className="scale-lines">
      {title ? <span className="scale-lines-q">{title}</span> : null}
      <span className="scale-lines-row num">
        <span>{min}</span>
        <span className="scale-lines-bar" style={{ background: scaleGradient() }} aria-hidden="true" />
        <span>
          {max}
          {unit ? <span className="scale-lines-unit">{` ${unit}`}</span> : null}
        </span>
      </span>
    </span>
  );
}
