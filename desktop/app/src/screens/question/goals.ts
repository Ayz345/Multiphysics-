/**
 * Goals as the flow carries them (one B2.quantity:<g> card per goal, with its
 * where/form/reduce/at cards and its B3 limit), and the one readable line a goal
 * settles into under the sentence: "Temperature: the highest, in Fuel, at any
 * time; also over time". The quantity is named by the app's own table
 * (i18n/quantities.ts), in the person's language.
 */
import type { AnswerForm, Card, Flow, Json, Locale, Txt } from "../../api";
import type { MessageKey } from "../../i18n";
import { quantityName } from "../../i18n/quantities";
import { appText, translateText } from "../../i18n/text";
import { formatValue, readDuration } from "../../components";
import { unitsOf } from "./quantities";
import { preferredUnit, shown } from "./units";

export interface GoalView {
  id: string;
  quantity: string | null;
  unit: string;
  where: string[] | null; // null: the quantity is one number for the whole model
  reduce: string | null; // null: no reduce card
  at: number | null | undefined; // undefined: no clock
  forms: AnswerForm[] | null; // null: no form card (B2.form) yet
  limit: { choice: string; limit: { sense: string; value: number } | null; against: string } | null;
  cards: { quantity: Card; where?: Card; form?: Card; reduce?: Card; at?: Card; limit?: Card };
  complete: boolean;
}

export type T = (k: MessageKey, v?: Record<string, string | number>) => string;

export function goalIdOf(cardId: string): string | null {
  const m = /^B[23]\.[a-z]+:(.+)$/.exec(cardId);
  return m && m[1] !== "new" ? m[1] : null;
}

export function goals(flow: Flow | null): GoalView[] {
  if (!flow) return [];
  const by = new Map(flow.cards.map((c) => [c.id, c]));
  const out: GoalView[] = [];
  for (const c of flow.cards) {
    if (!c.id.startsWith("B2.quantity:") || c.id === "B2.quantity:new") continue;
    const id = c.id.slice("B2.quantity:".length);
    const where = by.get(`B2.where:${id}`);
    const reduce = by.get(`B2.reduce:${id}`);
    const form = by.get(`B2.form:${id}`);
    const at = by.get(`B2.at:${id}`);
    const limit = by.get(`B3.limit:${id}`);
    const complete = !!c.value && [where, form, reduce, at].every((x) => !x || x.answered);
    out.push({
      id,
      quantity: (c.value as string | null) ?? null,
      unit: c.unit ?? "",
      where: where ? ((where.value as string[] | null) ?? []) : null,
      reduce: reduce ? ((reduce.value as string | null) ?? "") : null,
      at: at ? ((at.value as number | null) ?? null) : undefined,
      forms: form ? formsOf(form) : null,
      limit: limit ? (limit.value as GoalView["limit"]) : null,
      cards: { quantity: c, where, form, reduce, at, limit },
      complete,
    });
  }
  return out;
}

/** a quantity by the app's own name for it in the person's language, never the raw id */
export function quantityLabel(name: string | null, locale: Locale): string {
  return quantityName(name, locale);
}

export const FORMS: readonly AnswerForm[] = ["number", "over_time", "through_part", "everything"];

/** B2.form's value, in the card's own order; ["number"] where it says nothing */
export function formsOf(card: Card | null | undefined): AnswerForm[] {
  const v = Array.isArray(card?.value) ? (card!.value as string[]) : Array.isArray(card?.default) ? (card!.default as string[]) : [];
  const got = FORMS.filter((f) => v.includes(f));
  return got.length ? got : ["number"];
}

/** a form's short words ("over time"): the service's own (B2.form.<form>.short), translated */
export function formWord(form: AnswerForm, locale: Locale): string {
  return translateText(appText(`B2.form.${form}.short`), locale);
}

/** "surface_mean(xmax)" -> {op: "surface_mean", arg: "xmax"} */
export function parseReduce(text: string | null | undefined): { op: string; arg: string } {
  const s = (text ?? "").trim();
  const m = /^([a-z_]+)\s*(?:\((.*)\))?$/.exec(s);
  if (!m) return { op: s ? "other" : "own", arg: "" };
  return { op: m[1], arg: (m[2] ?? "").trim() };
}

function list(items: string[], t: T): string {
  if (items.length <= 1) return items[0] ?? "";
  return t("question.goal.and", { a: items.slice(0, -1).join(", "), b: items[items.length - 1] });
}

function cap(s: string): string {
  return s ? s[0].toLocaleUpperCase() + s.slice(1) : s;
}

/** which value of the quantity: "the highest", "the mean on face xmax"; "" for the part's own number */
export function reducePhrase(reduce: string | null, t: T, locale: string): string {
  const { op, arg } = parseReduce(reduce);
  switch (op) {
    case "max":
      return t(arg ? "question.goal.red.max_face" : "question.goal.red.max", { face: arg });
    case "min":
      return t(arg ? "question.goal.red.min_face" : "question.goal.red.min", { face: arg });
    case "volume_mean":
    case "mean":
      return t("question.goal.red.mean");
    case "surface_mean":
      return t("question.goal.red.surface", { face: arg || "?" });
    case "probe":
      return t("question.goal.red.probe", { p: pointText(arg, locale) });
    case "sum":
      return t("question.goal.red.sum");
    case "fraction_above":
    case "volume_above":
      return t("question.goal.red.above");
    case "own":
      return "";
    default:
      return reduce ?? "";
  }
}

export function pointText(arg: string, locale: string): string {
  const n = arg.split(",").map((x) => Number(x.trim()));
  if (n.length !== 3 || n.some((x) => !Number.isFinite(x))) return arg;
  return `${n.map((x) => formatValue(x * 1000, locale, 3)).join(", ")} mm`;
}

/**
 * The goal as one readable line, the quantity by the app's own name for it:
 * "Von Mises stress: the highest, in Fuel, at any time". What the answer is to
 * show besides one number follows ("; also over time"); without one number the
 * line says what it shows instead: "Temperature: in Fuel, over time and through
 * the part" (a moment is said there only where one was chosen).
 */
export function goalLine(g: GoalView, t: T, locale: string): string {
  const loc: Locale = locale === "tr" ? "tr" : "en";
  const forms = g.forms ?? ["number"];
  const number = forms.includes("number");
  const parts: string[] = [];
  const r = number ? reducePhrase(g.reduce, t, locale) : "";
  if (r) parts.push(r);
  if (g.where !== null) parts.push(g.where.length ? t("question.goal.in", { where: list(g.where, t) }) : t("question.goal.anywhere"));
  if (g.at !== undefined && (number || g.at !== null)) parts.push(g.at === null ? t("question.goal.any_time") : t("question.goal.at_time", { time: readDuration(g.at, t as never, locale) }));
  const q = cap(quantityLabel(g.quantity, loc));
  const others = forms.filter((f) => f !== "number").map((f) => formWord(f, loc));
  if (!number && others.length) parts.push(list(others, t));
  const line = parts.length ? `${q}: ${parts.join(", ")}` : q;
  return number && others.length ? `${line}; ${t("question.goal.also", { forms: list(others, t) })}` : line;
}

export function limitPhrase(g: GoalView, t: T, locale: string): string | null {
  const l = g.limit;
  if (!l) return null;
  if (l.limit) {
    // the stored number (catalogue unit) read in the person's unit: 1073.15 K as 800 °C
    const us = unitsOf(g.quantity);
    if (us.length) {
      const du = preferredUnit(us, l.limit.value);
      return t(l.limit.sense === "not_below" ? "question.goal.limit.below" : "question.goal.limit.above", { v: shown(l.limit.value, du, locale), u: "" }).trim();
    }
    return t(l.limit.sense === "not_below" ? "question.goal.limit.below" : "question.goal.limit.above", { v: formatValue(l.limit.value, locale), u: g.unit });
  }
  const judged = (g.cards.limit?.account as { judged?: { text: string } | null } | null)?.judged?.text;
  if (judged) return judged;
  if (l.against) {
    const crit = ((g.cards.limit?.options ?? []) as { id: string; criteria?: { id: string; label: { text: string } }[] }[]).find((o) => o.id === "catalogue")?.criteria?.find((c) => c.id === l.against);
    return t("question.goal.limit.against", { id: crit?.label.text ?? l.against });
  }
  return null;
}

export function asNumber(x: Json | undefined): number | null {
  return typeof x === "number" && Number.isFinite(x) ? x : null;
}

/**
 * A sentence-bar chip in the question station's own words, where the service's
 * label is the study's raw value ("design", "2 h", "Watch it happen", the
 * catalogue's limit line): B1 the kind's name, B3 the limit as B3 said it, B4
 * the duration read out, B7 the level's name. Null: the service's label stands.
 */
export function chipWords(cardId: string, flow: Flow | null, t: T, tx: (x: Txt | null | undefined) => string, locale: string): string | null {
  const card = flow?.cards.find((c) => c.id === cardId) ?? null;
  if (!card || !card.answered) return null;
  if (cardId === "B1.type" && typeof card.value === "string") {
    for (const fam of (card.options ?? []) as { types?: { id: string; label: Txt }[] }[]) {
      const ty = fam.types?.find((x) => x.id === card.value);
      if (ty) return tx(ty.label);
    }
    return null;
  }
  if (cardId === "B7.rigor" && typeof card.value === "string") {
    const lv = ((Array.isArray(card.options) ? card.options : []) as { id: string; label: Txt }[]).find((x) => x.id === card.value);
    return lv ? tx(lv.label) : null;
  }
  if (cardId === "B4.duration") {
    const s = asNumber((card.value as { seconds?: Json } | null)?.seconds);
    return s !== null ? readDuration(s, t as never, locale) : null;
  }
  if (cardId === "B5.loads" && Array.isArray(card.value)) {
    const opts = (Array.isArray(card.options) ? card.options : []) as { id: string; label: Txt; unit?: string }[];
    const words = (card.value as { load?: string; value?: Json; where?: string[] }[]).map((l) => {
      const o = opts.find((x) => x.id === l.load);
      const v = asNumber(l.value);
      const name = o ? tx(o.label) : String(l.load ?? "");
      const amount = v === null ? "" : `: ${readable(v, o?.unit ?? "", locale)}`;
      return `${name}${amount}${l.where?.length ? ` (${l.where.join(", ")})` : ""}`;
    });
    return words.length ? words.join("; ") : null;
  }
  const gid = /^B3\.limit:(.+)$/.exec(cardId)?.[1];
  if (gid) {
    const g = goals(flow).find((x) => x.id === gid);
    return g ? limitPhrase(g, t, locale) : null;
  }
  return null;
}

/** a load's amount in the unit that reads best (101325 Pa as 101.3 kPa, as B5's tiles say it) */
function readable(v: number, unit: string, locale: string): string {
  const steps: Record<string, [string, number][]> = { Pa: [["Pa", 1], ["kPa", 1e3], ["MPa", 1e6]], W: [["W", 1], ["kW", 1e3], ["MW", 1e6]] };
  const rows = steps[unit];
  if (!rows) return `${formatValue(v, locale)}${unit ? ` ${unit}` : ""}`;
  let pick = rows[0];
  for (const r of rows) if (Math.abs(v) >= r[1]) pick = r;
  return `${formatValue(v / pick[1], locale, 4)} ${pick[0]}`;
}
