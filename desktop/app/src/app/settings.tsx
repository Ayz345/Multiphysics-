/**
 * App settings: language, reduce motion, expert switch. Persisted per machine
 * in localStorage (a convenience only; the app works without it).
 *
 *   t(key, vars)  the app's own strings (i18n/<lang>/<package>.ts)
 *   tx(text)      a service Text: "app" by key, filled from its args; "core"/"study" verbatim
 *   txWith(text, over)  the same, with values the app names itself (a quantity by its own name)
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { setQuantityLocale } from "../i18n/quantities";
import { format, tables, type MessageKey } from "../i18n";
import { translateText, type TextOverrides } from "../i18n/text";
import type { Locale, Txt } from "../api/types";

interface Settings {
  locale: Locale;
  reduceMotion: boolean;
  expert: boolean;
  /** the four thought cards instead of the ~20 question cards; off until they are all built */
  thoughtFlow: boolean;
}

interface SettingsApi extends Settings {
  set(patch: Partial<Settings>): void;
  t(key: MessageKey, vars?: Record<string, string | number>): string;
  tx(text: Txt | null | undefined): string;
  txWith(text: Txt | null | undefined, over: TextOverrides): string;
}

const KEY = "mp.settings.v1";

function load(): Settings {
  const prefersReduce = typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const base: Settings = { locale: "en", reduceMotion: prefersReduce, expert: false, thoughtFlow: true };
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) Object.assign(base, JSON.parse(raw));
    // the thought cards are the flow; nothing stored turns them off
    base.thoughtFlow = true;
  } catch {
    /* storage unavailable: defaults */
  }
  // dev/test override: ?lang=tr&reduce=1
  try {
    const q = new URLSearchParams(location.search);
    const lang = q.get("lang");
    if (lang === "tr" || lang === "en") base.locale = lang;
    if (q.get("reduce") === "1") base.reduceMotion = true;
    // ?flow=old: the old question screens, for now (until they go); ?flow=thought is the default
    const fl = q.get("flow");
    if (fl === "old" || fl === "cards") base.thoughtFlow = false;
    // dev: ?glass=p0 shows the first glass recipe, for a before/after on the same scene
    if (q.get("glass") === "p0") document.documentElement.dataset.glass = "p0";
  } catch {
    /* ignore */
  }
  return base;
}

const Ctx = createContext<SettingsApi | null>(null);

export function SettingsProvider({ children }: { children: ReactNode }) {
  const [s, setS] = useState<Settings>(load);
  setQuantityLocale(s.locale);

  const set = useCallback((patch: Partial<Settings>) => {
    setS((prev) => {
      const next = { ...prev, ...patch };
      try {
        // the flow is the page's own (?flow=old), never stored
        const { thoughtFlow: _flow, ...kept } = next;
        localStorage.setItem(KEY, JSON.stringify(kept));
      } catch {
        /* ignore */
      }
      return next;
    });
  }, []);

  useEffect(() => {
    document.documentElement.lang = s.locale;
    document.documentElement.dataset.reduceMotion = String(s.reduceMotion);
  }, [s.locale, s.reduceMotion]);

  const t = useCallback((key: MessageKey, vars?: Record<string, string | number>) => format(tables[s.locale][key] ?? tables.en[key] ?? key, vars), [s.locale]);
  const tx = useCallback((text: Txt | null | undefined) => translateText(text, s.locale), [s.locale]);
  const txWith = useCallback((text: Txt | null | undefined, over: TextOverrides) => translateText(text, s.locale, over), [s.locale]);

  const value = useMemo(() => ({ ...s, set, t, tx, txWith }), [s, set, t, tx, txWith]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSettings(): SettingsApi {
  const v = useContext(Ctx);
  if (!v) throw new Error("useSettings outside SettingsProvider");
  return v;
}

export function useT() {
  return useSettings().t;
}

export function useTx() {
  return useSettings().tx;
}
