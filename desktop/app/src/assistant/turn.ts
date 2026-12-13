/**
 * One assistant turn against the service, the way the model loop will drive it (PROTOCOL.md "Assistant"):
 * the app executes every call through the same RPC the cards use, so the cards change live.
 *
 *   await turn.begin(words)                         study.snapshot: the turn can be undone whole
 *   await turn.edit({ card, method, params, source, phrase })   a normal card edit with its source
 *                                                   (stated / catalogue / proposed; `sources` per field)
 *   await turn.ask([{ fields, prompt }])            assistant.ask: the fields wait, the panel asks
 *   await turn.end()                                study.snapshot_summary: the strip and the rail
 *   await answer(questions, answers)                the person's answers as their own edits (stated)
 *
 * No model here and no network: the loop (a separate helper process, later) calls this; until then a
 * dev-only scripted turn does (./turnScript.ts, ?assistant-turn=storyB). Nothing typed is stored but
 * in memory; the service keeps only each field's source type.
 */
import { api } from "../api";
import type { Txt } from "../api/types";
import { thought } from "../screens/thought/client";
import type { ThoughtCardId, ThoughtReply } from "../screens/thought/types";
import { questionOf, summaryTurn } from "./connect";
import type { ServiceQuestion } from "./mock";
import { assistantService } from "./service";
import { dispatch, getAssistant, getClaim, type Phrase, type Question, type Turn } from "./state";

type Tx = (t: Txt | null | undefined) => string;

export interface TurnEdit {
  card: ThoughtCardId;
  method: string;
  params: Record<string, unknown>;
  /** absent: the person's own (an answer) */
  source?: "stated" | "catalogue" | "proposed";
  sources?: Record<string, "stated" | "catalogue" | "proposed">;
  /** the words it came from and where they went, for "Words -> Card" (memory only) */
  phrase?: { words: string; to: string; kind?: Phrase["kind"] };
}

export interface AskItem {
  fields: string[];
  prompt: string;
  why?: string;
}

let words = "";
let undoId: string | null = null;
let phrases: Phrase[] = [];
let questions: Question[] = [];
let tx: Tx = (t) => t?.text ?? "";
let afterEdit: () => void = () => undefined;

/** the dock gives the turn its words' translator and what to do after an edit (the scene, the save) */
export function configureTurn(c: { tx: Tx; afterEdit: () => void }) {
  tx = c.tx;
  afterEdit = c.afterEdit;
}

const live = () => api.transport.kind !== "mock" && api.transport.kind !== "fixture";

export const turn = {
  get open(): boolean {
    return undoId !== null;
  },

  async begin(said: string, label = "turn"): Promise<boolean> {
    words = said;
    phrases = [];
    questions = [];
    const s = await assistantService.snapshot(label);
    undoId = s?.id ?? null;
    return !!s;
  },

  /** the turn taken back (study.restore did it): nothing of it is kept */
  forget() {
    undoId = null;
    words = "";
    phrases = [];
    questions = [];
  },

  /** one edit as a card makes it, with the assistant's source; a refusal is said in the list, never hidden */
  async edit(e: TurnEdit): Promise<ThoughtReply | null> {
    const params = { ...e.params, ...(e.source ? { source: e.source } : {}), ...(e.sources ? { sources: e.sources } : {}) };
    let r: ThoughtReply | null = null;
    try {
      r = await thought.edit(e.card, e.method, params, null);
    } catch {
      r = null;
    }
    if (e.phrase) phrases.push({ words: e.phrase.words, to: r?.refused ? `${tx(r.refused.text)}` : e.phrase.to, kind: r?.refused || !r ? "refused" : (e.phrase.kind ?? (e.source === "proposed" ? "proposed" : "went")) });
    getClaim()?.reload?.();
    afterEdit();
    return r;
  },

  /** a phrase that was not written (a word the assistant refused itself: "Lithium" is the pure metal) */
  note(p: Phrase) {
    phrases.push(p);
  },

  async ask(items: AskItem[]): Promise<Question[]> {
    const r = await callAsk(items);
    questions = r.map((q) => questionOf(q, tx));
    getClaim()?.reload?.();
    return questions;
  },

  /** the turn's summary: the strip, the rail, the questions still open; the panel shows the turn */
  async end(): Promise<Turn | null> {
    if (!undoId) return null;
    const s = await assistantService.summary(undoId);
    if (!s) return null;
    const asking = questions.length > 0;
    const t: Turn = { ...summaryTurn(s, { words, phrases: [...phrases] }), stage: asking ? "asking" : "applied", questions: [...questions], waiting: asking ? questions.length : 0 };
    dispatch({ type: "seed", state: { turn: t, answers: {}, view: t.stage === "asking" ? "asking" : "applied", open: true, firstDone: true } });
    getClaim()?.reload?.();
    return t;
  },

  /** the turn's own data, for a turn that goes on after the person's answers */
  reopen() {
    questions = [];
  },
};

/** refused asks, kept for the loop's own reading (a field the service has no path for) */
export const refusedAsks: { fields: string[]; why: string }[] = [];

async function callAsk(items: AskItem[]): Promise<ServiceQuestion[]> {
  if (!live()) return [];
  try {
    // per field (b4b0917): a refused field refuses only itself, said in `refused`
    const r = await api.call<{ questions: ServiceQuestion[]; refused?: { question?: number; field: string; text: Txt }[] }>("assistant.ask", { questions: items });
    for (const x of r.refused ?? []) refusedAsks.push({ fields: [x.field], why: tx(x.text) });
    return r.questions ?? [];
  } catch {
    // one refused field refuses the whole call: ask them one by one, keep the ones the service takes
    const out: ServiceQuestion[] = [];
    for (const it of items) {
      try {
        const r = await api.call<{ questions: ServiceQuestion[] }>("assistant.ask", { questions: [it] });
        out.push(...(r.questions ?? []).map((q) => ({ ...q, id: `q${out.length + 1}`, n: out.length + 1 })));
      } catch (e) {
        refusedAsks.push({ fields: it.fields, why: e instanceof Error ? e.message : String(e) });
      }
    }
    return out;
  }
}

/* ---------------------------------------------------------------- the person's answers */

const num = (s: string | undefined): number | null => {
  if (!s) return null;
  const m = s.trim().replace(/\s/g, "").replace(",", ".").match(/^-?\d+(\.\d+)?(e-?\d+)?/i);
  return m ? Number(m[0]) : null;
};
const unitIn = (s: string | undefined, units: string[] | undefined): string | null => {
  const m = s?.trim().match(/[a-zA-Z°µ]+$/);
  return m && (!units || units.includes(m[0])) ? m[0] : null;
};
const rowPart = (path: string) => (path.startsWith("part:") ? path.slice(5).split("/")[0] : null);
const PROPERTIES = ["density", "conductivity", "specific_heat"];
/** the parts the last answers filled with a starter recipe: their density is to be asked next */
export const starters: string[] = [];
/** every part that took the starter recipe (the question names them all) */
export const starterParts: string[] = [];

/**
 * "Apply to the cards": each answer written through the card's own edit, as the person's (stated).
 * Returns the questions no edit could carry (said in the panel; nothing is guessed for them).
 */
export async function answer(qs: Question[], answers: Record<string, string[]>, source: "stated" | undefined = "stated"): Promise<string[]> {
  const left: string[] = [];
  starters.length = 0;
  starterParts.length = 0;
  for (const q of qs) {
    const st = await writeOne(q, answers[q.id] ?? [], source);
    if (st === "left") left.push(q.id);
  }
  return left;
}

/**
 * One answer written through the card's own edit. source: undefined for the person's own edit (the model
 * loop's "Apply to the cards"), "stated" for the dev script. Returns applied, refused (an edit refused)
 * or left (nothing given, or nothing an edit can carry).
 */
export async function writeOne(q: Question, a: string[], source?: "stated"): Promise<"applied" | "refused" | "left" | "given"> {
  const parts = (q.fields ?? []).map(rowPart).filter((p): p is string => !!p);
  if (!a.some((x) => x?.trim())) return "left";
  // a question no card field holds: the answer is the person's words, handed on as they are
  if (q.input.kind === "words") return "given";
  let refused = false;
  const edit = async (method: string, params: Record<string, unknown>) => {
    const r = await turn.edit({ card: q.card, method, params, source });
    if (!r || r.refused) refused = true;
    return r;
  };
  const done = () => (refused ? "refused" : "applied") as "applied" | "refused";
  // a value of an effect (the loss coefficient): effect.set with that amount
  const effects = (q.fields ?? []).filter((f) => f.startsWith("effect:"));
  if (q.input.kind === "number" && effects.length) {
    const v = num(a[0]);
    if (v === null) return "left";
    const unit = unitIn(a[0], q.input.units) ?? q.input.unit;
    for (const f of effects) {
      const [row, field] = f.split("/");
      await edit("effect.set", { effect: row.slice("effect:".length), amounts: { [field]: { value: v, unit } } });
    }
    return done();
  }
  if (!parts.length) return "left";
  if (q.input.kind === "size") {
    const [x, y, z] = [num(a[0]), num(a[1]), num(a[2])];
    if (x === null || y === null || z === null) return "left";
    const unit = unitIn(a[2], q.input.units) ?? q.input.unit;
    for (const part of parts) await edit("part.edit", { part, changes: { size: { x, y, z }, unit } });
    return done();
  }
  if (q.input.kind === "number") {
    const v = num(a[0]);
    const field = (q.fields?.[0] ?? "").split("/")[1];
    if (v === null || !field) return "left";
    const unit = unitIn(a[0], q.input.units) ?? q.input.unit;
    // a recipe's property (the density a starter leaves waiting): part.property, a number in the field's unit
    if (PROPERTIES.includes(field)) {
      for (const part of parts) await edit("part.property", { part, name: field, value: v });
      return done();
    }
    // one dimension of a size (part:X/size.x): that dimension alone
    const dim = field.startsWith("size.") ? field.slice(5) : null;
    for (const part of parts) await edit("part.edit", { part, changes: dim ? { size: { [dim]: v }, unit } : { [field]: { value: v, unit } } });
    return done();
  }
  // a material: a library id, or a starter recipe (starter:<id>) copied once as the study's own recipe
  // (several parts at once are refused, name_held): the first part takes it, the others take it by name
  if (!a[0].startsWith("starter:")) {
    await edit("part.material", { parts, choice: { source: "library", name: a[0] } });
    return done();
  }
  await edit("part.material", { parts: [parts[0]], choice: { source: "starter", name: a[0] } });
  const read = await thought.card(q.card, { row: `part:${parts[0]}`, section: "material" }).catch(() => null);
  const own = read?.card.rows.find((r) => r.id === `part:${parts[0]}`)?.form?.sections.find((s) => s.id === "material")?.fields?.find((f) => f.id === "material")?.value as { named_material?: string } | undefined;
  if (own?.named_material && parts.length > 1) await edit("part.material", { parts: parts.slice(1), choice: { source: "mine", name: own.named_material } });
  starters.push(parts[0]);
  starterParts.push(...parts);
  return done();
}

/** the store's turn, for a script that goes on after the answers */
export const currentTurn = () => getAssistant().turn;
