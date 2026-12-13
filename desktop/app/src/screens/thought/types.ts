/**
 * The thought cards' shapes, as protocol/cards.schema.json `$defs/thought_*` has them
 * (PROTOCOL.md "Thought cards"). Fields the schema leaves open (a row kind's own data, a
 * section's extras) are typed where the fixtures show them and kept optional.
 */
import type { Json, Txt } from "../../api/types";

export type ThoughtCardId = "system" | "effects" | "question" | "model";
export type RailId = ThoughtCardId | "answer";
export const THOUGHT_CARDS: readonly ThoughtCardId[] = ["system", "effects", "question", "model"] as const;

/** `open` in thought.card and in every edit: the one open row, and the part of its form in focus */
export interface OpenRowRef {
  row: string;
  section?: string | null;
}

export interface ThoughtFlow {
  version: "thought/1";
  rail: { id: RailId; label: Txt; state: "done" | "here" | "open" | "later" }[];
  cards: { id: ThoughtCardId; title: Txt; label?: Txt; reached: boolean; complete: boolean; needs: Txt | null }[];
  current: ThoughtCardId;
  current_rule?: Txt;
  /** the keyed A1.default_title while unnamed, else the person's words (0793ed9); a string before it */
  title: Txt | string;
  resolved: boolean;
  opened_as?: "new" | "draft" | "file" | "copy" | "example";
  file?: Record<string, Json>;
  said_on_load?: Txt[];
  run?: { can_run: boolean; state: string; folder: Txt } | null;
  /** the assistant's counts (PROTOCOL.md "Assistant"): proposals to confirm, grouped; fields still waiting */
  pending?: AssistantPending;
}

/** thought.flow `pending`: proposals grouped by field and value (one to confirm, n fields), fields waiting */
export type AssistantPending = { confirm: number; confirm_fields: number; waiting: number; groups?: Json[] };

/** a field's source (PROTOCOL.md "Assistant", Source marks) */
export type FieldSource = "stated" | "catalogue" | "proposed" | "confirmed" | "default" | "estimate" | "waiting" | "file";

/** a row's marks: the one that needs action on the closed row, and the counts behind it */
export type RowMarks = { action: "waiting" | "proposed" | null; waiting: number; proposed: number; defaults: number; estimates: number; text: Txt | null };

export interface Pill {
  id: string;
  text: Txt;
  /** the form section a click on the pill opens, or null */
  opens: string | null;
  tone: "plain" | "chosen" | "warn" | "muted";
}

export type FieldKind =
  /** a part from a STEP / BREP file: read, not edited */
  | "part_file"
  /** a part made of others: its pieces and the one operation, read, not edited */
  | "part_recipe"
  | "number_unit"
  | "number"
  | "int"
  | "choice"
  | "checklist"
  | "text"
  | "parts"
  | "face"
  | "material"
  | "table"
  | "bool"
  | "size"
  | "position"
  | "turn"
  | "repeat"
  | "duration"
  | "quantity"
  | "limit"
  /** a part that leans on another's face (part.edit {place}): its relation, said by the field's display */
  | "place";

/** a choice of a choice / checklist / parts / face field (the fixtures' shape) */
export interface FieldChoice {
  id: string;
  label: Txt;
  chosen?: boolean;
  available?: boolean;
  why_not?: Txt | null;
  help?: Txt | null;
}

export interface Field {
  id: string;
  label: Txt;
  kind: FieldKind;
  value: Json;
  unit: string | null;
  units: string[];
  default: Json;
  required: boolean;
  /** the value is a default the card says out loud as an assumption */
  assumed: boolean;
  /** you, default, catalogue, material, stated (file) */
  from: string;
  /** where the value came from (the assistant's lock 2): stated, catalogue, proposed, confirmed, default, estimate, waiting, file */
  source?: FieldSource;
  hint?: Txt | null;
  help?: Txt | null;
  minimum?: number | null;
  /** the minimum itself is not allowed (a thickness, a resistance: above zero) */
  minimum_exclusive?: boolean;
  maximum?: number | null;
  choices?: FieldChoice[] | null;
  /** seen in the fixtures: a field that cannot be used here, and why */
  available?: boolean;
  why_not?: Txt | null;
  /** seen in the fixtures: how the value reads (turn, repeat, material) */
  display?: Txt | null;
  /** seen in the fixtures: the read a material field searches (catalog.materials) */
  search?: string;
}

export interface Curve {
  t_s: number[];
  value: number[];
  unit: string;
  duration_s: number;
  t_unit?: string;
  edges_s?: number[];
}

/** a material's real property (the system card's material section) */
export interface Property {
  name: string;
  label: Txt;
  value: number;
  unit: string;
  tier: string | null;
  source: Txt | null;
}

export interface Section {
  id: string;
  label?: Txt | null;
  fields?: Field[];
  choices?: Json;
  info?: Txt[];
  curve?: Curve;
  totals?: Json;
  faces?: Json;
  levels?: Json;
  families?: Json;
  /** effects card, the open row's time section: what the part receives with its other sources (S17) */
  combined?: Json;
  /** the system card's material section */
  properties?: Property[];
  [extra: string]: Json | Field[] | Txt | Txt[] | Curve | Property[] | undefined | null;
}

export interface Form {
  sections: Section[];
  focus: string | null;
}

export type RowKind = "part" | "contacts" | "effect" | "sentence" | "goal" | "add" | "study" | "phenomenon" | "unsolved" | "question" | "solver" | "links" | "from_model";

/** a contact of the contacts row (system card) */
export interface Contact {
  id: string;
  between: [string, string];
  area_m2: number;
  distance_m: number;
  resistance: { value: number; unit: string } | null;
  line: Txt;
}

export interface Row {
  id: string;
  kind: RowKind;
  name: Txt;
  line: Txt | null;
  pills: Pill[];
  status: "ok" | "needs" | "refused" | "blocked";
  refusal: Txt | null;
  highlight: { parts: string[]; face: { part: string; face: string } | null };
  can_remove: boolean;
  form: Form | null;
  /** what the service says of the row beyond its line ("split into one goal per part": goal.split) */
  said?: Txt | Txt[] | null;
  /** a row's own note (the point kinetics row beside a stored OpenMC table) */
  note?: Txt | null;
  /** the parts a part row overlaps (System) */
  overlaps?: string[];
  /** false: the row is said, not changed here (an effect a solver gives, a held face a program solves) */
  editable?: boolean;
  /** where it is changed instead ("model") */
  edit_at?: string | null;
  /** a row kind's own data */
  contacts?: Contact[];
  effect?: Effect;
  /** the assistant's marks: one action mark for the closed row (PROTOCOL.md "Assistant") */
  marks?: RowMarks;
  [extra: string]: Json | Form | Pill[] | Contact[] | Effect | Txt | Txt[] | RowMarks | undefined | null;
}

/** what a part receives from several sources of one kind: their sum, one table */
export interface Combined {
  part: string;
  kind: string;
  effects: string[];
  total: { value: number; unit: string } | null;
  peak: { value: number; unit: string } | null;
  line: Txt | null;
  /** in the open row's time section only: the summed curve */
  curve?: Curve | null;
}

export interface Assumption {
  id: string;
  text: Txt;
  about?: { kind?: string; parts?: string[] };
  core_note?: Txt;
}

export interface AddEntry {
  id: string;
  kind?: string;
  label: Txt;
  group?: string;
  applies_to?: string[];
  available?: boolean;
  why_not?: Txt | null;
}

export interface Solver {
  id: string;
  engine: string;
  usage: "precompute" | "per_step" | "on_trigger" | "post";
  name: Txt;
  line?: Txt;
  parts?: string[];
  produces?: string[];
  adapter?: "native" | "table" | "analytic" | "command";
  stand_in?: Txt | null;
  runs_here: boolean;
  blocked_here?: Txt[];
  program_writable?: boolean;
  connection_file?: string | null;
}

export interface Link {
  id: string;
  quantity: string;
  where: string;
  from: string;
  to: string;
  cadence: "substep" | "macro" | "constant" | "material";
  line: Txt;
  core?: string;
}

/** solvers that feed each other within a step, with the schedule's coupling settings */
export interface Loop {
  id: string;
  solvers?: string[];
  line?: Txt;
  fields?: Field[];
  [extra: string]: Json | Field[] | Txt | undefined;
}

export interface Effect {
  id: string;
  kind: "heating" | "heat_loss" | "fluid_cooling" | "held" | "mechanical" | "pressure" | "dose" | "neutron_flux" | "lattice_damage" | "current";
  sub?: "stress" | "force" | "strain_rate";
  amounts: Record<string, { value: number; unit: string } | null>;
  where: { parts: string[] } | { part: string; face: string };
  time: { shape: "constant" | "pulse" | "ramp" | "step" | "repeat" | "decay" | "table"; [k: string]: Json };
}

export interface ThoughtCard {
  id: ThoughtCardId;
  title: Txt;
  note: Txt;
  assumptions: Assumption[];
  rows: Row[];
  add: AddEntry[];
  complete: boolean;
  needs: Txt | null;
  open: { row: string; section: string | null } | null;
  version?: number;
  /* model card only */
  rigor?: Json;
  pending?: Row[];
  solvers?: Solver[];
  links?: Link[];
  loops?: Loop[];
  contract?: Json;
  run?: Json;
  /** model card (checkpoint 2): the strip's row and link ids, null with one solver; the verdict */
  chain?: { nodes: string[]; edges: string[] } | null;
  one_solver?: boolean;
  verdict?: Json;
  /**
   * effects card: what a part receives when several effects of one kind act on it (one
   * combined table per part), as the service sends it; drawn under the rows
   */
  combined?: Combined[];
  /** system card: what the service found in the geometry (overlapping parts), each naming its row */
  findings?: { id: string; severity: string; row: string | null; text: Txt }[];
}

export interface ThoughtReply {
  card: ThoughtCard;
  flow: ThoughtFlow;
  refused?: { row: string; code: string; text: Txt };
  notes?: Txt[];
}
