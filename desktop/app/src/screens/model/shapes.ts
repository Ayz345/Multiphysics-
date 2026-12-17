/**
 * The shapes of the model station's cards as the service sends them
 * (protocol/PROTOCOL.md: model.summary, model.contract; cards.schema.json:
 * C1.open:*, C1.zeros, C2.vary). Typed here, read-only; api/types.ts keeps
 * card options loose on purpose.
 */
import type { Card, Flow, Json, Txt } from "../../api";

/* ------------------------------------------------------------ C1 */

export interface OpenOption {
  id: string; // "none" | "<capability>/<method>" | "value"
  label: Txt;
  hint?: Txt | null;
  capability?: Txt | null;
  tier?: string | null;
  cost?: string | null;
  limits?: Txt | null;
  ready?: boolean;
  not_built?: Txt | null;
  unit?: string;
}

export interface Hole {
  question: string;
  quantity: string;
  where: string;
  blocking: boolean;
  why: string;
  answer: Json;
  kind: "choice" | "state" | "field";
  key: string;
}

export interface ZeroLine {
  card: string;
  question: Txt;
  quantity: string;
  where: string;
  kind: string;
  provisional: string | null;
  status: Txt;
  item: Card & { hole?: Hole; quantity?: string; where?: string };
}

export interface FieldCard extends Card {
  detail?: Txt;
  exits?: Txt;
  hole?: Hole;
  quantity?: string;
  where?: string;
}

/* ------------------------------------------------------------ C2 */

export type VaryKind = "range" | "list" | "normal" | "uniform" | "free";

export interface VaryEntry {
  target: string;
  kind: VaryKind;
  low: number;
  high: number;
  steps: number;
  values: number[];
  mean: number;
  sd: number;
  source: string;
  correlated_with: string;
  correlation: number;
}

export interface VaryTarget {
  target: string;
  words: Txt;
  unit: string;
  value: Json;
  numeric: boolean;
  from: string;
  /** a method's or an engine's own setting (5d8f01b): folded away until asked for */
  internal?: boolean;
}

export interface VaryCard extends Card {
  ab?: { A: string; B: string; pairs: { target: string; A: number; B: number }[]; from: string };
  objective?: { goal: string | null; quantity: string | null; sense: string; of: string; subject_to: string; text: Txt; from: string };
}

/* ------------------------------------------------------------ C3: model.summary */

export interface Domain {
  id: string;
  capability: string;
  method: string;
  label: Txt;
  phenomenon: Txt;
  field: string;
  method_label: Txt;
  tier: string | null;
  cost: string | null;
  ready: boolean;
  where: string[];
  everywhere: boolean;
  why: Txt | null;
  /** a reason this service wrote itself, keyed (C3.reason.heat_loss / .asked); the resolver's own stay in why */
  reason?: Txt | null;
  reason_id?: string | null;
  /** the service's sentence for a missing reason, where why is null */
  why_absent?: Txt | null;
  pinned: boolean;
  kept: boolean;
  limits: Txt | null;
  constants: { total: number; from_library: number; stated: number; stated_names: string[]; declared: number };
}

export interface Coupling {
  /** what the target takes, from what, how often, keyed (C3.takes / .material), 5d8f01b on */
  line?: Txt;
  /** the source by key (C3.source.method / .engine / .material / .stated / .other), 3da6266 on */
  from_name?: Txt;
  quantity: string;
  where: string;
  from: string;
  to: string;
  from_words: Txt;
  to_words: Txt;
  cadence: string;
  cadence_words: Txt;
}

export interface EngineUse {
  id: string;
  engine: string;
  usage: string;
  label: Txt;
  usage_words: Txt;
  produces: string[];
  why: Txt | null;
  why_absent?: Txt | null;
  config: string | null;
  pinned: boolean;
  bodies: string[];
  cost: string | null;
}

export interface Summary {
  bodies: { body: string; phenomena: string[]; engines: string[]; couplings: number[] }[];
  domains: Domain[];
  couplings: Coupling[];
  engines: EngineUse[];
  constants: { constants: number; from_library: number; stated: number };
  /** how many couplings the file states */
  couplings_stated?: number;
  /** where the file states none: the ones the resolver would derive, on a copy */
  couplings_derived?: { note: Txt; couplings: Coupling[] } | null;
}

/* ------------------------------------------------------------ C4: model.contract */

export interface GoalLine {
  goal: string;
  ask: string | null;
  quantity: string;
  describe: Txt;
  limit: { source: string | null; judged: Json; judged_value: number | null; judged_unit: string | null; shown: Json[]; account: Txt | null };
  /** the goal line as the sentence chip says it, keyed (service 3ee3205 on) */
  line?: Txt;
}

export interface Missing {
  text: Txt;
  detail: Txt | null;
  blocking: boolean;
}

export interface Contract {
  will_answer: {
    goals: GoalLine[];
    asked_as: Txt | null;
    /** C4.asked_as, keyed (service 3ee3205 on) */
    asked_as_line?: Txt;
    conditions: Txt[];
    /** C4.condition lines, keyed */
    condition_lines?: Txt[];
    will_run: { what: Txt; where: string; why: Txt | null; cost: string | null; ready: boolean; status: Json }[];
  };
  will_not_tell: {
    unconnected: Txt[];
    reads_zero: Txt[];
    /** C4.reads_zero.* lines, keyed (quantity_id, body), the core's sentence in `core` */
    reads_zero_lines?: (Txt & { core?: Txt })[];
    method_limits: { what: Txt; limit: Txt }[];
    missing: Missing[];
    nothing_missing: Txt | null;
    notes: Txt[];
    resolver_notes: Txt[];
  };
  cost: {
    runs: number;
    runs_kind: string;
    pieces: { what: Txt; kind: string; cost: string; engine_cost?: Txt }[];
    slowest: string;
    sentence: Txt;
    /** C4.runs, counted, keyed (count, slowest, slowest_id) */
    line?: Txt;
    time_and_disk: Txt;
  };
  can_run: {
    state: "ready" | "sound_but_machine_missing" | "not_yet" | "not_exercised" | string;
    text: Txt;
    describe?: Txt[];
    ready: boolean;
    wired: boolean;
    not_exercised: Txt[];
    problems: Txt[];
    unavailable: Txt[];
    also_missing: Txt[] | Txt | null;
    /** keyed reasons it cannot run here (C4.blocked.engine, C4.blocked.goal_zero), service 5d8f01b on */
    reasons?: Txt[];
    starts_refused: Json[];
  };
  where_numbers_came_from: { body: string; values: { name: string; tier: string; describe: Txt }[] }[];
  /** what each goal's answer stands on, keyed (assumption.zero.*): "No heat leaves Box 1 ..." */
  assumptions?: { goal: string; assumptions: Txt[] }[];
  /** not blocking (C4.warning.nothing_drives) */
  warnings?: Txt[];
  /** the open questions as C1.zeros says them (C4.missing.assumed / .open) */
  missing_lines?: Txt[] | null;
}

/* ------------------------------------------------------------ helpers */

export const isTxt = (x: unknown): x is Txt => !!x && typeof x === "object" && "text" in (x as object) && "source" in (x as object);

export function txts(x: unknown): Txt[] {
  if (!x) return [];
  if (Array.isArray(x)) return x.filter(isTxt);
  return isTxt(x) ? [x] : [];
}

/** C1.open cards in flow order (the solver's question cards; the zeros list is not one of them) */
export function openCards(flow: Flow | null): Card[] {
  return (flow?.cards ?? []).filter((c) => c.id.startsWith("C1.open:"));
}

export function holeKind(card: Card): "choice" | "state" | "field" {
  if (card.kind === "info") return "field";
  if (card.kind === "number_unit") return "state";
  return "choice";
}

export function summaryOf(flow: Flow | null): Summary | null {
  const v = flow?.cards.find((c) => c.id === "C3.model")?.value;
  return v && typeof v === "object" ? (v as unknown as Summary) : null;
}

export function contractOf(flow: Flow | null): Contract | null {
  const v = flow?.cards.find((c) => c.id === "C4.contract")?.value;
  return v && typeof v === "object" ? (v as unknown as Contract) : null;
}

/** the bodies a C1 question is about: "*" and "-" mean the whole model */
export function bodiesOf(where: string | undefined, all: string[]): string[] {
  if (!where || where === "*" || where === "-") return all;
  return all.includes(where) ? [where] : [];
}

/** a number as a person reads it: no float noise, exponent only for the very large and small */
export function fmt(x: number | null | undefined): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return "";
  const a = Math.abs(x);
  if (a !== 0 && (a >= 1e6 || a < 1e-3)) return x.toExponential(2).replace("e+", "e");
  return String(+x.toPrecision(6));
}
