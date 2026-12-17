/**
 * How the explore screens say numbers and times to a person:
 *   - temperatures lead with °C; the catalogue's unit (K) stands beside, small;
 *   - one time unit per run, chosen from its length (s, min, h, d);
 *   - numbers rounded to what they support (±1σ where known), the full
 *     value on hover.
 * Data attributes and assertions keep the service's own numbers (K, s).
 */
import { formatValue } from "../../components";
import type { Locale } from "../../api";

/* ------------------------------------------------------------ time */

const WORDS: Record<Locale, Record<TimeUnit, string>> = {
  en: { s: "s", min: "min", h: "h", d: "d" },
  tr: { s: "sn", min: "dk", h: "sa", d: "g" },
};
export type TimeUnit = "s" | "min" | "h" | "d";
const DIV: Record<TimeUnit, number> = { s: 1, min: 60, h: 3600, d: 86400 };

export interface TimeFmt {
  unit: TimeUnit;
  /** the unit's word, e.g. "min" */
  word: string;
  /** "22.5" in the run's unit */
  num(s: number): string;
  /** "22.5 min" */
  full(s: number): string;
  /** the exact seconds, for a tooltip */
  exact(s: number): string;
}

/** one unit for the whole run, from its length */
export function timeFmt(t0: number, t1: number, locale: Locale): TimeFmt {
  const span = Math.abs(t1 - t0) || 1;
  const unit: TimeUnit = span < 300 ? "s" : span < 5 * 3600 ? "min" : span < 3 * 86400 ? "h" : "d";
  const word = (WORDS[locale] ?? WORDS.en)[unit];
  const scaled = span / DIV[unit];
  const decimals = scaled >= 100 ? 0 : scaled >= 10 ? 1 : scaled >= 1 ? 2 : 3;
  const nf = new Intl.NumberFormat(locale === "tr" ? "tr-TR" : "en-US", { minimumFractionDigits: 0, maximumFractionDigits: decimals });
  const num = (s: number) => (Number.isFinite(s) ? nf.format(s / DIV[unit]) : "–");
  return {
    unit,
    word,
    num,
    full: (s) => `${num(s)} ${word}`,
    exact: (s) => `${formatValue(s, locale, 10)} ${(WORDS[locale] ?? WORDS.en).s}`,
  };
}

/* ------------------------------------------------------------ values */

export interface Shown {
  /** the number as shown (°C for a temperature) */
  v: number;
  unit: string;
  /** the catalogue's unit and value, when converted (e.g. "473.15 K") */
  alt: string | null;
  /** significant digits that the number supports */
  digits: number;
}

export const isTemperature = (unit: string | null | undefined) => unit === "K";
/** a value in the catalogue unit -> the unit a person reads */
export const toShown = (unit: string | null | undefined) => (isTemperature(unit) ? (v: number) => v - 273.15 : (v: number) => v);
export const shownUnit = (unit: string | null | undefined, none: string) => (isTemperature(unit) ? "°C" : unit === null || unit === undefined ? none : unit);

/** significant digits: one decimal for a temperature; to the leading digit of σ when known; else 4 */
export function digitsFor(v: number, unit: string | null | undefined, sigma?: number | null): number {
  const mag = v === 0 || !Number.isFinite(v) ? 0 : Math.floor(Math.log10(Math.abs(v)));
  if (sigma && sigma > 0 && Number.isFinite(sigma)) return Math.max(1, Math.min(10, mag - Math.floor(Math.log10(sigma)) + 1));
  if (isTemperature(unit)) return Math.max(1, Math.min(10, mag + 2));
  return 4;
}

export function shown(v: number, unit: string | null | undefined, locale: Locale, none: string, sigma?: number | null): Shown {
  const temp = isTemperature(unit);
  const x = toShown(unit)(v);
  return {
    v: x,
    unit: shownUnit(unit, none),
    alt: temp ? `${formatValue(v, locale, 6)} K` : null,
    digits: digitsFor(x, temp ? "K" : unit, sigma),
  };
}

export function fmtNum(n: number | null | undefined, locale: Locale, digits = 4): string {
  return n === null || n === undefined ? "–" : formatValue(n, locale, digits);
}

/** a moment as a person reads it, in their language */
export function fmtStamp(iso: string | null | undefined, locale: string): string {
  if (!iso) return "–";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString(locale === "tr" ? "tr-TR" : "en-GB", { dateStyle: "medium", timeStyle: "medium" });
}

/** the full value, every digit the service sent */
export function exact(n: number, locale: Locale): string {
  return new Intl.NumberFormat(locale === "tr" ? "tr-TR" : "en-US", { maximumSignificantDigits: 17 }).format(n);
}
