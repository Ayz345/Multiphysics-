/**
 * What Home reads, each part on its own: a slow or failed call leaves one part
 * empty or quiet, never the screen. Nothing here blocks the first paint.
 *
 *   runs       run.list (newest first); a live run's row is refreshed every 2 s
 *              while it lives and the window is seen, never otherwise
 *   examples   catalog.examples (55 shipped studies)
 *   kinds      catalog.study_types: a kind of question by its label
 *   peek       study.peek {paths}: does the file exist, its sentence, kind,
 *              station, parts and scene (being added to the service; absent:
 *              Home uses the app's own list and what it kept of each system)
 *   headlines  a finished run's answer: run.list's `headline` (being added),
 *              else result.open's first goal, for the few runs on screen
 *   scenes     run.scene: a run's system, tinted by its result once saved
 *   machine    machine.engines (a file lookup, no engine is started)
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { quantityName as appQuantityName } from "../../i18n/quantities";
import { api, type Example, type Json, type RunStatus, type SceneBody, type Station, type Txt } from "../../api";

export const LIVE = ["starting", "compiling", "running", "saving"];
export const isLive = (r: RunStatus) => LIVE.includes(r.state);

export type Load<T> = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; value: T };

/** run.scene's untinted shape, as study.peek and catalog.examples give a study's system */
export interface UntintedScene {
  study_file?: string;
  tinted?: false;
  quantity?: null;
  scene?: { bodies?: SceneBody[] } | null;
}

/** the bodies of an untinted scene (null when there are none) */
export function sceneBodies(s: UntintedScene | null | undefined): SceneBody[] | null {
  const b = s?.scene?.bodies;
  return Array.isArray(b) && b.length ? b : null;
}

/** study.peek's row (read defensively) */
export interface Peeked {
  path: string;
  exists: boolean;
  title?: string | null;
  ask: string | null;
  kind: (Txt & { id?: string }) | null;
  station: Station | null;
  card?: string | null;
  modified: string | null;
  draft: boolean;
  bodies: number;
  scene: UntintedScene | null;
  error?: Json;
}

/** a finished run's answer in one line */
export interface Headline {
  /** the goal in the core's words (run.list: `describe`) or its sentence (result.open: `ask`) */
  goal: Txt | null;
  value: number | null;
  unit: string | null;
  passed: boolean | null;
  /** the goal's quantity id, when known (result.open) */
  quantity?: string | null;
  /** where it came from: run.list's own field, or result.open read here */
  from: "list" | "result";
}

/** run.scene's / result.scene's profile of a part: values in the quantity's unit */
export interface TintProfile {
  values: (number | null)[];
  widths: number[];
  unit?: string | null;
  along: "x" | "y" | "z" | "radial_cyl" | "radial_sph" | null;
  from?: string | null;
  from_end?: string | null;
}
export type TintBody = SceneBody & { tint?: { value: number | null; profile?: TintProfile | null } | null };

/** a profile as the service sent it, or null when it is not one (read defensively) */
export function profileOf(b: TintBody): TintProfile | null {
  const p = b.tint?.profile as TintProfile | null | undefined;
  if (!p || !Array.isArray(p.values) || !Array.isArray(p.widths) || p.values.length !== p.widths.length || p.values.length < 2) return null;
  const along = p.along === "x" || p.along === "y" || p.along === "z" || p.along === "radial_cyl" || p.along === "radial_sph" ? p.along : null;
  return { values: p.values, widths: p.widths, unit: p.unit ?? null, along, from: typeof p.from === "string" ? p.from : null, from_end: typeof p.from_end === "string" ? p.from_end : null };
}

/** run.list's finished row `spark` (the first goal's course and its limit), when the service gives one */
export function sparkOf(r: RunStatus): { t: number[]; v: (number | null)[]; unit: string | null; limit: number | null } | null {
  const sp = r.spark as Record<string, Json> | null | undefined;
  if (!sp || typeof sp !== "object" || !Array.isArray(sp.t) || !Array.isArray(sp.v)) return null;
  const t = (sp.t as Json[]).map((x) => (typeof x === "number" ? x : NaN));
  const v = (sp.v as Json[]).map((x) => (typeof x === "number" ? x : null));
  if (t.length < 2 || t.length !== v.length) return null;
  return { t, v, unit: typeof sp.unit === "string" ? sp.unit : null, limit: typeof sp.limit === "number" ? sp.limit : null };
}
export interface RunScene {
  tinted: boolean;
  bodies: TintBody[];
  range: { min: number; max: number } | null;
  quantity: string | null;
  /** the moment of the run's clock the tint is read at (s) */
  t: number | null;
}

/** machine.engines' outside engines: found by a file lookup or the last check, missing, or not checked yet */
export interface MachineLine {
  found: number;
  missing: number;
  unchecked: number;
  total: number;
  /** machine.engines builtin.methods_built: the methods that run in the app itself (never said "ready") */
  builtin: number | null;
}

type EngineRow = { found?: boolean | null; found_state?: "found" | "partly" | "not_found" | "elsewhere" | "not_looked_up" | "not_checked" | "unusable" | null };
/** found_state where the service gives it (its file lookups alone; partly counts as missing), else
 * the older found flag */
const stateOf = (e: EngineRow) => e.found_state ?? (e.found === true ? "found" : e.found === false ? "not_found" : "not_checked");

/**
 * The one place Home chooses a quantity's display name: the service's own name
 * (catalog.quantity_names) for now. An app-side EN/TR table can be wired in here.
 */
export function quantityName(id: string, fromService: string | null, locale: string): string {
  return appQuantityName(id, locale === "tr" ? "tr" : "en", "inside") || (fromService ?? id.replace(/_/g, " "));
}

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));
const isTxt = (x: unknown): x is Txt => !!x && typeof x === "object" && "text" in (x as object);

/** run.list's row `headline` when the service gives one */
export function listHeadline(r: RunStatus): Headline | null {
  const h = r.headline as Record<string, Json> | null | undefined;
  if (!h || typeof h !== "object") return null;
  return {
    goal: isTxt(h.describe) ? (h.describe as unknown as Txt) : isTxt(h.goal) ? (h.goal as unknown as Txt) : null,
    value: typeof h.value === "number" ? h.value : null,
    unit: typeof h.unit === "string" ? h.unit : null,
    passed: typeof h.passed === "boolean" ? h.passed : null,
    from: "list",
  };
}

/** run.list's row `ask` when the service gives one */
export const runAsk = (r: RunStatus): string | null => (typeof r.ask === "string" && r.ask.trim() ? r.ask : null);

export function useHomeData(opts: { peekPaths: string[] }) {
  const [runs, setRuns] = useState<Load<RunStatus[]>>({ status: "loading" });
  const [examples, setExamples] = useState<Load<Example[]>>({ status: "loading" });
  const [kinds, setKinds] = useState<Record<string, Txt>>({});
  const [peek, setPeek] = useState<Record<string, Peeked> | null>(null);
  const [headlines, setHeadlines] = useState<Record<string, Headline | null>>({});
  const [scenes, setScenes] = useState<Record<string, RunScene | null>>({});
  const [machine, setMachine] = useState<MachineLine | null>(null);
  const alive = useRef(true);
  const asked = useRef(new Set<string>());
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  const loadRuns = useCallback(async () => {
    setRuns((p) => (p.status === "ready" ? p : { status: "loading" }));
    try {
      const r = await api.run.list();
      if (alive.current) setRuns({ status: "ready", value: r.runs ?? [] });
    } catch (e) {
      if (alive.current) setRuns({ status: "error", message: message(e) });
    }
  }, []);

  // the list without pictures first (the full list draws all 55 systems the first time, about 1.3 s);
  // the few on the shelf then ask for their own (catalog.example_scene, cached by the service)
  const loadExamples = useCallback(async () => {
    setExamples({ status: "loading" });
    try {
      const r = await api.call<{ examples?: Example[] }>("catalog.examples", { scenes: false });
      if (alive.current) setExamples({ status: "ready", value: r.examples ?? [] });
      // then whether the curated ones run here (catalog.examples check_first; the service keeps its answers)
      api.call<{ examples?: Example[] }>("catalog.examples", { scenes: false, check_first: 7 }).then(
        (c) => alive.current && c.examples?.length && setExamples({ status: "ready", value: c.examples }),
        () => undefined,
      );
    } catch (e) {
      if (alive.current) setExamples({ status: "error", message: message(e) });
    }
  }, []);
  const [exScenes, setExScenes] = useState<Record<string, SceneBody[] | null>>({});
  const wantExampleScene = useCallback((x: Example) => {
    const own = sceneBodies((x as Example & { scene?: UntintedScene }).scene);
    if (own || asked.current.has(`x|${x.path}`)) return;
    asked.current.add(`x|${x.path}`);
    api.call<{ scene?: UntintedScene | null }>("catalog.example_scene", { path: x.path }).then(
      (r) => alive.current && setExScenes((p) => ({ ...p, [x.path]: sceneBodies(r.scene) })),
      () => alive.current && setExScenes((p) => ({ ...p, [x.path]: null })),
    );
  }, []);
  // whether an example runs here: the row's cached answer, else asked for the cards on screen (about a second each, once)
  const [exChecks, setExChecks] = useState<Record<string, Pick<Example, "runs_here" | "kind" | "kind_words" | "switch">>>({});
  const wantExampleCheck = useCallback((x: Example) => {
    if (x.kind || asked.current.has(`c|${x.path}`)) return;
    asked.current.add(`c|${x.path}`);
    api.call<Pick<Example, "runs_here" | "kind" | "kind_words" | "switch">>("catalog.example_check", { path: x.path }).then(
      (r) => alive.current && setExChecks((p) => ({ ...p, [x.path]: { runs_here: r.runs_here, kind: r.kind, kind_words: r.kind_words, switch: r.switch } })),
      () => undefined,
    );
  }, []);
  const exampleCheck = (x: Example) => (x.kind ? x : exChecks[x.path] ?? null);
  const exampleBodies = (x: Example): SceneBody[] | null => sceneBodies((x as Example & { scene?: UntintedScene }).scene) ?? exScenes[x.path] ?? null;

  useEffect(() => {
    void loadRuns();
    void loadExamples();
    api.catalog.studyTypes().then(
      (r) => {
        const map: Record<string, Txt> = {};
        for (const f of r.families ?? []) for (const ty of f.types ?? []) map[ty.id] = ty.label;
        if (alive.current) setKinds(map);
      },
      () => undefined,
    );
    api.call<{ engines?: EngineRow[]; builtin?: { methods_built?: number | null } | null }>("machine.engines").then(
      (r) => {
        const list = r.engines ?? [];
        const built = typeof r.builtin?.methods_built === "number" ? r.builtin.methods_built : null;
        const states = list.map(stateOf);
        if (alive.current && (list.length || built))
          setMachine({
            found: states.filter((s) => s === "found").length,
            missing: states.filter((s) => s === "not_found" || s === "partly" || s === "unusable").length,
            // not checked here: runs in WSL (not checked unless pressed), nothing to look up, or an older service's word
            unchecked: states.filter((s) => s === "not_checked" || s === "elsewhere" || s === "not_looked_up").length,
            total: list.length,
            builtin: built,
          });
      },
      () => undefined,
    );
  }, [loadRuns, loadExamples]);

  // study.peek: one call for every path Home may show (recent files and the curated examples)
  const peekKey = opts.peekPaths.join("\n");
  useEffect(() => {
    if (!opts.peekPaths.length) return;
    let dead = false;
    api.call<{ studies?: Peeked[] }>("study.peek", { paths: opts.peekPaths }).then(
      (r) => {
        if (dead || !alive.current) return;
        const map: Record<string, Peeked> = {};
        for (const s of r.studies ?? []) if (s && typeof s.path === "string") map[s.path.replace(/\\/g, "/").toLowerCase()] = s;
        setPeek(map);
      },
      () => undefined, // not offered yet, or failed: Home keeps the app's own list
    );
    return () => {
      dead = true;
    };
  }, [peekKey]); // eslint-disable-line react-hooks/exhaustive-deps

  // a live run's row, every 2 s while it lives and the window is seen
  const live = runs.status === "ready" ? runs.value.filter(isLive).map((r) => r.folder ?? "").filter(Boolean) : [];
  const liveKey = live.join("|");
  useEffect(() => {
    if (!live.length) return;
    let timer = 0;
    const tick = async () => {
      if (document.visibilityState === "visible") {
        const next = await Promise.all(live.map((f) => api.run.status(f).catch(() => null)));
        if (!alive.current) return;
        setRuns((p) => {
          if (p.status !== "ready") return p;
          return { status: "ready", value: p.value.map((r) => next.find((n) => n && n.folder === r.folder) ?? r) };
        });
      }
      timer = window.setTimeout(tick, 2000);
    };
    timer = window.setTimeout(tick, 2000);
    return () => window.clearTimeout(timer);
  }, [liveKey]); // eslint-disable-line react-hooks/exhaustive-deps

  /** a finished run's answer: the row's own, else read once from result.open */
  const wantHeadline = useCallback((r: RunStatus) => {
    const folder = r.folder;
    if (!folder || r.state !== "done") return;
    if (listHeadline(r)) return;
    if (asked.current.has(`h|${folder}`)) return;
    asked.current.add(`h|${folder}`);
    {
      api.result.open(folder).then(
        (o) => {
          const g = ((o.goals ?? []) as Record<string, Json>[])[0];
          const h: Headline | null = g
            ? {
                goal: typeof g.ask === "string" ? { key: null, text: g.ask, source: "study" } : null,
                value: typeof g.value === "number" ? g.value : null,
                unit: typeof g.unit === "string" ? g.unit : null,
                passed: typeof g.passed === "boolean" ? g.passed : null,
                quantity: typeof g.quantity === "string" ? g.quantity : null,
                from: "result",
              }
            : null;
          if (alive.current) setHeadlines((q) => ({ ...q, [folder]: h }));
        },
        () => alive.current && setHeadlines((q) => ({ ...q, [folder]: null })),
      );
    }
  }, []);

  /** a run's system: untinted from its snapshot while it runs, tinted by the result once saved */
  const wantScene = useCallback((r: RunStatus) => {
    const folder = r.folder;
    if (!folder) return;
    const key = `${folder}|${isLive(r) ? "live" : r.state}`;
    if (asked.current.has(`s|${key}`)) return;
    asked.current.add(`s|${key}`);
    {
      api.call<{ tinted?: boolean; scene?: { bodies?: TintBody[] }; range?: { min: number | null; max: number | null }; quantity?: string; t?: number }>("run.scene", { folder }).then(
        (s) => {
          const bodies = s.scene?.bodies ?? [];
          const rg = s.range && s.range.min !== null && s.range.max !== null ? { min: s.range.min as number, max: s.range.max as number } : null;
          if (alive.current) setScenes((q) => ({ ...q, [key]: bodies.length ? { tinted: !!s.tinted && !!rg, bodies, range: rg, quantity: s.quantity ?? null, t: typeof s.t === "number" ? s.t : null } : null }));
        },
        () => alive.current && setScenes((q) => ({ ...q, [key]: null })),
      );
    }
  }, []);

  /** a quantity's short name and its unit, as the catalogue says them (catalog.quantity_names) */
  const [quantities, setQuantities] = useState<Record<string, { name: Txt | null; unit: string | null }>>({});
  const wantQuantity = useCallback((id: string | null) => {
    if (!id || asked.current.has(`q|${id}`)) return;
    asked.current.add(`q|${id}`);
    api.call<{ quantities?: { id: string; name_text?: Txt; unit?: string }[] }>("catalog.quantity_names", { ids: [id] }).then(
      (r) => {
        const q = (r.quantities ?? []).find((x) => x.id === id);
        if (q && alive.current) setQuantities((p) => ({ ...p, [id]: { name: q.name_text ?? null, unit: typeof q.unit === "string" ? q.unit : null } }));
      },
      () => undefined,
    );
  }, []);

  const sceneOf = (r: RunStatus): RunScene | null => (r.folder ? (scenes[`${r.folder}|${isLive(r) ? "live" : r.state}`] ?? null) : null);
  /** whether run.scene has answered for this run (with a system or not) */
  const sceneTried = (r: RunStatus): boolean => !!r.folder && `${r.folder}|${isLive(r) ? "live" : r.state}` in scenes;
  /** whether catalog.example_scene has answered for this example */
  const exampleTried = (x: Example): boolean => !!sceneBodies((x as Example & { scene?: UntintedScene }).scene) || x.path in exScenes;
  const headlineOf = (r: RunStatus): Headline | null => listHeadline(r) ?? (r.folder ? (headlines[r.folder] ?? null) : null);
  const peekOf = (path: string): Peeked | null => (peek ? (peek[path.replace(/\\/g, "/").toLowerCase()] ?? null) : null);

  return { sceneTried, exampleTried, quantities, wantQuantity, runs, loadRuns, examples, loadExamples, exampleBodies, wantExampleScene, exScenes, exChecks, wantExampleCheck, exampleCheck, kinds, peek, peekOf, headlineOf, wantHeadline, sceneOf, wantScene, machine };
}
