/**
 * The service's protocol (mpservice/1) as the app sees it.
 *
 * Source of truth: protocol/PROTOCOL.md and protocol/cards.schema.json (owned
 * by the service package). This file follows them; when they change, this file
 * changes, not the service. Kind-specific card shapes are typed loosely
 * (`options: any`, `value: Json`) and narrowed where a screen reads them, with
 * the helper types below.
 */

export type Json = null | boolean | number | string | Json[] | { [key: string]: Json };
export type Locale = "en" | "tr";

/* ------------------------------------------------------------ text */

/** Every sentence the service sends. "app": translate by key; "core": verbatim; "study": the person's own. */
export interface Txt {
  key: string | null;
  text: string;
  source: "app" | "core" | "study";
  from?: string;
  /** an app Text said with values: the values, so a translation fills its own template */
  args?: Record<string, Json>;
  /** a counted sentence: `key` is `<of>.one` or `<of>.other`, chosen by the English rule */
  plural?: TxtPlural;
}

export interface TxtPlural {
  of: string;
  count: number;
}

/* ------------------------------------------------------------ cards */

/** Service stations. The rail adds two app-side ones: run and answer. */
export type ServiceStation = "system" | "question" | "model";
export type Station = ServiceStation | "run" | "answer";
export const STATIONS: readonly Station[] = ["system", "question", "model", "run", "answer"] as const;

export type CardKind =
  | "text"
  | "bodies"
  | "material"
  | "list"
  | "number_unit"
  | "duration"
  | "checklist"
  | "choice"
  | "quantity"
  | "reduce"
  | "limit"
  | "loads"
  | "action"
  | "number"
  | "info";

export interface Card {
  id: string;
  station: ServiceStation;
  kind: CardKind;
  prompt: Txt;
  why: Txt | null;
  /** shape depends on kind (cards.schema.json) */
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  options: any;
  default: Json;
  writes: string;
  required: boolean;
  refusal: Txt | null;
  answered: boolean;
  value: Json;
  read_only?: boolean;
  /* kind-specific extras the schema names */
  title?: string;
  examples?: Txt[];
  scene?: Scene;
  body?: string;
  goal?: string;
  unit?: string;
  provisional?: string | null;
  account?: Json;
  /** C1.open:*: the reason as separate short Texts (the joined one is `why`); a goal it names carries `goal` */
  why_items?: (Txt & { goal?: string })[];
}

export interface StationInfo {
  id: ServiceStation;
  letter: string;
  label: Txt;
  cards: string[];
}

export interface SentenceChip {
  card: string;
  label: Txt;
  /** a goal's chip (B2.quantity:<g>): what it is made of, for a translation that names the quantity itself */
  parts?: GoalChipParts;
}

/** flow.sentence: a goal chip's parts */
export interface GoalChipParts {
  quantity: QuantityName;
  where: string[];
  /** B2.form's choice */
  forms: AnswerForm[];
  /** each form's short words (B2.form.<form>.short) */
  form_labels: Txt[];
}

/* ------------------------------------------------------------ the goal's answer forms (B2.form) */

/** what the answer shows first about a goal; several may be chosen (default ["number"]) */
export type AnswerForm = "number" | "over_time" | "through_part" | "everything";

/** B2.form:<g> options (kind checklist) */
export interface AnswerFormOption {
  id: AnswerForm;
  label: Txt;
  help: Txt;
  /** absent means available */
  available?: boolean;
  why_not?: Txt;
}

/** catalog.quantity_names: a quantity's id, a short name from the catalogue's own words, its help sentence */
export interface QuantityName {
  id: string;
  name: string;
  /** where the name came from: g4catalog.Capability.label, g4catalog.Quantity.help, g4catalog.Load.label, or "id" */
  name_source: string;
  name_text: Txt;
  help: Txt | null;
  unit: string | null;
}

export interface QuantityNames {
  quantities: QuantityName[];
  rule: Txt;
}

/** study.peek {paths}: each study file read for its look in a session of its own; nothing is opened or written */
export interface StudyPeek {
  path: string;
  /** false: no such file (every other field empty) */
  exists: boolean;
  title: string | null;
  ask: string | null;
  /** the kind of question (B1's type), in the catalogue's words */
  kind: (Txt & { id: string }) | null;
  /** where flow.current would land among the A and B cards, else "model" (card null) */
  station: ServiceStation | null;
  card: string | null;
  /** ISO time of the file */
  modified: string | null;
  draft: boolean;
  bodies: number;
  /** run.scene's untinted shape: {study_file, tinted, quantity, scene} */
  scene: { study_file: string; tinted: boolean; quantity: string | null; scene: Scene } | null;
  /** an unreadable file: the core's words */
  error?: Txt | null;
}

export interface StudyPeekResult {
  studies: StudyPeek[];
}

export interface Flow {
  stations: StationInfo[];
  cards: Card[];
  /** first required unanswered card, else the first unanswered one; null when all are answered */
  current: string | null;
  sentence: SentenceChip[];
  resolved: boolean;
  title: string;
  study_type: string | null;
  said_on_load: Txt[];
}

export interface AnswerResult {
  flow: Flow;
  refused?: { card: string; code: string; text: Txt };
  notes?: Txt[];
}

/* ------------------------------------------------------------ the system (geometry.scene) */

export type ShapeKind = "box" | "tube" | "sphere" | "cad" | "mesh" | string;
export type LengthUnit = "mm" | "cm" | "m";

export interface BoxSize {
  x: number;
  y: number;
  z: number;
}
export interface TubeSize {
  outer_diameter: number;
  inner_diameter: number;
  length: number;
}
export interface SphereSize {
  outer_diameter: number;
  inner_diameter: number;
}
export type BodySize = BoxSize | TubeSize | SphereSize;

export interface SceneBody {
  name: string;
  described_as: string | null;
  shape: ShapeKind;
  unit: LengthUnit;
  params?: Record<string, number>;
  size: Record<string, number> | null;
  size_m: Record<string, number> | null;
  extent_m: [number, number, number] | null;
  position: { x: number; y: number; z: number; unit: LengthUnit };
  centre_m: [number, number, number];
  mother: string;
  rotation: { axis: [number, number, number]; angle: number } | null;
  repeat: Json;
  filled: boolean;
  emptied?: boolean;
  matter: Json;
  colour: string | null;
  temperature_K?: number;
  fixed_temperature?: boolean;
  editable: boolean;
  volume_m3?: number;
  /** a copy a repeat rule places: the part it belongs to */
  repeat_of?: string | null;
  repeat_index?: number | null;
  /** the name geometry.edit_body takes for this body (the part's own for a copy) */
  edit_name?: string;
  own_rotation?: { axis: [number, number, number]; angle: number } | null;
  instance_turn?: { axis: [number, number, number]; angle: number } | null;
  /** indexes into Scene.said that name this body */
  said?: number[];
  /** the part waits for the person's answer (its size and/or material, PROTOCOL.md "Assistant"): its size is a placeholder */
  waiting?: boolean;
  waiting_fields?: string[];
  waiting_dims?: string[];
  /** a part from a STEP / BREP file or made of others (shape "cad"): its record, as OpenCASCADE measured it */
  part?: ScenePart | null;
}

/** geometry.scene's `part` of a CAD body */
export interface ScenePart {
  file: string | null;
  made: boolean;
  size_m: [number, number, number] | null;
  box_m: number[] | null;
  volume_m3: number | null;
  declared_unit: string | null;
  stated_unit: string | null;
  digest: string | null;
  /** which triangles draw it: the file's digest, the unit it was read in and which of its solids */
  surface_key: string | null;
}

/** geometry.part_surface: the part's outside as triangles, metres, in its own frame (for drawing only) */
export interface PartSurface {
  name: string;
  points: [number, number, number][];
  triangles: [number, number, number][];
  face: number[];
  outward: boolean;
  /** every edge of the solid (door E): its signature as the core gave it, its points in metres; a seam or
   * a pole is not rounded */
  edges?: { signature: { type: string; length: number; centre: [number, number, number]; box: [number, number, number, number, number, number] }; points: [number, number, number][]; seam: boolean }[] | null;
}

/** A sentence the core has of the geometry (said at the edit; refused_at_compile is a warning here). */
export interface GeometrySaid {
  kind: "refused_at_compile" | "note";
  text: Txt;
  bodies: string[];
  sticks_out?: boolean;
  means?: Json;
  in_this_compile?: boolean;
}

export interface RepeatedPart {
  name: string;
  shape: ShapeKind;
  position: Json;
  rotation: Json;
  repeat: Json;
  instances: number;
  editable: boolean;
}

export interface Scene {
  bodies: SceneBody[];
  contacts: Json[];
  world: Json;
  stated_interfaces?: Json[];
  repeated_parts?: RepeatedPart[];
  said?: GeometrySaid[];
}

/** What a geometry edit returns besides the flow: every sentence of the geometry, and those naming this part. */
export interface GeometryReply {
  flow: Flow;
  said?: GeometrySaid[];
  said_here?: GeometrySaid[];
}

/** A2.parts options */
export interface ShapeOption {
  id: "box" | "tube" | "sphere" | "layered" | "file";
  label: Txt;
  available: boolean;
  note: Txt | null;
}

/* ------------------------------------------------------------ study, runs */

/** Where the open study lives (study.open / study.save / study.get ile). */
export interface FileInfo {
  path: string | null;
  has_path: boolean;
  writable: boolean;
  not_writable_because: Txt | null;
  copy_of: string | null;
  opened_as_copy: boolean;
  copy_words: Txt | null;
}

/** The interview's own state the service keeps in the file (multiphysics_desktop). */
export interface InterviewState {
  draft?: boolean;
  confirmed?: string[];
  emptied?: string[];
  pending_ask?: string;
  [k: string]: Json | undefined;
}

export interface StudyOpened {
  path: string | null;
  file: FileInfo;
  flow: Flow;
}

/** catalog.examples: a shipped study */
export interface Example {
  path: string;
  file: string;
  group: string;
  title: string;
  study_type: string | null;
  bodies: number;
  goals: number;
  engines: string[];
  description: Txt | null;
  first_ask: string | null;
  /** whether it runs on this machine (catalog.examples' cached answer, catalog.example_check's): null until checked */
  runs_here?: boolean | null;
  /** ready / switch_on (an engine here, not switched on) / missing / not_wired; null until checked */
  kind?: string | null;
  kind_words?: Txt | null;
  switch?: { method: string; params: Record<string, unknown> } | null;
}

/** A study the app has seen, kept app-side for Home (src/app/recent.ts). */
export interface StudyRef {
  path: string;
  title: string;
  ask: string | null;
  /** ISO time the app last saw it saved or opened */
  modified: string;
  /** the kind of question (B1's type label), when chosen */
  kind?: Txt | null;
  /** how far it got: the station of the card last on screen */
  station?: ServiceStation | null;
  /** cards answered / all cards, at the last save */
  answered?: number;
  cards?: number;
  /** a draft of the app's own (edited in place) */
  draft?: boolean;
}

export interface RunStatus {
  state: "starting" | "compiling" | "running" | "saving" | "done" | "failed" | "cancelled" | "interrupted" | string;
  folder?: string;
  title?: string;
  study_type?: string;
  started?: string;
  finished?: string;
  runs_done?: number;
  runs_total?: number;
  heartbeat?: string;
  last_run?: string;
  error?: Json;
  [k: string]: Json | undefined;
}

export interface Hello {
  service: string;
  version: string;
  protocol: string;
  core: string;
  python: string;
  bytecode: boolean;
  probes: string;
}

/* ------------------------------------------------------------ errors */

/** -32000: the service refused (data.code, data.text). Shown at the question that caused it. */
export class Refused extends Error {
  constructor(
    public readonly code: string,
    public readonly text: Txt,
    public readonly method: string,
    public readonly data: Json = null,
  ) {
    super(text.text);
    this.name = "Refused";
  }
}

/** The service could not be reached, or failed (any other JSON-RPC error). */
export class ServiceError extends Error {
  constructor(
    message: string,
    public readonly method: string,
    public readonly code: number | null = null,
    public readonly data: Json = null,
  ) {
    super(message);
    this.name = "ServiceError";
  }
}
