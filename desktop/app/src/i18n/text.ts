/**
 * Showing a service Text ({key, text, source, args?, plural?}).
 *
 * - source "core" (the catalogue's own words) and "study" (the person's): verbatim.
 * - source "app": translated by key. A counted sentence (`plural: {of, count}`)
 *   takes the form the locale's own plural rule picks (`<of>.one` / `<of>.other`),
 *   not the English one. The template is filled from `args` (the values the
 *   service said it with); a placeholder that is a Python expression rather than
 *   a name (`{len(found)}`, `{total:.4g}`) takes its value as the English text
 *   rendered it, read back by matching the English template. The app may name a
 *   value itself (`over`: the quantity by its own name table, say).
 *   If anything cannot be filled, the English text is shown: never a broken line.
 * - English with nothing overridden is the service's own rendering, as it came.
 */
import type { Json, Locale, Txt } from "../api/types";
import { serviceEn as serviceOwnEn } from "./en/service";
import { thoughtServiceEn } from "./en/thoughtService";
import { serviceTr } from "./tr/service";
import { thoughtServiceTr } from "./tr/thoughtService";
import { catalogueWordsTr } from "./tr/words";
import { tables as appTables } from "./index";
import { materialName } from "./materials";

// the service's table and the thought cards' keys (PROTOCOL.md "Thought cards"), one table per language
const serviceEn: Record<string, string> = { ...thoughtServiceEn, ...serviceOwnEn };
const tables: Record<Locale, Record<string, string>> = { en: serviceEn, tr: { ...thoughtServiceTr, ...serviceTr } };
const PH = /\{([^{}]+)\}/g;
const HAS_PH = /\{[^{}]+\}/;
const NAME = /^([A-Za-z_]\w*)(?:!([rs]))?$/;
const cache = new Map<string, RegExp | null>();

/** A value the app puts in itself; a function is told whether it opens the sentence (capitalised there). */
export type TextValue = string | number | ((atStart: boolean) => string);
export type TextOverrides = Record<string, TextValue>;

function templateRegex(tpl: string): RegExp | null {
  if (cache.has(tpl)) return cache.get(tpl)!;
  let re: RegExp | null = null;
  try {
    const parts = tpl.split(PH); // literal, name, literal, name, ...
    let src = "^";
    for (let i = 0; i < parts.length; i++) src += i % 2 === 0 ? parts[i].replace(/[.*+?^${}()|[\]\\]/g, "\\$&") : "([\\s\\S]*?)";
    re = new RegExp(src + "$");
  } catch {
    re = null;
  }
  cache.set(tpl, re);
  return re;
}

/** the values the English text was said with, by placeholder expression (null: it does not match) */
function readBack(english: string | undefined, text: string): Map<string, string> | null {
  if (!english) return null;
  const re = templateRegex(english);
  const m = re?.exec(text);
  if (!m) return null;
  const names = [...english.matchAll(PH)].map((x) => x[1]);
  const out = new Map<string, string>();
  names.forEach((n, i) => {
    if (!out.has(n)) out.set(n, m[i + 1]);
  });
  return out;
}

/** a value as Python's str() / repr() writes it (the service's templates are str.format) */
function py(v: Json, repr: boolean): string {
  if (v === null) return "None";
  if (v === true) return "True";
  if (v === false) return "False";
  if (typeof v === "string") return repr ? `'${v.replace(/\\/g, "\\\\").replace(/'/g, "\\'")}'` : v;
  return typeof v === "number" ? String(v) : JSON.stringify(v);
}

let rules: Partial<Record<Locale, Intl.PluralRules>> = {};
function pluralForm(locale: Locale, count: number): string {
  try {
    rules[locale] ??= new Intl.PluralRules(locale);
    return rules[locale]!.select(count);
  } catch {
    rules = {};
    return count === 1 ? "one" : "other";
  }
}

function capitalise(s: string, locale: Locale): string {
  return s ? s[0].toLocaleUpperCase(locale) + s.slice(1) : s;
}

/**
 * The quantity namer (quantities.ts registers quantityPhrase here, so this file
 * imports nothing from the api): a Text whose args carry `quantity_id` names its
 * {quantity} through the app's own name table, in every language. The service's
 * English name (or a help sentence) never stands in for the name.
 */
let namer: ((id: string, locale: Locale) => (atStart: boolean) => string) | null = null;
export function setQuantityNamer(fn: typeof namer): void {
  namer = fn;
}

export function translateText(t: Txt | null | undefined, locale: Locale, over?: TextOverrides): string {
  if (!t) return "";
  // a short catalogue label that is a word of the question flow (a study kind, a load, a rigor
  // level: i18n/tr/words.ts) is said in the window's language; longer catalogue sentences stay
  if (t.source === "core" && locale === "tr" && catalogueWordsTr[t.text]) return catalogueWordsTr[t.text];
  if (t.source !== "app" || !t.key) return t.text;
  const qid = t.args?.quantity_id;
  if (namer && typeof qid === "string" && qid && !(over && "quantity" in over)) over = { ...over, quantity: namer(qid, locale) };
  if (locale === "en" && !over && !(t.args && thoughtServiceEn[t.key])) return t.text;
  const table = tables[locale] ?? serviceEn;
  // the locale's own form of a counted sentence
  let key = t.key;
  if (t.plural && typeof t.plural.count === "number") {
    const own = `${t.plural.of}.${pluralForm(locale, t.plural.count)}`;
    if (table[own]) key = own;
    else if (!table[key] && table[t.plural.of]) key = t.plural.of;
  }
  const target = table[key];
  if (!target) return t.text;
  if (!HAS_PH.test(target)) return target;
  const said = readBack(serviceEn[t.key], t.text);
  const args = t.args ?? {};
  let failed = false;
  const out = target.replace(PH, (whole, expr: string, offset: number) => {
    const m = NAME.exec(expr);
    if (m && over && m[1] in over) {
      const v = over[m[1]];
      return typeof v === "function" ? v(offset === 0) : String(v);
    }
    // a string said plainly is exactly its arg (reading it back can split "heat in fuel in Fuel" wrongly);
    // a number or a repr is as Python wrote it, read back where the English matches
    const v = said?.get(expr);
    if (m && m[1] in args) {
      const a = args[m[1]];
      // a thought card's arg (PROTOCOL "Numbers and words in args"): a raw number, a unit id, a keyed word
      if (!m[2] && t.key && thoughtServiceEn[t.key]) {
        const said = thoughtArg(t, m[1], locale);
        if (said) return said.text;
      }
      if (typeof a === "string" && !m[2]) return a;
      // a list of names ("Hücre A, Hücre B"), as the English said it or joined the same way
      if (Array.isArray(a) && !m[2]) return v ?? a.map((x) => (typeof x === "string" ? x : py(x, false))).join(", ");
      return v ?? py(a, m[2] === "r");
    }
    if (v !== undefined) return v;
    failed = true;
    return whole;
  });
  return failed ? t.text : out;
}

/** one of the service's own sentences by key, as the app says it itself (no values): {key, text, source "app"} */
export function appText(key: string): Txt {
  return { key, text: serviceEn[key] ?? key, source: "app" };
}

/** a phrase that may open a sentence: "temperature" -> "Temperature" there, as it is inside */
export function phrase(text: string, locale: Locale): (atStart: boolean) => string {
  return (atStart) => (atStart ? capitalise(text, locale) : text);
}

/* ------------------------------------------------------------ the thought cards' numbers, units and words

   PROTOCOL.md "Numbers and words in args" (one rule for every line of every card): a number is sent raw
   with its unit id in `<name>_unit`; a word the app can name comes with `<name>_key` (+ `<name>_args`)
   or `<name>_id`; `shown` keeps the English rendering as a fallback only. The app writes the number in
   the window's language and says the unit its own way. Shared by every thought card. */

/** a raw number as the window's language writes it: up to 6 significant digits, grouped from 10 000 */
export function localeNumber(n: number, locale: Locale): string {
  if (!Number.isFinite(n)) return String(n);
  return new Intl.NumberFormat(locale === "tr" ? "tr-TR" : "en-US", { maximumSignificantDigits: 6, useGrouping: Math.abs(n) >= 10000 }).format(n);
}

const UNIT_SIGNS: Record<string, string> = {
  C: "°C",
  cm2: "cm²",
  m2: "m²",
  "g/cm3": "g/cm³",
  "W/m2/K": "W/m²K",
  "W/m/K": "W/m·K",
  "J/kg/K": "J/kg·K",
  "m2K/W": "m²K/W",
  "n/cm2": "n/cm²",
  "n/cm2/s": "n/cm²/s",
};
const TIME_UNITS = new Set(["s", "min", "h", "day", "year"]);

/**
 * A unit id (cm2, C, W/m2/K, m2K/W, min, day ...) as the window says it: signs for physical units
 * (°C, cm², W/m²K), the time units as the app's own table says them everywhere (duration.unit.*:
 * sn, dk, sa, gün, yıl in Turkish; s, min, h, day, year in English, "days" / "years" counted).
 */
export function unitText(id: string | null | undefined, locale: Locale, count?: number): string {
  if (!id) return "";
  if (TIME_UNITS.has(id)) {
    const word = (appTables[locale] as Record<string, string>)[`duration.unit.${id}`] ?? id;
    return locale === "en" && (id === "day" || id === "year") && count !== undefined && count !== 1 ? `${word}s` : word;
  }
  return UNIT_SIGNS[id] ?? id;
}

/**
 * One arg of a thought card's Text as the window says it, or undefined when the Text has no such arg:
 * `{name}_key` translated (with `{name}_args`), a `{name}_unit` said as unitText (counted by `{name}`),
 * a raw number written the window's way, a list of names joined, a plain string as it is.
 * `number` marks a written number (a screen may set it in tabular figures).
 */
export function thoughtArg(t: Txt, name: string, locale: Locale): { text: string; number: boolean } | undefined {
  const args = t.args ?? {};
  if (!(name in args)) return undefined;
  const a = args[name];
  const key = args[`${name}_key`];
  if (typeof key === "string" && key) {
    const sub = args[`${name}_args`];
    const fallback = typeof a === "string" ? a : a === null || a === undefined ? "" : String(a);
    return { text: translateText({ key, text: fallback, source: "app", args: sub && typeof sub === "object" && !Array.isArray(sub) ? (sub as Record<string, Json>) : undefined }, locale), number: false };
  }
  // a list said by its keys, one per entry ("forms_keys": one number, over time), joined as the list is
  const keys = args[`${name}_keys`];
  if (Array.isArray(keys) && keys.length && keys.every((k) => typeof k === "string")) {
    const words = (keys as string[]).map((k, i) => {
      const own = typeof a === "string" ? a.split(", ")[i] : undefined;
      return translateText({ key: k, text: own ?? k, source: "app" }, locale);
    });
    return { text: words.join(", "), number: false };
  }
  // a catalogue material, by its id (i18n/tr/materials.ts); a person's own material stays as given
  const mid = args[`${name}_id`];
  if (name === "material" && typeof a === "string") return { text: materialName(typeof mid === "string" ? mid : null, a, locale), number: false };
  if (name.endsWith("_unit") && typeof a === "string") {
    const of = args[name.slice(0, -"_unit".length)];
    return { text: unitText(a, locale, typeof of === "number" ? of : undefined), number: false };
  }
  if (typeof a === "number") return { text: localeNumber(a, locale), number: true };
  if (Array.isArray(a)) return { text: a.map((x) => (typeof x === "number" ? localeNumber(x, locale) : typeof x === "string" ? x : JSON.stringify(x))).join(", "), number: false };
  if (typeof a === "string") return { text: a, number: false };
  return undefined;
}

/** the template a key has in a language (both tables merged), for a screen that lays a sentence out itself */
export function textTemplate(key: string, locale: Locale): string | undefined {
  return (tables[locale] ?? serviceEn)[key];
}
