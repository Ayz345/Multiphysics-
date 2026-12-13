/**
 * What a person reads for a run's outputs: the plain words for each signal,
 * the unit it reads in, the run's time unit, and where a number came from.
 * Raw signal ids reach the screen only with the Expert switch on.
 */
import { useMemo } from "react";
import { useSettings } from "../../app/settings";
import { quantityName } from "../../i18n/quantities";
import { blockOf, signalWords, signalWordsShort, unitOf, type RunData, type SignalInfo, type SignalWordsCtx } from "./data";
import { timeFmt, type TimeFmt } from "./format";

export interface Say {
  tf: TimeFmt;
  words(sig: SignalInfo): string;
  short(sig: SignalInfo): string;
  unit(sig: SignalInfo | undefined): string | null;
  quantity(q: string | null | undefined): string;
  /** where a number came from (a tooltip): plain; the raw id only for Expert */
  prov(name: string, at?: number): { source: string; detail?: string };
  /** who worked a signal out, in words */
  who(name: string): string;
}

export function useSay(run: RunData, t0 = run.t0, t1 = run.t1): Say {
  const { t, tx, locale, expert } = useSettings();
  return useMemo(() => {
    const tf = timeFmt(t0, t1, locale);
    const ww: SignalWordsCtx = {
      highest: t("explore.word.highest"),
      lowest: t("explore.word.lowest"),
      goal: t("explore.word.goal"),
      tx,
      name: (id, at = "start") => quantityName(id, locale, at),
    };
    const byName = new Map(run.signals.map((s) => [s.name, s]));
    const who = (name: string) => {
      const p = run.provenance.provenance?.[blockOf(name)];
      if (p && typeof p === "object" && !Array.isArray(p)) {
        const solver = (p as Record<string, unknown>).solver;
        return t("explore.prov.by", { who: typeof solver === "string" ? solver : Object.values(p).map(String).join(", ") });
      }
      return t("explore.prov.by_app");
    };
    return {
      tf,
      words: (s) => signalWords(s, run.signals, run.open.goals, ww),
      short: (s) => signalWordsShort(s, run.signals, run.open.goals, ww),
      unit: (s) => unitOf(s, run.open.goals),
      quantity: (q) => (q ? quantityName(q, locale) : ""),
      who,
      prov: (name, at) => {
        const s = byName.get(name);
        const what = s ? signalWords(s, run.signals, run.open.goals, ww) : name;
        const parts = [who(name)];
        if (at !== undefined) parts.push(t("explore.prov.sample", { t: tf.full(at) }));
        if (expert) parts.push(name);
        return { source: t("explore.prov.source", { what }), detail: parts.join(" · ") };
      },
    };
  }, [run, t0, t1, t, tx, locale, expert]);
}
