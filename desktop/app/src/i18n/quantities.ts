/**
 * A quantity by its name, for anyone who shows one (the question flow, the
 * answer, Explore): `quantityName(id, locale)`.
 *
 *   quantityName("temperature", "en")            "Temperature"
 *   quantityName("temperature", "tr", "inside")  "sıcaklık"
 *   quantityPhrase(id, locale)                    for tx(text, { quantity: ... }):
 *                                                 capitalised only where it opens the sentence
 *   useQuantityName()                             (id, at?) => name in the current language,
 *                                                 re-rendering when the service's names arrive
 *
 * The app's own tables (i18n/{en,tr}/quantities.ts, keyed by quantity id) come
 * first; a quantity not in them takes the service's `name` (catalog.quantity_names,
 * the catalogue's own words, read once), then the id with spaces. Never the help
 * sentence ("How hot each body is"): that is the quantity's explanation, not its name.
 */
import { useEffect, useState } from "react";
import { api } from "../api";
import type { Locale, QuantityName, QuantityNames } from "../api/types";
import { useSettings } from "../app/settings";
import { quantityNamesEn } from "./en/quantities";
import { quantityNamesTr } from "./tr/quantities";
import { setQuantityNamer } from "./text";

const own: Record<Locale, Record<string, string>> = { en: quantityNamesEn, tr: quantityNamesTr };

/** the language the window is in now, for callers outside React (set by SettingsProvider as it renders) */
let current: Locale = "en";
export function setQuantityLocale(locale: Locale): void {
  current = locale;
}
export function currentQuantityLocale(): Locale {
  return current;
}

let service: Map<string, QuantityName> | null = null;
let loading: Promise<void> | null = null;
const listeners = new Set<() => void>();

/** catalog.quantity_names, once: the fallback for a quantity the app's tables lack */
export function loadQuantityNames(): Promise<void> {
  if (service) return Promise.resolve();
  loading ??= api
    .call<QuantityNames>("catalog.quantity_names")
    .then((r) => {
      service = new Map(r.quantities.map((q) => [q.id, q]));
      for (const f of listeners) f();
    })
    .catch(() => {
      loading = null;
    });
  return loading;
}

/** whether the app has its own name for the quantity (else the service's words or the id show) */
export function hasOwnName(id: string | null | undefined): boolean {
  return !!id && id in quantityNamesEn;
}

function upFirst(s: string, locale: Locale): string {
  return s ? s[0].toLocaleUpperCase(locale) + s.slice(1) : s;
}

/** "Thermal conductivity" -> "thermal conductivity", but "DBTT shift" and "Joule ..." stay */
function downFirst(s: string, locale: Locale): string {
  if (!s || /^[A-Z]{2}/.test(s) || /^[A-Z][a-z]+ [A-Z]/.test(s)) return s;
  return s[0].toLocaleLowerCase(locale) + s.slice(1);
}

/**
 * The quantity's name in `locale`. `at: "start"` (the default) capitalises it for a
 * line or a heading of its own; `"inside"` gives it as it stands inside a sentence.
 */
export function quantityName(id: string | null | undefined, locale: Locale, at: "start" | "inside" = "start"): string {
  if (!id) return "";
  const mine = own[locale]?.[id] ?? own.en[id];
  let name: string;
  if (mine) name = mine;
  else {
    const said = service?.get(id);
    name = said && said.name_source !== "id" ? downFirst(said.name, "en") : id.replace(/_/g, " ");
  }
  return at === "start" ? upFirst(name, locale) : name;
}

/** for a service Text's {quantity}: capitalised where the sentence opens with it, as it is inside */
export function quantityPhrase(id: string | null | undefined, locale: Locale): (atStart: boolean) => string {
  return (atStart) => quantityName(id, locale, atStart ? "start" : "inside");
}

/** quantityName in the current language; re-renders once the service's names have come */
export function useQuantityName(): (id: string | null | undefined, at?: "start" | "inside") => string {
  const { locale } = useSettings();
  const [, bump] = useState(0);
  useEffect(() => {
    const f = () => bump((n) => n + 1);
    listeners.add(f);
    void loadQuantityNames();
    return () => void listeners.delete(f);
  }, []);
  return (id, at = "start") => quantityName(id, locale, at);
}

// every service Text with args.quantity_id names its quantity through this table (i18n/text.ts)
setQuantityNamer(quantityPhrase);
