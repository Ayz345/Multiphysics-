/**
 * Display units, as the service hands them (`display_units` on a quantity, a
 * load, a limit's candidates, the schedule): a number typed in `unit` is
 * `typed * scale + offset` in the catalogue unit the study stores. The service
 * converts what is sent with a `unit`; these helpers only show stored numbers
 * in the unit the person reads them in. A temperature reads in °C first, K one
 * tap away (as A4 does); other quantities in the unit that reads best.
 */
import { formatValue } from "../../components";

export interface DisplayUnit {
  unit: string;
  scale: number;
  offset: number;
  catalogue_unit: string;
}

export const toDisplay = (v: number, du: DisplayUnit) => (v - du.offset) / du.scale;
export const toCatalogue = (v: number, du: DisplayUnit) => v * du.scale + du.offset;

/** a catalogue unit's own row, when the service gave none */
export function bare(unit: string): DisplayUnit[] {
  return [{ unit, scale: 1, offset: 0, catalogue_unit: unit }];
}

/** the unit a stored value is first shown in: °C for a temperature, else the one where it reads 1-1000 */
export function preferredUnit(units: DisplayUnit[], value: number | null | undefined): DisplayUnit {
  if (!units.length) return { unit: "", scale: 1, offset: 0, catalogue_unit: "" };
  const c = units.find((u) => u.unit === "°C");
  if (c) return c;
  if (value === null || value === undefined || value === 0) return units[0];
  const fit = units.filter((u) => u.offset === 0).find((u) => {
    const a = Math.abs(value / u.scale);
    return a >= 1 && a < 1000;
  });
  return fit ?? units[0];
}

/** "1 073.15 K" as the person reads it: "800 °C" */
export function shown(value: number | null | undefined, du: DisplayUnit, locale: string, digits = 6): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "–";
  const v = toDisplay(value, du);
  return `${formatValue(+v.toPrecision(digits), locale, digits)}${du.unit ? ` ${du.unit}` : ""}`;
}

/** a number typed in one display unit, read in another */
export function convert(value: number, from: DisplayUnit, to: DisplayUnit): number {
  return +toDisplay(toCatalogue(value, from), to).toPrecision(10);
}
