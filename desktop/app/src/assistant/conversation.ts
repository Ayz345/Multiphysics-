/**
 * The panel's conversation with the model loop: Send (and the one-line correction, and the last touch)
 * start a turn through the helper (./host) and the pure turn driver (./loop), whose calls go to the
 * service's guarded entry and whose questions, mapping, redirect and summary land in the panel's store.
 *
 *   sendWords(text)    the path the person chose (Claude API, local model; a stand-in in a dev page with
 *                      ?assistant-stub=perfect|careless|replay); the helper started once, its ready awaited;
 *                      on the Claude path the first turn of a session asks first what leaves this computer
 *   consent(yes)       the answer to that
 *   answerAsk(a)       "Apply to the cards" while the model asks: the person's own edits, then person.answer
 *   stopTurn()         Stop: turn.cancel, the snapshot restored when the turn ends
 *
 * Nothing the person writes is stored: the conversation is held in memory by the loop, for assistant.apply.
 */
import { api } from "../api";
import { ServiceError, type Txt } from "../api/types";
import type { ThoughtCardId } from "../screens/thought/types";
import { THOUGHT_CARDS } from "../screens/thought/types";
import { questionOf, summaryTurn } from "./connect";
import { helperHost, HostError, type HelperPath } from "./host";
import { PROVIDER_KEYS, TurnLoop, type AskedQuestion, type MappingRow } from "./loop";
import type { ServiceQuestion } from "./mock";
import { assistantService, rowName } from "./service";
import { dispatch, getAssistant, getClaim, type AssistantState, type Phrase, type Turn } from "./state";
import { turn as turnApi, writeOne } from "./turn";

type Tx = (t: Txt | null | undefined) => string;
type T = (k: string, v?: Record<string, string | number>) => string;

let tx: Tx = (x) => x?.text ?? "";
let t: T = (k) => k;
let afterEdit: () => void = () => undefined;

/** the dock gives the conversation its words and what follows an edit (the scene, the save) */
export function configureConversation(c: { tx: Tx; t: T; afterEdit: () => void }) {
  tx = c.tx;
  t = c.t;
  afterEdit = c.afterEdit;
}

const STUBS = ["perfect", "careless", "replay"] as const;

/** the path a turn would take now: the person's choice; in a dev page a stand-in asked for by the URL */
export function pathFor(s: AssistantState): HelperPath | null {
  if (import.meta.env.DEV && typeof location !== "undefined") {
    const stub = new URLSearchParams(location.search).get("assistant-stub");
    if (stub && (STUBS as readonly string[]).includes(stub)) return stub as HelperPath;
  }
  return s.path === "api" ? "claude" : s.path === "local" ? "local" : null;
}

/** whether Send can start a turn: a path, a host, and on the Claude path a stored key */
export function canSend(s: AssistantState): boolean {
  const p = pathFor(s);
  if (!p || !helperHost()) return false;
  if (p === "claude") return s.keyStored === true;
  if (p === "local") return !!s.models.endpoint.trim();
  return true;
}

/* ---------------------------------------------------------------- the panel's side of the loop */

let current: Turn | null = null;
const show = (patch: Partial<Turn>) => {
  current = { ...(current ?? blank("")), ...patch };
  dispatch({ type: "seed", state: { turn: current } });
};
const blank = (words: string): Turn => ({ words, stage: "applied", questions: [], phrases: [], wrote: {}, waiting: 0, proposals: 0, marks: {} });

const CARD_OF: Record<string, ThoughtCardId> = { part: "system", contacts: "system", effect: "effects", goal: "question", study: "question", solver: "model", links: "model" };

/** "part:Hücre A/size" -> "Sistem · Hücre A · Ölçü" (a field path in the card's words) */
function pathWords(to: string | string[]): string {
  const one = (p: string) => {
    const [row, field] = p.split("/");
    const kind = row.split(":")[0];
    const card = CARD_OF[kind];
    const label = field ? tx({ key: `part.field.${field.split(".")[0]}`, text: field, source: "app" } as Txt) : "";
    return [card ? t(`assistant.card.${card}`) : null, row.includes(":") ? rowName(row) : null, label || null].filter(Boolean).join(" · ");
  };
  const list = Array.isArray(to) ? to : [to];
  return list.length > 1 ? `${one(list[0])} (+${list.length - 1})` : one(list[0] ?? "");
}

function phraseOf(r: MappingRow): Phrase {
  const said = r.status === "refused" && r.text ? (typeof r.text === "string" ? r.text : tx(r.text as Txt)) : "";
  // the entry's own sentences begin with the parameter's path; the row's words already name the field
  const why = said.replace(/^[a-z_]+(\.[\w+-]+)*:\s+/, "");
  return { words: r.words ? `«${r.words}»` : t("assistant.map.unsaid"), to: [pathWords(r.to), why].filter(Boolean).join(" · "), kind: r.status };
}

const loop = new TurnLoop({
  send: async (m) => {
    const h = helperHost();
    if (!h) throw new HostError("assistant.helper.not_running");
    await h.send(m);
  },
  call: (method, params) => api.call(method, params),
  missing: (e) => e instanceof ServiceError && e.code === -32601,
  snapshot: async (label) => (await assistantService.snapshot(label))?.id ?? null,
  restore: async (id) => !!(await assistantService.restore(id)),
  digests: async () => {
    const out: Record<string, unknown> = {};
    for (const card of THOUGHT_CARDS) out[card] = await api.call("thought.digest", { card }).catch(() => null);
    return out;
  },
  tools: async () => ((await api.call<{ tools?: unknown[] }>("assistant.tools", {}).catch(() => ({ tools: [] }))).tools ?? []),
  reload: () => {
    getClaim()?.reload?.();
    afterEdit();
  },
  write: async (q, a) => {
    const status = await writeOne(questionOf(q as unknown as ServiceQuestion, tx), a);
    return { status, ...(status === "given" ? { value: a.map((x) => x.trim()).filter(Boolean).join(" ") } : {}) };
  },
  language: () => (typeof document !== "undefined" && document.documentElement.lang === "tr" ? "tr" : "en"),
  ui: {
    phase: (p) => dispatch({ type: "seed", state: { phase: p, ...(p === "asking" ? { open: true, view: "asking" } : {}) } }),
    notice: (key, vars) => dispatch({ type: "seed", state: { notice: key ? { key, vars } : null, ...(key ? { open: true } : {}) } }),
    asked: (qs: AskedQuestion[]) => {
      const questions = qs.map((q) => questionOf(q as unknown as ServiceQuestion, tx));
      show({ stage: "asking", questions, waiting: questions.length });
      dispatch({ type: "seed", state: { answers: {}, view: "asking", open: true } });
    },
    mapping: (rows) => show({ phrases: rows.map(phraseOf) }),
    redirect: (r) => dispatch({ type: "seed", state: { redirect: r } }),
    ended: async ({ stop, restored, snapshot }) => {
      // the part screen: what the turn made of the draft is a proposal, shown on its stage
      const side = getClaim()?.draft;
      const rows = side ? await side.end(!restored).catch(() => []) : [];
      if (side && !restored) {
        current = { ...(current ?? blank("")), stage: "applied", questions: [], waiting: 0 };
        dispatch({ type: "seed", state: { turn: current, proposal: rows.length ? rows : null, view: rows.length ? "proposal" : "applied", open: true, ...(stop === "turn_limit" ? { notice: { key: "assistant.error.turn_limit" } } : {}) } });
        return;
      }
      if (restored) {
        turnApi.forget();
        current = null;
        // a line already said (no guarded entry) stays: it is why the turn stopped
        const notice = getAssistant().notice ?? { key: stop === "ended" ? "assistant.helper.ended" : "assistant.turn.cancelled" };
        dispatch({ type: "seed", state: { turn: null, answers: {}, view: "invite", notice } });
        return;
      }
      const s = snapshot ? await assistantService.summary(snapshot).catch(() => null) : null;
      const words = current?.words ?? "";
      const phrases = current?.phrases ?? [];
      current = s ? { ...summaryTurn(s, { words, phrases }), stage: "applied", questions: [], waiting: 0 } : { ...(current ?? blank(words)), stage: "applied", questions: [] };
      dispatch({ type: "seed", state: { turn: current, view: "applied", open: true, ...(stop === "turn_limit" ? { notice: { key: "assistant.error.turn_limit" } } : {}) } });
    },
  },
});

/* ---------------------------------------------------------------- the helper */

let started: HelperPath | null = null;
let waitReady: { resolve: () => void; reject: (e: HostError) => void } | null = null;
let wired = false;

function wire() {
  const h = helperHost();
  if (!h || wired) return;
  wired = true;
  h.onLine((raw) => {
    let type = "";
    let m: Record<string, unknown> = {};
    try {
      m = JSON.parse(raw) as Record<string, unknown>;
      type = String(m.type ?? "");
    } catch {
      return;
    }
    if (type === "ready") {
      waitReady?.resolve();
      waitReady = null;
      return;
    }
    if (waitReady && type === "error") {
      // a failure before the helper is ready (its library missing): said by its type
      const detail = String(m.detail ?? "");
      waitReady.reject(new HostError(detail ? `provider:${detail}` : "assistant.helper.start"));
      waitReady = null;
      return;
    }
    void loop.line(raw);
  });
  h.onEnded(() => {
    started = null;
    if (waitReady) {
      waitReady.reject(new HostError("assistant.helper.ended"));
      waitReady = null;
    }
    void loop.lost();
  });
}

async function ensureStarted(path: HelperPath, s: AssistantState) {
  const h = helperHost();
  if (!h) throw new HostError("assistant.helper.none");
  wire();
  if (started === path && (await h.running().catch(() => false))) return;
  const model = path === "claude" ? s.models.claude : path === "local" ? s.models.local || null : null;
  const endpoint = path === "local" ? s.models.endpoint : null;
  const ready = new Promise<void>((resolve, reject) => {
    waitReady = { resolve, reject };
    setTimeout(() => {
      if (waitReady) {
        waitReady.reject(new HostError("assistant.helper.silent"));
        waitReady = null;
      }
    }, 20000);
  });
  await h.start(path, model, endpoint);
  await ready;
  started = path;
}

const keyedNotice = (e: unknown) => {
  const key = e instanceof HostError ? e.key : "assistant.helper.start";
  if (key.startsWith("provider:")) {
    const detail = key.slice("provider:".length);
    dispatch({ type: "seed", state: { notice: { key: PROVIDER_NOTICE(detail), vars: { detail } }, open: true } });
  } else dispatch({ type: "seed", state: { notice: { key: noticeKey(key) }, open: true } });
};

const PROVIDER_NOTICE = (detail: string) => PROVIDER_KEYS[detail] ?? "assistant.error.provider";
/** the shell's and the bridge's keyed strings, as the panel's table has them ("key.empty" -> "assistant.key.empty") */
const noticeKey = (key: string) => (key.startsWith("key.") ? `assistant.${key}` : key);

/* ---------------------------------------------------------------- what the panel calls */

let consentGiven = false;
let pending: string | null = null;

export async function sendWords(text: string): Promise<void> {
  const words = text.trim();
  if (!words || loop.running) return;
  const s = getAssistant();
  const path = pathFor(s);
  if (!path) {
    dispatch({ type: "seed", state: { notice: { key: "assistant.path.none" }, open: true } });
    return;
  }
  const side = getClaim()?.draft;
  if (side && path === "local") {
    // building a part is the Claude path's, until a local model is measured on it
    dispatch({ type: "seed", state: { notice: { key: "assistant.part.local" }, open: true } });
    return;
  }
  if (path === "claude" && !consentGiven) {
    // once per session, before the first turn on the hosted path: what leaves this computer
    pending = words;
    dispatch({ type: "seed", state: { open: true, view: "consent" } });
    return;
  }
  try {
    await ensureStarted(path, s);
  } catch (e) {
    keyedNotice(e);
    return;
  }
  current = blank(words);
  dispatch({ type: "seed", state: { draft: "", turn: null, proposal: null, answers: {}, notice: null, redirect: null, firstDone: true } });
  // before the turn's snapshot: a turn taken back gives this draft back
  await side?.begin().catch(() => undefined);
  const ok = await loop.begin(words).catch((e) => {
    keyedNotice(e);
    return false;
  });
  if (ok) show({ words, stage: "applied" });
}

export function consent(yes: boolean) {
  const words = pending;
  pending = null;
  if (!yes) {
    dispatch({ type: "seed", state: { view: "invite" } });
    return;
  }
  consentGiven = true;
  dispatch({ type: "seed", state: { view: "invite" } });
  if (words) void sendWords(words);
}

export function asking(): boolean {
  return loop.asking;
}

export async function answerAsk(answers: Record<string, string[]>): Promise<void> {
  await loop.answer(answers);
}

export async function stopTurn(): Promise<void> {
  await loop.cancel();
}

/** a new study: the conversation starts over, the helper is left running */
export function forgetConversation() {
  loop.forget();
  current = null;
}

/** dev tests: the loop itself */
export const __loop = loop;
