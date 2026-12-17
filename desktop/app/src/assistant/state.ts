/**
 * The assistant's state: one small model,
 * one store, no polling. The panel, its button, the rail counters, the turn strip and the row marks
 * all read it; only the person's own acts change where it stands (it never opens by itself after
 * the first step).
 *
 *   phase   off · open-first · folded · asking · applied · checkup · settings   (phaseOf)
 *
 * Lifecycle (reduce):
 *   a NEW study's System card      open on the invitation (nothing sent, nothing focused)
 *   first touch of the card        folds it, quietly; never opens by itself afterwards
 *   leaving the System card        folds it too (the first step is over)
 *   the button, Ctrl+K             toggle; on the Model card they open the check-up
 *   Escape (focus in the panel)    folds it
 *   the head's model pill          the settings view and back
 *   "Off for this study"           no button; Ctrl+K still opens the settings view
 *
 * There is no model here: `turn` (what a model turn wrote, asked, refused, proposed) is set by the
 * demo page now and by the model loop later; `findings` and `toConfirm` by the service (study.checkup,
 * study.confirm) in stage B. Nothing typed is stored anywhere but this memory.
 */
import { useSyncExternalStore } from "react";
import type { ThoughtCardId } from "../screens/thought/types";

/** the model path: none chosen yet (the default), the API, a local model, or off for this study */
export type ModelPath = "none" | "api" | "local" | "off";

/** one line of what the part screen's helper proposes: what, its numbers, where they came from */
export interface ProposalRow {
  icon: string;
  name: string;
  text: string;
  source: "said" | "rule" | null;
}

/**
 * The part screen's side of a turn: its steps are handed over before the turn, what the turn made comes
 * back as a proposal (never applied by itself), and the person applies it or lets it go.
 */
export interface DraftSide {
  begin(): Promise<void>;
  end(keep: boolean): Promise<ProposalRow[]>;
  apply(): void;
  drop(): void;
}

export type View = "proposal" | "discover" | "invite" | "consent" | "asking" | "applied" | "checkup" | "settings";

export type Phase = "off" | "open-first" | "folded" | "proposal" | "asking" | "applied" | "checkup" | "settings";

/** where the person stands in the study: a card (with the frame's own row opener), the run, the answer */
export type Where = { kind: "card"; card: ThoughtCardId } | { kind: "run" } | { kind: "answer" } | { kind: "part" };

/** a value's source, said beside the field in the open row (the second lock) */
export type Source = "said" | "answer" | "proposed" | "catalogue" | "default" | "waiting" | "confirmed" | "estimate" | "file" | "rule";

/** the one mark on a closed row: only what needs the person (waiting for an answer, proposed) */
export interface RowMark {
  kind: "waiting" | "proposed";
  /** the proposed value, said in the mark ("20 °C") */
  value?: string;
  /** the mark's words as the service says them (row.marks.text), over the panel's own */
  text?: string;
}

/** a question the assistant asks instead of guessing: real unit boxes or catalogue choices */
export interface Question {
  id: string;
  /** "Size of the cells (all three the same)": the turn's words */
  title: string;
  /** the card and the rows it goes to */
  card: ThoughtCardId;
  rows: string;
  input: { kind: "size"; unit: string; units?: string[] } | { kind: "number"; unit: string; units?: string[] } | { kind: "material"; options?: { id: string; label: string }[] } | { kind: "words" };
  /** the row the answer goes to (its own way in: "describe your own material" opens it) */
  row?: string;
  /** the field paths the answer is written to (assistant.ask's `fields`) */
  fields?: string[];
  /** a line under it (why it asks: "no ready Li-ion cell material in the library") */
  note?: string;
}

/** one line of "phrase -> card": which words went to which card row, what was refused, what is proposed */
export interface Phrase {
  words: string;
  to: string;
  kind: "went" | "refused" | "proposed" | "asked";
}

/** one model turn, as the loop will report it (the demo's data for now) */
export interface Turn {
  /** the person's words, as given */
  words: string;
  stage: "asking" | "applied";
  /** what was done, in a sentence ("I put five parts side by side, PTFE on the barriers.") */
  did?: string;
  questions: Question[];
  phrases: Phrase[];
  /** the rail's counters: how many things the turn wrote to each card */
  wrote: Partial<Record<ThoughtCardId, number>>;
  /** the strip's count of written things ("5 parts, 2 effects, 1 goal") */
  made?: { parts?: number; effects?: number; goals?: number };
  /** things not said, waiting for an answer */
  waiting: number;
  /** values proposed and waiting for confirmation */
  proposals: number;
  /** the turn's snapshot (study.snapshot): Undo restores it */
  undoId?: string;
  /** closed-row marks by "card/row" */
  marks: Record<string, RowMark>;
}

/** one check-up finding: the service's model-free ones first, then the model's view (marked so) */
export interface Finding {
  id: string;
  kind: "blocks" | "confirm" | "attention" | "view";
  text: string;
  /** the card and row it is about (Go opens that row at that section) */
  card: ThoughtCardId;
  row?: string | null;
  section?: string | null;
  /** "Cell A, B, C · material" */
  rows?: string;
  actions: ("go" | "confirm" | "change" | "add" | "apply")[];
  /** an edit the finding offers itself (called by its button), besides a confirm */
  apply?: { method: string; params: Record<string, unknown> };
  /** study.confirm's params for this finding (the service's action) */
  confirm?: Record<string, unknown>;
  /** Change: where the proposed value is edited (the service's `change`) */
  change?: { card: ThoughtCardId; row: string; section?: string | null };
  /** the core's own line under it (the estimated properties) */
  core?: string;
}

export interface AssistantState {
  open: boolean;
  view: View;
  /** the view before the settings view (the pill toggles back to it) */
  before: View | null;
  /** the first step is over (touched, folded, moved on, or opened by hand): never opens by itself */
  firstDone: boolean;
  /** the study this state belongs to (a new study starts over) */
  study: number;
  path: ModelPath;
  /** a model is connected on that path (never in stage A, outside the demo) */
  connected: boolean;
  /** what the person is writing: memory only, sent only by Send */
  draft: string;
  turn: Turn | null;
  /** answers to the turn's questions, as typed, by question id (and box index) */
  answers: Record<string, string[]>;
  /** model-free findings from the service, and the model's own view (none without a model) */
  findings: Finding[];
  /**
   * where the check-up's findings come from: "flow" reads what thought.flow already says (a card's
   * needs, whether it can run) until study.checkup lands; "store": `findings` as set (the demo, stage B)
   */
  findingsFrom: "flow" | "store";
  /** values waiting for the person's confirmation (the pill's and the Run's count) */
  toConfirm: number;
  /** a model turn: running (calls going), asking (the person's answers wanted), idle */
  phase: "idle" | "running" | "asking";
  /** one keyed line in the panel (a helper's or a provider's failure, a stop) */
  notice: { key: string; vars?: Record<string, string> } | null;
  /** the part screen: what the last turn would do to the part, until it is applied or let go */
  proposal: ProposalRow[] | null;
  /** the model's redirect (request, limit, offer), shown quoted; null when none or dropped for a claim */
  redirect: { request: string; limit: string; offer: string } | null;
  /** the model names and the local address, this machine's settings (never the key) */
  models: { claude: string; local: string; endpoint: string };
  /** whether a key is stored (the shell says; null outside it) */
  keyStored: boolean | null;
}

export const INITIAL: AssistantState = {
  open: false,
  view: "invite",
  before: null,
  firstDone: false,
  study: 0,
  path: typeof localStorage === "undefined" ? "none" : (readPrefs().path ?? "none"),
  connected: false,
  draft: "",
  turn: null,
  answers: {},
  findings: [],
  findingsFrom: "flow",
  toConfirm: 0,
  phase: "idle",
  notice: null,
  proposal: null,
  redirect: null,
  models: {
    claude: (typeof localStorage === "undefined" ? undefined : readPrefs().claudeModel) || "claude-opus-5-5",
    local: (typeof localStorage === "undefined" ? undefined : readPrefs().localModel) || "",
    endpoint: (typeof localStorage === "undefined" ? undefined : readPrefs().endpoint) || "http://127.0.0.1:11434",
  },
  keyStored: null,
};

export type Action =
  | { type: "study"; fresh: boolean; where: Where | null; discover?: boolean }
  | { type: "left-study" }
  | { type: "card-touched" }
  | { type: "moved"; where: Where | null }
  | { type: "toggle"; where: Where | null }
  | { type: "fold" }
  | { type: "open"; view: View }
  | { type: "settings" }
  | { type: "path"; path: ModelPath }
  | { type: "draft"; text: string }
  | { type: "answer"; id: string; index: number; text: string }
  | { type: "seed"; state: Partial<AssistantState> };

/** the view a hand-made open lands on: the check-up on the Model card, else the turn's, else the invitation */
export function viewFor(s: AssistantState, where: Where | null): View {
  if (s.path === "off") return "settings";
  if (where?.kind === "card" && where.card === "model") return "checkup";
  if (s.proposal) return "proposal";
  if (s.turn) return s.turn.stage === "asking" ? "asking" : "applied";
  return "invite";
}

export function reduce(s: AssistantState, a: Action): AssistantState {
  switch (a.type) {
    case "study": {
      // a new study's System card opens the first step only while a model path is on, or once ever
      // for discovery while no path has been chosen; any other study starts folded
      const path = s.path === "off" ? "none" : s.path;
      const onSystem = a.fresh && a.where?.kind === "card" && a.where.card === "system";
      const on = path === "api" || path === "local";
      const first = onSystem && (on || !!a.discover);
      return { ...INITIAL, path, connected: s.connected, models: s.models, keyStored: s.keyStored, study: s.study + 1, open: first, view: on ? "invite" : "discover", firstDone: !first };
    }
    case "left-study":
      return { ...INITIAL, path: s.path === "off" ? "none" : s.path, connected: s.connected, models: s.models, keyStored: s.keyStored, study: s.study };
    case "card-touched":
      // not interested: the first touch of the card folds the first step (a draft in hand keeps it)
      if (s.firstDone) return s;
      if (s.open && (s.view === "invite" || s.view === "discover") && !s.draft.trim()) return { ...s, open: false, firstDone: true };
      return { ...s, firstDone: true };
    case "moved": {
      if (s.firstDone) return s;
      const onSystem = a.where?.kind === "card" && a.where.card === "system";
      if (onSystem) return s;
      return s.open && (s.view === "invite" || s.view === "discover") && !s.draft.trim() ? { ...s, open: false, firstDone: true } : { ...s, firstDone: true };
    }
    case "toggle":
      if (s.open) return { ...s, open: false, firstDone: true };
      return { ...s, open: true, view: viewFor(s, a.where), before: null, firstDone: true };
    case "fold":
      return s.open ? { ...s, open: false, firstDone: true } : s;
    case "open":
      return { ...s, open: true, view: a.view, before: a.view === "settings" ? s.view : null, firstDone: true };
    case "settings":
      if (s.view === "settings") return { ...s, view: s.before && s.before !== "settings" && s.before !== "discover" ? s.before : "invite", before: null };
      return { ...s, open: true, view: "settings", before: s.view, firstDone: true };
    case "path":
      // API and local are this machine's choice; "off" belongs to this study alone
      if (a.path === "api" || a.path === "local") writePrefs({ path: a.path });
      return { ...s, path: a.path };
    case "draft":
      return { ...s, draft: a.text };
    case "answer": {
      const was = s.answers[a.id] ?? [];
      const next = [...was];
      next[a.index] = a.text;
      return { ...s, answers: { ...s.answers, [a.id]: next } };
    }
    case "seed":
      return { ...s, ...a.state };
  }
}

/** the phase the lead's list names, read from the state */
export function phaseOf(s: AssistantState): Phase {
  if (!s.open) return s.path === "off" ? "off" : "folded";
  if (s.view === "invite" || s.view === "discover" || s.view === "consent") return "open-first";
  return s.view;
}

/* ---------------------------------------------------------------- the store */

let now: AssistantState = INITIAL;
const subs = new Set<() => void>();

export function dispatch(a: Action) {
  const next = reduce(now, a);
  if (next === now) return;
  now = next;
  for (const fn of subs) fn();
}

export function getAssistant(): AssistantState {
  return now;
}

const subscribe = (fn: () => void) => {
  subs.add(fn);
  return () => {
    subs.delete(fn);
  };
};

export function useAssistant(): AssistantState {
  return useSyncExternalStore(subscribe, () => now);
}

/** the turn alone: a card re-draws when the turn changes, not on every key typed in the panel */
export function useAssistantTurn(): Turn | null {
  return useSyncExternalStore(subscribe, () => now.turn);
}

/* ---------------------------------------------------------------- where the person stands */

/**
 * A screen says where the assistant stands (the thought frame: its card and its row opener; the run;
 * the answer). The newest claim wins; a screen leaving takes back only its own, so a screen still
 * animating out never clears the one that replaced it.
 */
export interface Claim {
  owner: string;
  where: Where;
  /** the card's own way to open a row at a section (the check-up's Go on the card on screen) */
  openRow?: (row: string, section?: string | null) => void;
  /** read the card again (after a confirm or an undo changed the study) */
  reload?: () => void;
  /** the part screen: a turn works on its draft and ends in a proposal */
  draft?: DraftSide;
}

let claims: Claim[] = [];
let claimNow: Claim | null = null;
const claimSubs = new Set<() => void>();

function claimChanged() {
  const top = claims[claims.length - 1] ?? null;
  if (top === claimNow) return;
  claimNow = top;
  for (const fn of claimSubs) fn();
}

export function claimWhere(c: Claim) {
  claims = [...claims.filter((x) => x.owner !== c.owner), c];
  claimChanged();
}

export function releaseWhere(owner: string) {
  claims = claims.filter((x) => x.owner !== owner);
  claimChanged();
}

export function getClaim(): Claim | null {
  return claimNow;
}

export function useClaim(): Claim | null {
  return useSyncExternalStore(
    (fn) => {
      claimSubs.add(fn);
      return () => {
        claimSubs.delete(fn);
      };
    },
    () => claimNow,
  );
}

export const sameWhere = (a: Where | null, b: Where | null) => (a?.kind === "card" && b?.kind === "card" ? a.card === b.card : a?.kind === b?.kind);

/* ---------------------------------------------------------------- this machine's choices */

/**
 * The model path chosen (API or local) and whether the one discovery opening has been shown: app
 * settings of this machine, never in a study. A convenience in localStorage: without it the panel
 * behaves as on a first start.
 */

interface Prefs {
  path?: "api" | "local";
  discovered?: boolean;
  claudeModel?: string;
  localModel?: string;
  endpoint?: string;
}
export function readPrefs(): Prefs {
  try {
    return JSON.parse(localStorage.getItem("mp.assistant.v1") ?? "{}") as Prefs;
  } catch {
    return {};
  }
}
export function writePrefs(p: Prefs) {
  try {
    localStorage.setItem("mp.assistant.v1", JSON.stringify({ ...readPrefs(), ...p }));
  } catch {
    /* storage unavailable */
  }
}
