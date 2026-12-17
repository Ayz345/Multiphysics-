/**
 * The saved run as the explore screens read it: result.* through the service
 * (protocol/PROTOCOL.md, "Result"), never a file read of our own. A folder
 * named "simulated:<name>" is served from simulated.ts instead and every screen
 * says so on its face.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { api, Refused, type Json, type RunStatus, type Scene, type SceneBody, type Txt } from "../../api";
import { simulatedCall } from "./simulated";

/* ------------------------------------------------------------ shapes (results.schema.json) */

export interface SignalInfo {
  name: string;
  label?: Txt;
  quantity?: string | null;
  body?: string | null;
  kind: string;
  unit?: string | null;
  waiting?: number;
  held_from_s?: number | null;
  invalid?: boolean;
  withheld?: Txt | null;
  field?: boolean;
  internal?: boolean;
  /** false: withheld and never recorded */
  recorded?: boolean;
  /** g4viz's own label (the plain one is `label`) */
  label_signal?: Txt;
  /** a stated load's signal carries its load id */
  load?: string;
  unit_from?: string;
  /** ±1σ where the run holds one for this quantity and body */
  noise?: { sd: number; from?: string } | null;
}

export interface SeriesData {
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
  min_at_s?: number | null;
  max_at_s?: number | null;
  noise?: { sd: number; from?: string } | null;
  refused?: Txt;
}

export interface ProfileStep {
  t: number;
  edges: number[];
  widths: number[];
  values: number[];
  kind: string;
  axis: string;
  body: string;
}

export interface ProfileData {
  name: string;
  quantity?: string;
  unit?: string | null;
  steps: ProfileStep[];
  carpet: { times: number[]; edges: number[] | null; values: number[][]; edges_vary: boolean };
  of: number;
}

export interface FieldInfo {
  name: string;
  quantity: string;
  body: string | null;
  rank: string;
  samples: number;
  times: number[];
  on: "mesh" | "profile";
  components?: string[] | number;
  kind?: string;
  location?: string;
  cells?: number;
  points?: number;
  cell_type?: string;
  faces?: string[];
  read_as?: string[];
}

export interface Verdict {
  passed: boolean;
  worst: number;
  limit: number;
  margin: number;
  words: Txt;
}

export interface GoalBody {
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
  missing?: Txt;
}

export interface GoalAnswer {
  goal: string;
  ask: string;
  quantity: string;
  where: string[];
  reduce?: string;
  unit: string;
  describe?: Txt;
  limit: {
    source: string | null;
    source_words: Txt | null;
    judged: { id: string; label: Txt; compare: string; value: number; unit: string; describe: Txt; source: Txt | null } | null;
    shown: { source: string; describe: Txt }[];
    said: Txt | null;
  };
  bodies: GoalBody[];
  value: number | null;
  value_body: string | null;
  value_max: number | null;
  crossing?: { never: false; at_s: number; body: string } | { never: true; through_s: number | null; words?: Txt } | { refused: Txt };
  passed?: boolean | null;
}

export interface TrustItem {
  id: string;
  label: Txt;
  value: Json;
  state: "fine" | "look" | "bad" | null;
  words: Txt | null;
  flagged_by: string | null;
}

export interface OpenResult {
  /** what the run kept, counted (when the service gives it) */
  all_data?: { signals?: number; profiles?: number; fields?: number; engine_calls?: number; engine_calls_words?: Txt | null; exports?: number | string[] } | null;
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
  study_result: {
    study_type: string;
    summary: Txt[];
    runs: { index: number; label: string; assignments: Record<string, Json>; ok: boolean; goals: Json[] }[];
    vary: Json[];
  } | null;
  trust: { state: string; items: TrustItem[]; note: Txt };
  account: Record<string, Txt[]>;
}

export interface PropertyRow {
  at: number;
  value: number | null;
  unit: string;
  tier: string;
  word: string;
  source: string;
  note: string;
  curve: boolean;
  said: string;
  property: string;
  how: string;
}

export interface BodyMaterial {
  mixture: { components: [string, number][]; density: number; label: string };
  density: number;
  temperature: number;
  phase: string;
  phase_by: string;
  rows: PropertyRow[];
  read_by: string[];
}

export interface Provenance {
  provenance: Record<string, Json>;
  solver_settings: Record<string, Json>;
  materials: { bodies: Record<string, BodyMaterial> };
  app: { commit: string | null; changed: boolean | null; said: string } | null;
}

export interface Integrity {
  readable: boolean;
  refused?: Txt;
  app?: { commit: string | null; changed: boolean | null; said: string } | null;
  study_digest?: string;
  saved_at?: string;
  version?: number;
  fields_file?: Json;
  said?: Txt[];
  mismatches?: Txt[];
  today_differs?: Txt[];
  /** g4runfile._today's comparisons as data */
  today_pairs?: TodayPair[];
  sha256?: Record<string, { path: string; sha256: string; bytes: number } | null>;
}

export interface TodaySide {
  value: number | null;
  unit: string;
  tier?: string;
  word?: string;
  source?: string;
}

export interface TodayPair {
  body: string;
  property: string;
  at_K: number | null;
  saved: TodaySide;
  today: TodaySide;
  from?: string;
}

export type TintBody = SceneBody & {
  tint: { signal: string; value: number | null; t?: number; why?: Txt; extreme?: { at_m?: [number, number, number]; ties?: number; t?: number } | null } | null;
};

export interface SceneResult {
  quantity: string;
  t: number | null;
  range: { min: number | null; max: number | null };
  scene: Omit<Scene, "bodies"> & { bodies: TintBody[] };
}

export interface EngineCall {
  folder: string;
  name: string;
  files: string[];
  time?: string | null;
  engine?: string | null;
  usage?: string | null;
  text_files?: { file: string; bytes: number }[];
}

export interface EngineCalls {
  calls: EngineCall[];
  note: Txt;
}

export interface CallFile {
  file: string;
  bytes: number;
  returned: number;
  truncated: boolean;
  text: string;
}

/** run.study: the run's own study.json, read apart from the open study */
export interface RunStudy {
  title: string;
  sentence: { card: string; label: Txt }[];
  study_type: string;
  rigor?: string;
  loads?: { load: string; where: string[]; value: number; unit: string; describe: Txt }[];
}

/** result.compare: where the two study.json snapshots differ */
export interface CompareRow {
  section: string;
  path: string;
  where: string;
  a: Json;
  b: Json;
  a_absent: boolean;
  b_absent: boolean;
}

export interface CompareResult {
  rows: CompareRow[];
  sections: { id: string; label: Txt; rows: number }[];
  assignments?: { a: Json; b: Json };
}

/* ------------------------------------------------------------ calls */

export const isSimulated = (folder: string) => folder.startsWith("simulated:");

export function call<T>(folder: string, method: string, params: Record<string, unknown> = {}): Promise<T> {
  if (isSimulated(folder)) return simulatedCall(folder.slice("simulated:".length), method, params) as Promise<T>;
  return api.call<T>(method, { folder, ...params });
}

/* ------------------------------------------------------------ a whole run */

export type RunLoad =
  | { state: "loading" }
  | { state: "gone"; folder: string; why: Txt }
  | { state: "nothing"; folder: string; status: RunStatus }
  | { state: "error"; message: string; retry: () => void }
  | { state: "ready"; run: RunData };

export interface RunData {
  folder: string;
  simulated: boolean;
  open: OpenResult;
  signals: SignalInfo[];
  fields: FieldInfo[];
  provenance: Provenance;
  /** run.study (null where the folder holds no study.json snapshot) */
  study: RunStudy | null;
  /** the sentence the run answered: its A1 sentence, else its first goal's ask, else its title */
  sentence: string;
  t0: number;
  t1: number;
}

export function txtOf(e: unknown): Txt | null {
  return e instanceof Refused ? e.text : null;
}

/** result.open + signals + fields + provenance; tells a gone folder and a run that saved nothing apart */
export async function loadRun(folder: string): Promise<RunLoad> {
  try {
    const [open, sig, fields, provenance] = await Promise.all([
      call<OpenResult>(folder, "result.open"),
      call<{ signals: SignalInfo[] }>(folder, "result.signals"),
      call<{ fields: FieldInfo[] }>(folder, "result.fields"),
      call<Provenance>(folder, "result.provenance"),
    ]);
    // the run's own sentence and summary; a saved-run folder alone may hold no snapshot
    const runFolder = open.run_folder ?? folder;
    const study = isSimulated(folder) ? null : await api.call<RunStudy>("run.study", { folder: runFolder }).catch(() => null);
    const a1 = study?.sentence?.find((c) => c.card === "A1.sentence")?.label.text;
    const ss = provenance.solver_settings ?? {};
    const t0 = typeof ss.t_start === "number" ? ss.t_start : 0;
    const t1 = open.t_end_s ?? (typeof ss.t_end === "number" ? ss.t_end : t0 + 1);
    return {
      state: "ready",
      run: {
        folder,
        simulated: isSimulated(folder),
        open,
        signals: sig.signals,
        fields: fields.fields,
        provenance,
        study,
        sentence: a1 || open.goals[0]?.ask || open.title,
        t0,
        t1: t1 > t0 ? t1 : t0 + 1,
      },
    };
  } catch (e) {
    if (e instanceof Refused && (e.code === "no_saved_run" || e.code === "saved_run_refused")) {
      // the folder may still be a run that saved nothing (cancelled, failed), or gone altogether
      try {
        const status = await api.call<RunStatus>("run.status", { folder });
        return { state: "nothing", folder, status };
      } catch (e2) {
        return { state: "gone", folder, why: txtOf(e2) ?? e.text };
      }
    }
    throw e;
  }
}

export function useRun(folder: string | null): RunLoad {
  const [s, setS] = useState<RunLoad>({ state: "loading" });
  const [nonce, setNonce] = useState(0);
  useEffect(() => {
    if (!folder) {
      setS({ state: "gone", folder: "", why: { key: null, text: "—", source: "app" } });
      return;
    }
    let live = true;
    setS({ state: "loading" });
    loadRun(folder).then(
      (r) => live && setS(r),
      (e) => live && setS({ state: "error", message: e instanceof Error ? e.message : String(e), retry: () => setNonce((n) => n + 1) }),
    );
    return () => {
      live = false;
    };
  }, [folder, nonce]);
  return s;
}

/** A call whose answer changes with its params; the last one asked wins. */
export function useAsk<T>(fn: (() => Promise<T>) | null, deps: unknown[]): { data: T | null; error: string | null; busy: boolean } {
  const [s, setS] = useState<{ data: T | null; error: string | null; busy: boolean }>({ data: null, error: null, busy: !!fn });
  const seq = useRef(0);
  useEffect(() => {
    if (!fn) {
      setS({ data: null, error: null, busy: false });
      return;
    }
    const my = ++seq.current;
    setS((p) => ({ ...p, busy: true }));
    fn().then(
      (data) => my === seq.current && setS({ data, error: null, busy: false }),
      (e) => my === seq.current && setS({ data: null, error: e instanceof Refused ? e.text.text : e instanceof Error ? e.message : String(e), busy: false }),
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return s;
}

/* ------------------------------------------------------------ series cache */

const seriesCache = new Map<string, Promise<SeriesData>>();

/** result.series of one signal at a pixel width (decimated by the service, extremes kept) */
export function seriesOf(folder: string, name: string, maxPoints: number): Promise<SeriesData> {
  const key = `${folder}\u0000${name}\u0000${maxPoints}`;
  let p = seriesCache.get(key);
  if (!p) {
    p = call<{ series: SeriesData[]; rule: Txt }>(folder, "result.series", { signals: [name], max_points: maxPoints }).then((r) => {
      lastRule = r.rule ?? lastRule;
      return r.series[0];
    });
    p.catch(() => seriesCache.delete(key));
    seriesCache.set(key, p);
  }
  return p;
}
export let lastRule: Txt | null = null;

export function useSeries(folder: string, names: string[], maxPoints: number): Record<string, SeriesData | { error: string }> {
  const [got, setGot] = useState<Record<string, SeriesData | { error: string }>>({});
  const key = names.join("\u0001");
  const load = useCallback(() => {
    let live = true;
    for (const n of names)
      seriesOf(folder, n, maxPoints).then(
        (s) => live && setGot((p) => ({ ...p, [n]: s })),
        (e) => live && setGot((p) => ({ ...p, [n]: { error: e instanceof Refused ? e.text.text : String(e) } })),
      );
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [folder, key, maxPoints]);
  useEffect(() => (maxPoints > 0 ? load() : undefined), [load, maxPoints]);
  return got;
}

/* ------------------------------------------------------------ helpers */

/** the index of the sample nearest t (t sorted) */
export function nearestIndex(t: number[], x: number): number {
  if (!t.length) return -1;
  let lo = 0;
  let hi = t.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (t[mid] <= x) lo = mid;
    else hi = mid;
  }
  return Math.abs(t[lo] - x) <= Math.abs(t[hi] - x) ? lo : hi;
}

/** the series' min and max over every sample, at the times the service gives (min_at_s, max_at_s) */
export function extremes(s: SeriesData): { min: { t: number; v: number } | null; max: { t: number; v: number } | null } {
  const at = (v: number | null, t: number | null | undefined) => (v === null || t === null || t === undefined ? null : { t, v });
  return { min: at(s.min, s.min_at_s), max: at(s.max, s.max_at_s) };
}

/** ±1σ of a signal, as the service gives it per signal */
export function sigmaOf(sig: SignalInfo | undefined, s?: SeriesData | null): number | null {
  return s?.noise?.sd ?? sig?.noise?.sd ?? null;
}

/** the block a signal name came from (`block.port`, `block:state`) */
export function blockOf(name: string): string {
  const dot = name.indexOf(".");
  const colon = name.indexOf(":");
  const cut = [dot, colon].filter((i) => i > 0);
  return cut.length ? name.slice(0, Math.min(...cut)) : name;
}

/* ------------------------------------------------------------ words for a signal */

/** the service's plain label: the catalogue's words for the quantity, then the body (or a stated load's) */
export const isPlain = (s: SignalInfo | undefined) => !!s && (!!s.load || !!s.label?.from?.includes("Quantity.help"));

const stripBody = (text: string, body: string | null | undefined) => (body && text.endsWith(`: ${body}`) ? text.slice(0, -(body.length + 2)) : text);

/** how a signal's words are said: the person's language, the quantity by the app's own name */
export interface SignalWordsCtx {
  highest: string;
  lowest: string;
  goal: string;
  /** a service Text in the person's language (settings tx) */
  tx(t: Txt | null | undefined): string;
  /** a quantity by the app's own name table (i18n/quantities quantityName) */
  name(id: string, at?: "start" | "inside"): string;
}

/** the quantity a signal's label names, by id (args.quantity_id), else the signal's own quantity on a plain label */
function quantityIdOf(sig: SignalInfo): string | null {
  const qid = sig.label?.args?.quantity_id;
  if (typeof qid === "string" && qid) return qid;
  return isPlain(sig) && !sig.load && sig.quantity ? sig.quantity : null;
}

/** the goal a signal is the reduction of, and how it reduces */
function goalOf(sig: SignalInfo, goals: GoalAnswer[], w: SignalWordsCtx): { how: string; q: string; body: string } | null {
  for (const g of goals)
    for (const b of g.bodies)
      if (b.signal === sig.name) {
        const how = g.reduce === "max" ? w.highest : g.reduce === "min" ? w.lowest : g.reduce || w.goal;
        return { how, q: w.name(g.quantity, "inside"), body: b.body };
      }
  return null;
}

/** what a person reads for a signal: its label in the person's language, the quantity by its own name; a goal's own reduction named by its goal */
export function signalWords(sig: SignalInfo, _signals: SignalInfo[], goals: GoalAnswer[], w: SignalWordsCtx): string {
  const g = goalOf(sig, goals, w);
  if (g) return `${g.how}: ${g.q}: ${g.body}`;
  if (sig.label && sig.label.source === "app") return w.tx(sig.label);
  const qid = quantityIdOf(sig);
  if (qid && sig.body) return `${w.name(qid)}: ${sig.body}`;
  return w.tx(sig.label ?? sig.label_signal) || sig.name;
}

/** the same words without the body (the list groups by body) */
export function signalWordsShort(sig: SignalInfo, signals: SignalInfo[], goals: GoalAnswer[], w: SignalWordsCtx): string {
  const g = goalOf(sig, goals, w);
  if (g) return `${g.how}: ${g.q}`;
  const qid = quantityIdOf(sig);
  if (qid) return w.name(qid);
  return stripBody(signalWords(sig, signals, goals, w), sig.body ?? (sig.name.includes("@") ? sig.name.slice(sig.name.lastIndexOf("@") + 1) : null));
}

/** the unit a goal's reduction signal reads in, where the signal itself carries none */
export function unitOf(sig: SignalInfo | undefined, goals: GoalAnswer[]): string | null {
  if (!sig) return null;
  if (sig.unit !== null && sig.unit !== undefined) return sig.unit;
  for (const g of goals) if (g.bodies.some((b) => b.signal === sig.name)) return g.unit;
  return null;
}

/* ------------------------------------------------------------ small series for the contents, batched */

const SPARK_POINTS = 48;
const sparkCache = new Map<string, Promise<SeriesData>>();
let sparkQueue: { folder: string; name: string; resolve(s: SeriesData): void; reject(e: unknown): void }[] = [];
let sparkTimer: number | null = null;

function flushSparks() {
  sparkTimer = null;
  const queue = sparkQueue;
  sparkQueue = [];
  const byFolder = new Map<string, typeof queue>();
  for (const q of queue) byFolder.set(q.folder, [...(byFolder.get(q.folder) ?? []), q]);
  for (const [folder, items] of byFolder)
    for (let i = 0; i < items.length; i += 24) {
      const chunk = items.slice(i, i + 24);
      call<{ series: SeriesData[] }>(folder, "result.series", { signals: chunk.map((c) => c.name), max_points: SPARK_POINTS }).then(
        (r) => chunk.forEach((c) => {
          const s = r.series.find((x) => x.name === c.name);
          if (s) c.resolve(s);
          else c.reject(new Error(c.name));
        }),
        (e) => chunk.forEach((c) => c.reject(e)),
      );
    }
}

/** a few dozen samples of one signal (first, last, every bucket's highest and lowest), asked with others in one call */
export function sparkOf(folder: string, name: string): Promise<SeriesData> {
  const key = `${folder}\u0000${name}`;
  let p = sparkCache.get(key);
  if (!p) {
    p = new Promise<SeriesData>((resolve, reject) => {
      sparkQueue.push({ folder, name, resolve, reject });
      if (sparkTimer === null) sparkTimer = window.setTimeout(flushSparks, 40);
    });
    p.catch(() => sparkCache.delete(key));
    sparkCache.set(key, p);
  }
  return p;
}
