/**
 * The typed service client. One class over any Transport; method names are the
 * protocol's (protocol/PROTOCOL.md). Screens use `api` from ./index.ts.
 *
 * Every method the protocol lists has a wrapper here, typed as far as the app
 * reads it; results the app only passes through are `R` (a loose record) and can
 * be narrowed with the generic parameter: `api.result.open<MyShape>(folder)`.
 */
import type {
  AnswerResult,
  BodySize,
  Example,
  FileInfo,
  Flow,
  GeometryReply,
  Hello,
  InterviewState,
  Json,
  LengthUnit,
  RunStatus,
  Scene,
  StudyOpened,
  Txt,
} from "./types";
import type { Transport } from "./transport";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type R = Record<string, any>;
type P = Record<string, unknown>;

export interface AddBody {
  shape: "box" | "tube" | "sphere";
  name?: string;
  size: BodySize;
  unit: LengthUnit;
  position?: { x: number; y: number; z: number };
  pos_unit?: LengthUnit;
  mother?: string;
}

export interface BodyChanges {
  name?: string;
  shape?: string;
  size?: Partial<BodySize>;
  unit?: LengthUnit;
  position?: { x: number; y: number; z: number };
  pos_unit?: LengthUnit;
  mother?: string;
}

export interface AddLayered {
  name: string;
  shape: "sphere" | "tube";
  thicknesses: number[];
  length?: number;
  unit: LengthUnit;
  centre?: { x: number; y: number; z: number };
  pos_unit?: LengthUnit;
  mother?: string;
}

export type RepeatRule =
  | { kind: "grid"; counts: number[]; pitch: number[] }
  | { kind: "ring"; count: number; radius: number; axis: string | number[]; start_angle?: number; face_outward?: boolean }
  | { kind: "list"; places: number[][] };

const clean = (p: P) => Object.fromEntries(Object.entries(p).filter(([, v]) => v !== undefined));

export class Service {
  constructor(readonly transport: Transport) {}

  /** any method, for one not wrapped here */
  call<T = unknown>(method: string, params?: P): Promise<T> {
    return this.transport.call(method, params ? clean(params) : params) as Promise<T>;
  }

  /* service */
  hello = () => this.call<Hello>("service.hello");
  textTable = () => this.call<{ texts: Record<string, string> }>("text.table");
  settings = () => this.call<R>("service.settings");
  setSettings = (p: { runs_root?: string; fence?: boolean | "all" | "native" | "off"; probes?: "python" | "none"; trial_workers?: number }) =>
    this.call<{ settings: R }>("service.set_settings", p);

  /* study */
  studyNew = () => this.call<{ flow: Flow }>("study.new");
  /** copy: the file opens as a new study with no path; nothing is ever written back to it */
  studyOpen = (path: string, opts: { copy?: boolean } = {}) => this.call<StudyOpened>("study.open", { path, copy: opts.copy || undefined });
  studyOpenCopy = (path: string) => this.call<StudyOpened>("study.open_copy", { path });
  /** a missing folder is made */
  studySave = (path: string) => this.call<{ path: string; folder_made: boolean; file: FileInfo }>("study.save", { path });
  studyGet = () => this.call<{ study: Json; path: string | null; resolved: boolean; file: FileInfo; interview_state: InterviewState | null }>("study.get");
  setTitle = (title: string) => this.call<{ flow: Flow }>("study.set_title", { title });
  sentence = () => this.call<{ sentence: { card: string; label: Txt }[]; title: string }>("study.sentence");
  goalRemove = (goal: string) => this.call<{ removed: string; flow: Flow }>("goal.remove", { goal });

  /* flow */
  flowGet = () => this.call<Flow>("flow.get");
  answer = (card: string, value: Json) => this.call<AnswerResult>("flow.answer", { card, value });
  accept = (card: string) => this.call<AnswerResult>("flow.answer", { card, accept: true });

  /* system: geometry */
  scene = () => this.call<Scene>("geometry.scene");
  contacts = () => this.call<R>("geometry.contacts");
  addBody = (p: AddBody) => this.call<GeometryReply & { name: string }>("geometry.add_body", p as unknown as P);
  editBody = (name: string, changes: BodyChanges) => this.call<GeometryReply & { name: string }>("geometry.edit_body", { name, changes });
  removeBody = (name: string, allInstances = false) => this.call<{ removed: string[]; flow: Flow }>("geometry.remove_body", { name, all_instances: allInstances || undefined });
  addLayered = (p: AddLayered) => this.call<GeometryReply & { names: string[] }>("geometry.add_layered", p as unknown as P);
  /** axis and angle (degrees); both omitted clears the turn */
  setRotation = (name: string, axis?: [number, number, number], angle?: number) => this.call<{ name: string; flow: Flow }>("geometry.set_rotation", { name, axis, angle });
  /** rule omitted takes the repeat off */
  setRepeat = (name: string, rule?: RepeatRule) => this.call<{ name: string; flow: Flow }>("geometry.set_repeat", { name, rule });

  /* system: matter and the start state */
  matterSet = (body: string, choice: Json, opts: { dryRun?: boolean } = {}) => this.call<{ note: Txt | null; flow: Flow }>("matter.set", { body, choice, dry_run: opts.dryRun || undefined });
  matterPreview = (body: string, choice: Json) => this.call<R>("matter.preview", { body, choice });
  newSubstance = (p: { name: string; formula: string; density: number; phase: string; enrichment?: string; note?: string }) =>
    this.call<{ substance: R; flow: Flow }>("matter.new_substance", p);
  stateProperty = (body: string, name: string, value: number | null) => this.call<{ properties: R[]; flow: Flow }>("matter.state_property", { body, name, value });
  properties = (body: string, names?: string[]) => this.call<{ body: string; properties: R[] }>("matter.properties", { body, names });
  setTemperature = (value: number, unit: "C" | "K", bodies?: string[]) => this.call<{ kelvin: number; flow: Flow }>("region.set_temperature", { value, unit, bodies });
  setFixed = (bodies: string[]) => this.call<{ flow: Flow }>("region.set_fixed", { bodies });

  /* the question: the clock */
  scheduleSet = (p: { dt?: number | { value: number; unit: string }; output_every?: number; integrator?: "ros2" | "rk45" | "rk4"; rtol?: number; atol?: number; clear?: string[] }) =>
    this.call<{ detail: R; flow: Flow }>("schedule.set", p);

  /* catalog */
  catalog = {
    studyTypes: () => this.call<R>("catalog.study_types"),
    goalQuantities: () => this.call<R>("catalog.goal_quantities"),
    reductions: (quantity: string, body?: string) => this.call<R>("catalog.reductions", { quantity, body }),
    loads: () => this.call<R>("catalog.loads"),
    criteria: (quantity: string) => this.call<R>("catalog.criteria", { quantity }),
    rigor: () => this.call<R>("catalog.rigor"),
    materials: (query?: string) => this.call<R>("catalog.materials", { query }),
    examples: () => this.call<{ examples: Example[]; open_with: Txt | null }>("catalog.examples"),
    haveKinds: () => this.call<R>("catalog.have_kinds"),
    varyKinds: () => this.call<R>("catalog.vary_kinds"),
    varyTargets: () => this.call<R>("catalog.vary_targets"),
    phenomena: () => this.call<R>("catalog.phenomena"),
  };

  /** read a measurement or baseline file the person points to */
  havePreview = (path: string, kind?: string, maxPoints?: number) => this.call<R>("have.preview", { path, kind, max_points: maxPoints });

  /* the model */
  model = {
    resolve: () => this.call<R & { flow: Flow }>("model.resolve"),
    compile: () => this.call<R>("model.compile"),
    contract: () => this.call<R>("model.contract"),
    summary: () => this.call<R>("model.summary"),
    methods: (domain: number | string) => this.call<R>("model.methods", { domain }),
    setMethod: (domain: number | string, method: string, params?: Record<string, Json>) => this.call<{ domain: Json; flow: Flow }>("model.set_method", { domain, method, params }),
    setParams: (domain: number | string, params: Record<string, Json>) => this.call<{ flow: Flow }>("model.set_params", { domain, params }),
    addPhenomenon: (capability: string) => this.call<{ flow: Flow }>("model.add_phenomenon", { capability }),
    constants: () => this.call<R>("model.constants"),
    executorRuns: () => this.call<R>("model.executor_runs"),
  };

  /* runs */
  run = {
    start: (p: { folder?: string; root?: string } = {}) => this.call<R & { folder: string; status: RunStatus }>("run.start", p),
    status: (folder: string) => this.call<RunStatus>("run.status", { folder }),
    log: (folder: string, after?: number, limit?: number) => this.call<{ lines: { line: number; time: string; text: Txt | string; source: string }[]; next: number; total: number }>("run.log", { folder, after, limit }),
    cancel: (folder: string) => this.call<RunStatus>("run.cancel", { folder }),
    list: (root?: string) => this.call<{ root: string; runs: RunStatus[]; disk: Json }>("run.list", { root }),
  };
  /** kept for older callers */
  runList = () => this.run.list();

  /* results */
  result = {
    open: <T = R>(folder: string) => this.call<T>("result.open", { folder }),
    trust: <T = R>(folder: string) => this.call<T>("result.trust", { folder }),
    signals: <T = R>(folder: string) => this.call<T>("result.signals", { folder }),
    series: <T = R>(folder: string, signals: string[], maxPoints?: number) => this.call<T>("result.series", { folder, signals, max_points: maxPoints }),
    profile: <T = R>(folder: string, signal: string, maxSteps?: number) => this.call<T>("result.profile", { folder, signal, max_steps: maxSteps }),
    fields: <T = R>(folder: string) => this.call<T>("result.fields", { folder }),
    provenance: <T = R>(folder: string) => this.call<T>("result.provenance", { folder }),
    engineCalls: <T = R>(folder: string) => this.call<T>("result.engine_calls", { folder }),
    integrity: <T = R>(folder: string, againstOpen?: boolean) => this.call<T>("result.integrity", { folder, against_open: againstOpen }),
    export: (folder: string, out: string, what: "report" | "csv" | "paraview" | "all") => this.call<{ written: string[] }>("result.export", { folder, out, what }),
    scene: <T = R>(folder: string, quantity: string, time?: number) => this.call<T>("result.scene", { folder, quantity, time }),
  };

  /* this machine */
  machineEngines = () => this.call<R>("machine.engines");
}
