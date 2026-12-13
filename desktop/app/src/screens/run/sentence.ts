/**
 * E1's answer, as one sentence built from the service's numbers (value, unit,
 * verdict, margin, crossing; for many-run types the study's figure data).
 * Nothing here computes physics: every number is one result.open returned;
 * the only arithmetic is choosing which of them to say, and converting it to
 * the unit a person reads (./units.ts). Where the type's answer is only the
 * core's own sentence, that sentence is used verbatim.
 *
 * The sentence comes as parts: words, and numbers that E1 draws in the unit
 * shown with the catalogue's figure small beside it.
 */
import type { Txt } from "../../api";
import { formatValue } from "../../components";
import type { MessageKey } from "../../i18n";
import { moment, same, targetName } from "./format";
import type { Figure, GoalAnswer, Opened, Varied } from "./types";
import { displayUnit, shown, type DisplayUnit } from "./units";

type T = (key: MessageKey, vars?: Record<string, string | number>) => string;

/** a number in the sentence: a value (converted with its offset) or a difference (scale only) */
export interface Num {
  v: number;
  kind: "value" | "delta";
  du: DisplayUnit;
}
export type Part = string | Num;

export interface Answer {
  /** "pass" / "fail" where a limit judged the goal; null otherwise */
  verdict: "pass" | "fail" | null;
  /** the sentence after the verdict word */
  parts: Part[];
  /** the number the sentence leads with (the headline value), when it is the goal's value */
  value: number | null;
  /** the core's own sentence, when the answer is the core's words */
  core?: Txt;
}

/** a number as words: in the unit shown (for rows, legends, titles) */
export const num = (v: number | null | undefined, du: DisplayUnit, locale: string, kind: "value" | "delta" = "value") => shown(v, du, locale, kind);

/** the unit this goal's numbers read in */
export function unitOf(g: GoalAnswer): DisplayUnit {
  const mags = g.bodies.flatMap((b) => [b.max, b.min, b.final]).filter((x): x is number => typeof x === "number" && Number.isFinite(x));
  const mag = g.value_max ?? g.value ?? (mags.length ? Math.max(...mags.map(Math.abs)) : null);
  return displayUnit(g.unit, mag);
}

/** the worst body's verdict (the one the goal's value came from, else the first that has one) */
export function verdictRow(g: GoalAnswer) {
  const rows = g.bodies.filter((b) => b.verdict);
  return rows.find((b) => b.body === g.value_body) ?? rows.find((b) => b.verdict && !b.verdict.passed) ?? rows[0] ?? null;
}

/** t() with numbers kept as parts: each number var becomes a marker, then the string is split on them */
function rich(t: T, key: MessageKey, vars: Record<string, string | number | Num>): Part[] {
  const nums: Num[] = [];
  const flat: Record<string, string | number> = {};
  for (const [k, v] of Object.entries(vars)) {
    if (typeof v === "object") {
      flat[k] = `\u0001${nums.length}\u0001`;
      nums.push(v);
    } else flat[k] = v;
  }
  return t(key, flat)
    .split("\u0001")
    .map((s, i) => (i % 2 === 1 ? nums[Number(s)] : s))
    .filter((p) => p !== "");
}

/** the parts as plain words (tests, aria, the shots' log) */
export function plain(parts: Part[], locale: string): string {
  return parts.map((p) => (typeof p === "string" ? p : shown(p.v, p.du, locale, p.kind))).join("");
}

const SINGLE = new Set(["transient", "steady_state", "event", "lifetime", ""]);

export function answerOf(o: Opened, g: GoalAnswer, index: number, t: T, locale: string, tx: (x: Txt) => string = (x) => x.text): Answer {
  const type = o.study_type || "transient";
  const fig = o.study_result?.figure;
  const du = unitOf(g);
  const V = (v: number): Num => ({ v, kind: "value", du });
  const D = (v: number): Num => ({ v, kind: "delta", du });
  if (!SINGLE.has(type) && fig && fig.kind !== "single") {
    const many = manyRunAnswer(o, fig, g, index, t, locale, du, tx);
    if (many) return many;
  }
  const judged = g.limit.judged;
  const row = verdictRow(g);
  const verdict = g.passed === true ? "pass" : g.passed === false ? "fail" : null;

  // a body whose value the core did not compute: its sentence
  if (g.value === null) {
    const missing = g.bodies.find((b) => b.missing)?.missing;
    return { verdict: null, parts: [missing ? missing.text : t("run.e1.no_value")], value: null, core: missing ?? undefined };
  }

  // a value that never moved (result.open's flat): the service's result.flat.shown in the unit shown (c2885fb),
  // else "It stays at 20 °C the whole time.";
  // the line under it says why ("Nothing heats Box 1: no heating power was stated.")
  if (g.flat && g.flat_words?.key === "result.flat.shown") return { verdict, parts: [g.flat_words.text], value: g.value, core: g.flat_words };
  if (g.flat && g.value !== null) return { verdict, parts: rich(t, "run.e1.steady", { value: V(g.value) }), value: g.value };

  // event / lifetime: the moment the limit is first crossed, or never
  if ((type === "event" || type === "lifetime") && g.crossing && judged) {
    if ("refused" in g.crossing) return { verdict, parts: [g.crossing.refused.text], value: null, core: g.crossing.refused };
    if (g.crossing.never) return { verdict, parts: rich(t, "run.e1.never", { time: g.crossing.through_s === null ? "–" : moment(g.crossing.through_s, locale) }), value: null };
    return { verdict, parts: rich(t, "run.e1.crosses", { time: moment(g.crossing.at_s, locale), body: g.crossing.body }), value: null };
  }

  if (judged && row?.verdict) {
    const v = row.verdict;
    const side = t(v.worst > v.limit ? "run.e1.above" : "run.e1.below");
    if (same(g.value, v.worst)) {
      return { verdict, parts: rich(t, judged.compare === "min" ? "run.e1.low.limit" : "run.e1.peak.limit", { value: V(g.value), margin: D(v.margin), side }), value: g.value };
    }
    return { verdict, parts: rich(t, "run.e1.ends.limit", { value: V(g.value), worst: V(v.worst), margin: D(v.margin), side }), value: g.value };
  }

  // no limit: the value and its moment
  const body = g.bodies.find((b) => b.body === g.value_body) ?? g.bodies[0];
  // a value that never moved: say so, not "peaks at 20 °C, reached at 0 s"
  if (body && body.min !== undefined && body.max !== undefined && same(body.min, body.max) && same(g.value, body.max)) {
    return { verdict: null, parts: rich(t, "run.e1.steady", { value: V(g.value) }), value: g.value };
  }
  if (same(g.value, g.value_max) && body?.max_at_s !== undefined) {
    return { verdict: null, parts: rich(t, "run.e1.peak", { value: V(g.value), time: moment(body.max_at_s, locale) }), value: g.value };
  }
  if (g.value_max !== null && !same(g.value, g.value_max)) {
    return { verdict: null, parts: rich(t, "run.e1.ends", { value: V(g.value), max: V(g.value_max) }), value: g.value };
  }
  return { verdict: null, parts: rich(t, "run.e1.is", { value: V(g.value) }), value: g.value };
}

/** what one run of a many-run study had set, in words: "Heating power 50 W" (its id=value label without varied) */
export function pointWords(p: { label: string; varied?: Varied[] }, tx: (x: Txt) => string, locale: string): string {
  if (!p.varied?.length) return readableLabel(p.label);
  return p.varied.map((v) => `${v.label ? tx(v.label) : readableLabel(v.id)} ${v.value === null ? "–" : formatValue(v.value, locale, 4)}${v.unit ? ` ${v.unit}` : ""}`).join(", ");
}

function manyRunAnswer(o: Opened, fig: Figure, g: GoalAnswer, index: number, t: T, locale: string, du: DisplayUnit, tx: (x: Txt) => string): Answer | null {
  const V = (v: number): Num => ({ v, kind: "value", du });
  const D = (v: number): Num => ({ v, kind: "delta", du });
  const sr = o.study_result!;
  switch (fig.kind) {
    case "grid": {
      const pts = fig.points.filter((p) => p.values[g.goal] !== null && p.values[g.goal] !== undefined);
      if (!pts.length) return null;
      const lo = pts.reduce((a, b) => ((b.values[g.goal] as number) < (a.values[g.goal] as number) ? b : a));
      const hi = pts.reduce((a, b) => ((b.values[g.goal] as number) > (a.values[g.goal] as number) ? b : a));
      return { verdict: null, parts: rich(t, "run.e1.map", { n: fig.points.length, lo: V(lo.values[g.goal] as number), lo_at: pointWords(lo, tx, locale), hi: V(hi.values[g.goal] as number), hi_at: pointWords(hi, tx, locale) }), value: null };
    }
    case "corners": {
      const w = fig.worst?.[g.goal];
      if (!w) return null;
      return { verdict: null, parts: rich(t, "run.e1.bound", { label: readableLabel(w.label), value: V(w.value) }), value: w.value };
    }
    case "tornado": {
      if (index !== 0 || !fig.bars.length) return null;
      const b = fig.bars[0];
      if (!b.low || !b.high || fig.reference === null) return null;
      return { verdict: null, parts: rich(t, "run.e1.sensitivity", { name: readableLabel(b.name), low: V(b.low.value), high: V(b.high.value), ref: V(fig.reference) }), value: null };
    }
    case "histogram": {
      const ans = fig.answer as { goals?: { goal: string; statistics: { mean: number; sample_sd: number; empirical_q05: number; empirical_q95: number } | null }[] } | null;
      const mine = ans?.goals?.find((x) => x.goal === g.goal);
      if (mine?.statistics) {
        const s = mine.statistics;
        return { verdict: null, parts: rich(t, "run.e1.uncertainty", { mean: V(s.mean), sd: D(s.sample_sd), q05: V(s.empirical_q05), q95: V(s.empirical_q95) }), value: s.mean };
      }
      return { verdict: null, parts: [t("run.e1.uncertainty.withheld")], value: null };
    }
    case "pairs": {
      const p = fig.pairs.find((x) => x.goal === g.goal);
      if (!p || p.difference === null) return null;
      const pct = p.percent === null ? "–" : `${p.percent >= 0 ? "+" : "−"}${formatValue(Math.abs(p.percent), locale, 3)} %`;
      return { verdict: null, parts: rich(t, p.difference >= 0 ? "run.e1.compare.higher" : "run.e1.compare.lower", { diff: D(Math.abs(p.difference)), pct }), value: null };
    }
    case "ranking": {
      if (index !== 0) return null;
      const top = fig.ranked.find((r) => r.change !== null);
      if (!top) {
        // no phenomenon could be left out and still give an answer: the core's own conclusion
        const last = sr.summary[sr.summary.length - 1];
        return last ? { verdict: null, parts: [last.text], value: null, core: last } : null;
      }
      return { verdict: null, parts: rich(t, "run.e1.screen", { label: readableLabel(top.label), change: D(Math.abs(top.change as number)) }), value: null };
    }
    case "ladders": {
      // converge: the estimate the ladders give, and how far the resolution still moves it
      const est = fig.estimates.find((e) => e.quantity === g.quantity) ?? fig.estimates[0];
      const ladder = est?.ladders[0];
      const value = ladder?.extrapolated ?? est?.value ?? null;
      const band = ladder?.band ?? est?.discretisation ?? null;
      if (value === null) return null;
      return { verdict: null, parts: band === null ? rich(t, "run.e1.converge.noband", { value: V(value) }) : rich(t, "run.e1.converge", { value: V(value), band: D(band) }), value };
    }
    case "search": {
      // design_point: the input value that puts the goal at its limit (the core's secant search)
      const at = typeof fig.answer === "number" ? fig.answer : null;
      const target = o.study_result?.vary[0]?.target;
      const limit = g.limit.judged?.value;
      if (at !== null && target && limit !== undefined) {
        return { verdict: null, parts: rich(t, "run.e1.design", { name: readableLabel(targetName(target)), at: formatValue(at, locale, 4), limit: V(limit) }), value: null };
      }
      const line = sr.summary[0];
      return line ? { verdict: null, parts: [line.text], value: null, core: line } : null;
    }
    default: {
      // optimise, calibrate, regression: the core's own first line
      const line = sr.summary[0];
      return line ? { verdict: null, parts: [line.text], value: null, core: line } : null;
    }
  }
}

/** a run's label or an input's name as words: "heat_load=50" -> "heat load = 50" */
export const readableLabel = (s: string) => s.replace(/_/g, " ").replace(/=/g, " = ");

/** the vary target names of a many-run study, for axis labels */
export const varyNames = (o: Opened) => (o.study_result?.vary ?? []).map((v) => readableLabel(targetName(v.target)));
