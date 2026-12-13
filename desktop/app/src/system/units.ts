/**
 * Simple "number with unit" parsing for typed values like "800 C", "12,5 cm", "0.4m".
 * Returns the number and, if the user typed one, the canonical unit.
 */

const ALIASES: Record<string, string> = {
  mm: "mm",
  millimeter: "mm",
  millimetre: "mm",
  milimetre: "mm",
  cm: "cm",
  centimeter: "cm",
  centimetre: "cm",
  santimetre: "cm",
  m: "m",
  meter: "m",
  metre: "m",
  metres: "m",
  meters: "m",
  "°c": "°C",
  c: "°C",
  degc: "°C",
  "º c": "°C",
  celsius: "°C",
  k: "K",
  kelvin: "K",
  s: "s",
  sec: "s",
  sn: "s",
  min: "min",
  minute: "min",
  minutes: "min",
  dk: "min",
  dakika: "min",
  h: "h",
  hr: "h",
  hour: "h",
  hours: "h",
  sa: "h",
  saat: "h",
  d: "d",
  day: "d",
  days: "d",
  gün: "d",
  gun: "d",
  y: "y",
  yr: "y",
  year: "y",
  yıl: "y",
  w: "W",
  kw: "kW",
  pa: "Pa",
  kpa: "kPa",
  mpa: "MPa",
  bar: "bar",
  atm: "atm",
};

export interface ParsedValue {
  /** null while the text is not a number yet */
  value: number | null;
  /** canonical unit typed by the user, if allowed here */
  unit: string | null;
  /** the unit text typed when it is not one of `allowed` */
  unknownUnit: string | null;
}

const RE = /^\s*([-+]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:e[-+]?\d+)?)\s*(.*?)\s*$/i;

export function parseNumberWithUnit(raw: string, allowed: readonly string[]): ParsedValue {
  const m = RE.exec(raw);
  if (!m) return { value: null, unit: null, unknownUnit: raw.trim() ? raw.trim() : null };
  const value = Number(m[1].replace(",", "."));
  const unitText = m[2];
  if (!unitText) return { value: Number.isFinite(value) ? value : null, unit: null, unknownUnit: null };
  const norm = unitText.toLowerCase().replace(/º/g, "°").replace(/\s+/g, " ");
  const alias = ALIASES[norm] ?? ALIASES[norm.replace(/\s/g, "")] ?? null;
  // the service's ids for a day and a year are "day" and "year" (the aliases say d, y)
  const canon = [alias, alias ? LONG[alias] : null, allowed.find((u) => u.toLowerCase() === norm) ?? null].find((c) => c && allowed.includes(c)) ?? null;
  if (canon) return { value, unit: canon, unknownUnit: null };
  return { value, unit: null, unknownUnit: unitText };
}

const LONG: Record<string, string> = { d: "day", y: "year" };

/** what one unit is in its dimension's base (the service's unit ids and the window's signs) */
const SCALE: Record<string, [string, number]> = {
  mm: ["length", 1e-3],
  cm: ["length", 1e-2],
  m: ["length", 1],
  km: ["length", 1e3],
  s: ["time", 1],
  min: ["time", 60],
  h: ["time", 3600],
  d: ["time", 86400],
  day: ["time", 86400],
  W: ["power", 1],
  kW: ["power", 1e3],
  MW: ["power", 1e6],
  Pa: ["pressure", 1],
  kPa: ["pressure", 1e3],
  MPa: ["pressure", 1e6],
  GPa: ["pressure", 1e9],
  bar: ["pressure", 1e5],
  atm: ["pressure", 101325],
  g: ["mass", 1e-3],
  kg: ["mass", 1],
};
const KELVIN_AT: Record<string, number> = { C: 273.15, "°C": 273.15, K: 0 };

/**
 * A number said in one unit, said in another of the same quantity (1 h -> 60 min, 20 °C -> 293.15 K),
 * to 12 significant digits; null when the two are not known to measure the same thing.
 */
export function convertUnit(value: number, from: string | null | undefined, to: string | null | undefined): number | null {
  if (!from || !to) return null;
  if (from === to) return value;
  if (from in KELVIN_AT && to in KELVIN_AT) return +(value + KELVIN_AT[from] - KELVIN_AT[to]).toPrecision(12);
  const a = SCALE[from];
  const b = SCALE[to];
  if (!a || !b || a[0] !== b[0]) return null;
  return +((value * a[1]) / b[1]).toPrecision(12);
}

/** a box's text that does not read as a number (with one of `allowed` units, when it has a unit) */
export function unreadable(text: string, allowed: readonly string[]): boolean {
  if (!text.trim()) return false;
  const p = parseNumberWithUnit(text, allowed);
  return p.value === null || p.unknownUnit !== null;
}

/** Text shown after a commit: the number only (the unit moves to the unit switch). */
export function numberText(raw: string): string {
  const m = RE.exec(raw);
  return m ? m[1] : raw;
}
