/**
 * The shapes the Run and Answer stations read, as the service sends them
 * (protocol/PROTOCOL.md: run.*, result.*, machine.engines;
 * protocol/results.schema.json). Typed here, read-only.
 */
import type { Json, RunStatus, Scene, Txt } from "../../api";

export interface Disk {
  path?: string;
  free_bytes: number | null;
  total_bytes: number | null;
  drive?: string;
}

export interface Status extends RunStatus {
  state: "starting" | "compiling" | "running" | "saving" | "done" | "failed" | "cancelled" | "interrupted";
  folder: string;
  pid?: number;
  started?: string;
  heartbeat?: string;
  finished?: string;
  title?: string;
  study_type?: string;
  runs_done?: number;
  runs_total?: number;
  last_run?: string;
  error?: Json;
  /** the failure in plain words, keyed (run.failed.plain / .fenced), service 5d8f01b on */
  error_plain?: Json;
  reasons?: Json;
  fenced?: boolean;
  fenced_says?: Json;
  interrupted?: Json;
  state_written?: string;
  saved?: string;
  saved_label?: string | null;
  summary?: Json;
  disk?: Json;
  cancel_requested?: boolean;
  fence?: boolean;
}

export interface LogLine {
  line: number;
  time: string;
  text: string;
  source: string;
}

export interface Verdict {
  passed: boolean;
  worst: number;
  limit: number;
  margin: number;
  words: Txt;
}

export interface BodyAnswer {
  body: string;
  signal: string | null;
  final?: number;
  max?: number;
  min?: number;
  max_at_s?: number;
  min_at_s?: number;
  waiting_samples?: number;
  held_from_s?: number | null;
  verdict?: Verdict;
  time_beyond_s?: number | null;
  time_beyond_refused?: Txt;
  /** where the largest/smallest value was (a reduction's own place, or a recorded field's), with its ties */
  extreme?: Extreme | null;
  account?: { what: Txt; said: Txt }[];
  missing?: Txt;
}

export interface Extreme {
  value: number;
  operator: string;
  at_m?: number[] | null;
  ties?: number | null;
  t?: number | null;
  along?: number | null;
  samples_at_extreme?: number;
  field?: string;
  near?: { band: number; places: number; box_m: number[][]; share_of_spread: number } | null;
}

export interface Judged {
  id: string;
  label: Txt;
  compare: "max" | "min" | string;
  value: number;
  unit: string;
  describe: Txt;
  source: Txt | null;
}

export interface GoalAnswer {
  goal: string;
  /** what this answer stands on, keyed (assumption.zero.*: "No heat leaves Box 1 ..."); null for a run saved before 5d8f01b */
  assumptions?: Txt[] | null;
  /** its value never moved; flat_words is result.flat */
  flat?: boolean;
  flat_words?: Txt | null;
  ask: string | null;
  quantity: string;
  where: string[];
  reduce: string;
  unit: string | null;
  describe: Txt;
  /** the answer said with its unit (result.goal.line: a temperature in °C), over the core's describe */
  line?: Txt | null;
  limit: {
    source: string | null;
    source_words: Txt | null;
    judged: Judged | null;
    shown: { source: string; describe: Txt }[];
    said: Txt | null;
    /** the unit (and value) the person typed the limit in; null: not kept (an older run) */
    shown_unit?: string | null;
    shown_value?: number | null;
  };
  share: boolean;
  bodies: BodyAnswer[];
  value: number | null;
  value_body: string | null;
  value_max: number | null;
  crossing?: { never: false; at_s: number; body: string } | { never: true; through_s: number | null; words?: Txt } | { refused: Txt };
  passed?: boolean | null;
}

export interface TrustItem {
  /** false: the service says this item is not to be shown here (coupling without coupled solvers, noise without Monte Carlo) */
  shown?: boolean;
  id: string;
  label: Txt;
  value: Json;
  state: "fine" | "look" | "bad" | null;
  words: Txt | null;
  flagged_by: string | null;
  bands?: { fine_at_or_below: number; look_at_or_below: number; from: string };
}

export interface Trust {
  state: "fine" | "look" | "bad";
  items: TrustItem[];
  note: Txt;
}

export interface RunRow {
  index: number;
  label: string;
  assignments: Record<string, number>;
  ok: boolean;
  error: string;
  cancelled: boolean;
  goals: { goal: string; quantity: string; final?: number | null; max?: number | null; min?: number | null; body?: string | null }[];
}

export interface VaryEntry {
  target: string;
  kind: string;
  low: number;
  high: number;
  steps: number;
  values: number[];
  mean: number;
  sd: number;
}

export interface Ladder {
  target: string;
  levels: number[];
  values: (number | null)[];
  h: (number | null)[];
  order: number | null;
  extrapolated: number | null;
  band: number | null;
  describe: string;
}

export interface Estimate {
  quantity: string;
  region: string | null;
  value: number | null;
  discretisation: number | null;
  statistical: number | null;
  parametric: number | null;
  dominant: string | null;
  describe: string;
  ladders: Ladder[];
}

/** what one run of a many-run study had set (5d8f01b): a load by its catalogue label and unit */
export interface Varied {
  target: string;
  id: string;
  label: Txt | null;
  unit: string | null;
  value: number | null;
}

export interface GridFigure {
  kind: "grid";
  targets: string[];
  points: { label: string; assignments: Record<string, number>; ok: boolean; values: Record<string, number | null>; varied?: Varied[] }[];
  target_info?: Varied[];
  worst?: Record<string, { value: number; label: string }>;
}

export type Figure =
  | { kind: "single" }
  | GridFigure
  | (Omit<GridFigure, "kind"> & { kind: "corners" })
  | { kind: "tornado"; goal: string; reference: number | null; bars: { target: string; name: string; low?: { value: number; change: number; at: number; label: string }; high?: { value: number; change: number; at: number; label: string }; span: number | null }[]; most_influential: Json }
  | { kind: "histogram"; samples: Record<string, (number | null)[]>; answer: Json }
  | { kind: "pairs"; pairs: { goal: string; A: { label: string; value: number | null }; B: { label: string; value: number | null }; difference: number | null; percent: number | null }[] }
  | { kind: "ranking"; reference: number | null; ranked: { label: string; value: number | null; ok: boolean; error: string; change: number | null }[] }
  | { kind: "ladders"; estimates: Estimate[] }
  | { kind: "search"; answer: Json; points: { label: string; assignments: Record<string, number>; ok: boolean; max: number | null; final: number | null }[] }
  | { kind: "differences"; lines: string[] };

export interface StudyResult {
  study_type: string;
  summary: Txt[];
  describe: Txt[];
  answer: Json;
  estimates: Estimate[];
  best: string | null;
  runs: RunRow[];
  vary: VaryEntry[];
  figure: Figure;
  /** uncertainty only: how many samples came back, and whether they are enough for the tails */
  sampling?: {
    status: string;
    requested: number;
    goals: { goal: string; quantity: string; requested: number; valid: number; invalid: unknown[] | number; not_returned: number; status: string; withheld: boolean | null; few_for_tails: boolean; few_for_tails_words?: Txt | null }[];
    threshold: { tails: number };
  } | null;
}

export interface Opened {
  folder: string;
  run_folder: string | null;
  title: string;
  study_type: string;
  record: { schema: string; version: number; saved_at: string; study_digest: string };
  within: Json;
  said: Txt[];
  cancelled: boolean;
  cancelled_words: Txt | null;
  samples: number;
  t_end_s: number | null;
  goals: GoalAnswer[];
  study_result: StudyResult | null;
  trust: Trust;
  account: Record<string, Txt[]>;
  live_series: Txt;
}

export interface SeriesOut {
  name: string;
  t: number[];
  v: (number | null)[];
  points: number;
  of: number;
  waiting: number;
  waiting_until_s: number | null;
  held_from_s: number | null;
  min: number | null;
  max: number | null;
  refused?: Txt;
}

export interface SignalInfo {
  name: string;
  label?: Txt;
  quantity?: string;
  body?: string | null;
  kind: string;
  unit?: string | null;
  waiting?: number;
  held_from_s?: number | null;
  invalid?: boolean;
  withheld: Txt | null;
  recorded?: boolean;
  internal?: boolean;
}

export interface TintedScene {
  /** a many-run study: which run the scene shows (the headline's unless one was asked for) and the others */
  run?: { index: number; label: string; headline: boolean; choices: { index: number; label: string; headline: boolean }[] } | null;
  /** the range over every run the study kept (3da6266): one colour scale for a map's runs */
  range_all?: { min: number | null; max: number | null; unit?: string | null; runs?: number } | null;
  quantity: string;
  t: number | null;
  range: { min: number | null; max: number | null };
  scene: Omit<Scene, "bodies"> & { bodies: (Scene["bodies"][number] & { tint: { signal: string; value: number | null; t?: number; why?: Txt; extreme?: Extreme | null } | null })[] };
}

export interface Engine {
  id: string;
  label: Txt;
  modes: Record<string, string[]>;
  needs: string[];
  cost: string;
  detect: string;
  note: Txt | null;
  meshes: boolean;
  check: { method: string; exercised: boolean; why: Txt | null };
  /** true where the file lookups found all it needs (never a check's answer) */
  found?: boolean | null;
  /** the file lookups' state alone (machinefind.found); older services said not_checked / unusable */
  found_state?: FoundState | null;
  found_words?: Txt | null;
  found_by?: Json;
  version?: string | null;
  version_note?: Txt | null;
  native_bridge?: boolean;
  uses?: { use: string; runs_where: string | null }[];
  check_here?: { method: string; native_only: boolean; wsl_on_press?: boolean; last: Json } | null;
  /** (a) found on this computer, by file lookups only */
  here?: Here | null;
  /** (b) this study's connection */
  connection?: Connection | null;
}

export type FoundState = "found" | "partly" | "not_found" | "elsewhere" | "not_looked_up" | "not_checked" | "unusable";

export interface HereItem {
  what: "program" | "package" | "python" | "geant4";
  name: string;
  path: string;
  version: string | null;
  from: string;
  base_missing?: string;
}

export interface Here {
  state: FoundState;
  runs_where: string | null;
  items: HereItem[];
  missing: { what: string; name: string; runs_where?: string }[];
  words: Txt;
}

export interface Offer {
  id: string;
  use: string;
  field: "executable" | "python";
  value: string;
  from: string;
  words: Txt;
}

export interface UseConnection {
  use: string;
  state: "complete" | "missing" | "unreadable";
  runs_where?: string;
  missing: string[];
  said: Txt | null;
  dead: { field: string; path: string; said: Txt }[];
  offers: Offer[];
}

export interface Connection {
  state: "not_used" | "complete" | "missing";
  uses: UseConnection[];
  words: Txt | null;
}

export interface Machine {
  engines: Engine[];
  study_uses: Json[];
  last_compile_refused_starts: Json[];
  fence: { policy: string; starts: Json[] };
  on_path: Record<string, boolean>;
  /** the methods that run in the app itself; `ready` is always null: a study's compile says that */
  builtin?: { ready: null; methods_built?: number; text?: Txt | null; not_claimed?: Txt | null } | null;
}

export const LIVE_STATES = ["starting", "compiling", "running", "saving"] as const;
export const isLive = (s: string | undefined) => !!s && (LIVE_STATES as readonly string[]).includes(s);
