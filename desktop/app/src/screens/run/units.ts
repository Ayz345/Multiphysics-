/**
 * Units a person reads. The service answers in the catalogue's unit (K, Pa,
 * W, J, s); the Answer leads with the unit a person uses for that quantity
 * and keeps the catalogue's small beside it, at full precision in the Detail
 * drawer and on hover.
 *
 *   temperature (K)  -> °C (a limit: the unit it was typed in, goal.limit.shown_unit)
 *   Pa, W, J         -> the prefix that reads the run's numbers best (kPa, MPa, kW ...)
 *   anything else    -> as the catalogue has it
 *
 * Defined factors only, as the service's own display table (units.py).
 * A value converts with scale and offset; a difference (a margin, a spread,
 * a band) with the scale alone.
 */
import { formatValue } from "../../components";

export interface DisplayUnit {
  unit: string;
  /** catalogue = shown * scale + offset */
  scale: number;
  offset: number;
  /** the catalogue unit, said small beside */
  catalogue: string;
}

const PREFIXED: Record<string, [string, number][]> = {
  Pa: [["Pa", 1], ["kPa", 1e3], ["MPa", 1e6], ["GPa", 1e9]],
  W: [["W", 1], ["kW", 1e3], ["MW", 1e6]],
  J: [["J", 1], ["kJ", 1e3], ["MJ", 1e6]],
  "W/m2": [["W/m2", 1], ["kW/m2", 1e3], ["MW/m2", 1e6]],
};

/** the unit to lead with for numbers of this size in `catalogue` */
export function displayUnit(catalogue: string | null | undefined, magnitude?: number | null): DisplayUnit {
  const cat = catalogue ?? "";
  if (cat === "K") return { unit: "°C", scale: 1, offset: 273.15, catalogue: cat };
  const rows = PREFIXED[cat];
  if (rows && magnitude !== null && magnitude !== undefined && Number.isFinite(magnitude)) {
    const a = Math.abs(magnitude);
    let pick = rows[0];
    for (const r of rows) if (a >= r[1]) pick = r;
    return { unit: pick[0], scale: pick[1], offset: 0, catalogue: cat };
  }
  return { unit: cat, scale: 1, offset: 0, catalogue: cat };
}

export const same = (du: DisplayUnit) => du.unit === du.catalogue;
export const toShown = (v: number, du: DisplayUnit) => (v - du.offset) / du.scale;
export const deltaShown = (v: number, du: DisplayUnit) => v / du.scale;

/**
 * A number rounded to what it supports: four significant figures, and never
 * finer than 0.01 of the unit shown (a temperature of 110.0000001 °C reads 110).
 */
export function readable(v: number, locale: string, digits = 4): string {
  if (!Number.isFinite(v)) return "–";
  const a = Math.abs(v);
  if (a >= 1e-2 && a < 1e7) {
    const step = Math.max(Math.pow(10, Math.floor(Math.log10(a)) - digits + 1), 0.01);
    return formatValue(Math.round(v / step) * step, locale, digits);
  }
  return formatValue(v, locale, digits);
}

/** "110 °C" (a value) or "10 °C" (a difference), in the unit shown */
export function shown(v: number | null | undefined, du: DisplayUnit, locale: string, kind: "value" | "delta" = "value", digits = 4): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  const x = kind === "value" ? toShown(v, du) : deltaShown(v, du);
  return `${readable(x, locale, digits)}${du.unit ? ` ${du.unit}` : ""}`;
}

/** the catalogue's own figure, small beside: "383.15 K" (full precision to 6 figures) */
export function catalogue(v: number | null | undefined, du: DisplayUnit, locale: string, digits = 6): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "";
  return `${formatValue(v, locale, digits)}${du.catalogue ? ` ${du.catalogue}` : ""}`;
}

/* ------------------------------------------------------------ time axes */

export interface TimeUnit {
  unit: "s" | "min" | "h" | "d" | "y";
  seconds: number;
}

const TIMES: TimeUnit[] = [
  { unit: "y", seconds: 365.25 * 86400 },
  { unit: "d", seconds: 86400 },
  { unit: "h", seconds: 3600 },
  { unit: "min", seconds: 60 },
  { unit: "s", seconds: 1 },
];

/** the unit a run of this length reads in: never seconds in the tens of thousands */
export function timeUnit(endSeconds: number | null | undefined): TimeUnit {
  const e = Math.abs(endSeconds ?? 0);
  if (e >= 3 * 365.25 * 86400) return TIMES[0];
  if (e >= 3 * 86400) return TIMES[1];
  if (e >= 3 * 3600) return TIMES[2];
  if (e >= 180) return TIMES[3];
  return TIMES[4];
}
