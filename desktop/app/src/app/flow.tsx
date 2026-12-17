/**
 * Flow controller: the service's Flow, the cursor (which card is on screen),
 * history for Back, the scene for the stage, loading/error state, saving and
 * where the study lives.
 *
 * Screens never call the api for flow changes directly; they use these actions:
 *   answer(card, value) / accept(card)   flow.answer, then move to the next card
 *   geometry(call)                        any call returning {flow}; stays on the card
 *   advance()  goto(id)  back()  backTo(pred)
 *
 * Errors: a refusal comes back to the caller (a Txt from answer, a thrown
 * Refused from geometry). Any other failure shows the error state, and the
 * caller's promise WAITS: "Try again" re-sends, and when that succeeds the
 * caller's await continues as if nothing had failed (it moves on by itself).
 *
 * Saving (every change, autosaved): a new study and every copy go into the
 * drafts folder; a draft of the app's own is edited in place; an example always
 * opens as a copy; any other file asks once (OPEN_CHOICE) whether to work on a
 * copy (default) or on the file itself, and a file that cannot be written (in
 * the core) only offers the copy. Nothing is ever saved onto a shipped study.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, Refused, type Card, type FileInfo, type Flow, type Json, type Scene, type Station, type Txt } from "../api";
import { joinPath } from "../api/transport";
import { transitionFor, type TransitionInfo } from "./answerTransitions";
import { fileName, isUnder, recentStudies, rememberStudy, samePath, slug, stamp } from "./recent";
import { useSettings } from "./settings";
import { thought } from "../screens/thought/client";

export type Direction = 1 | -1;
export const HOME = "home";
/** the small card asking how to open a file from elsewhere (screens/start) */
export const OPEN_CHOICE = "open:choice";

export interface FlowError {
  message: string;
  retry: () => void;
}

export type SaveState = { state: "idle" } | { state: "saving" } | { state: "saved"; path: string } | { state: "failed"; why: string };

/**
 * Where answers are saved.
 *   none   nowhere (mock, fixture, or a file waiting for the copy/edit choice)
 *   draft  the drafts folder; path null until the first save names it
 *   file   a file the person chose to edit (or saved as)
 */
export interface SaveTarget {
  kind: "none" | "draft" | "file";
  path: string | null;
  /** the file this study is a copy of (an example, or a file opened as a copy) */
  copyOf: string | null;
}

export interface OpenChoice {
  path: string;
  name: string;
  writable: boolean;
  because: Txt | null;
}

/**
 * App-side screens: everything that is not a card of the open study (D1 Launch,
 * D2 Live, E1 Answer, E2 Explore, E3 Record, E4 Side by side, This machine).
 * Their cursor starts with "app/"; they enter through enterPlace, so they are in
 * the Back history like any card. A place says the rail's station, and
 * `detached` when it is about a saved run that is not the open study's (opened
 * from Home or a dev link): the study's sentence bar and system stay out of it,
 * and the bar shows the place's own `sentence` instead (not expandable).
 */
export interface Place {
  station: Station | null;
  detached: boolean;
  /** the bar's sentence on a detached place (a saved run's own); null: no bar */
  sentence?: string | null;
}
export const isPlace = (cursor: string) => cursor.startsWith("app/");

/**
 * The thought cards, behind the flow switch (settings.thoughtFlow, ?flow=thought): each of
 * the four cards is a place "app/thought/<card>" drawn by screens/thought. With the switch off none
 * of this is reached and the question cards behave as before.
 */
export type ThoughtCardPlace = "system" | "effects" | "question" | "model";
export const THOUGHT_PREFIX = "app/thought/";
export const thoughtCursor = (card: ThoughtCardPlace) => `${THOUGHT_PREFIX}${card}`;
export const isThoughtCursor = (cursor: string) => cursor.startsWith(THOUGHT_PREFIX);
/** the station a thought card stands in (the old stations: the rail itself is drawn from thought.flow) */
export const thoughtPlace = (card: ThoughtCardPlace): Place => ({ station: card === "system" ? "system" : card === "model" ? "model" : "question", detached: false });

export interface ActiveTransition extends TransitionInfo {
  shown: boolean;
}

interface State {
  status: "ready" | "loading" | "error";
  flow: Flow | null;
  scene: Scene | null;
  cursor: string;
  history: string[];
  direction: Direction;
  busy: boolean;
  error: FlowError | null;
  /** the file the open study was saved to last (kept for older callers) */
  path: string | null;
  save: SaveState;
  target: SaveTarget;
  file: FileInfo | null;
  openChoice: OpenChoice | null;
  transition: ActiveTransition | null;
  notice: "restarted" | null;
  /** each place entered, by cursor: Back to a place finds it as it was */
  places: Record<string, Place>;
  /** the card the person was on when they went back through the sentence bar to change an answer */
  returnTo: string | null;
  /** the open study is a copy of a shipped example (its Model card offers "Look through it from the start") */
  example: boolean;
  /** the open study is saved nowhere yet (Home's "Design a part" before its part is put in it) */
  loose: boolean;
}

/** every card before `to` in the flow is answered (or needs no answer), but for `except`, the one being answered now */
function settledBefore(flow: Flow, to: string, except: string): boolean {
  const ids = flow.cards.map((c) => c.id);
  const i = ids.indexOf(to);
  if (i < 0) return false;
  return flow.cards.slice(0, i).every((c) => c.id === except || c.answered || !c.required);
}

export interface OpenOptions {
  /** an example (catalog.examples): always a copy */
  example?: boolean;
  /** skip the question: open as a copy, or edit in place */
  as?: "copy" | "edit";
  /** the thought card a copy opens on (Home's "From the start": the System card of an example's copy) */
  at?: ThoughtCardPlace;
}

export interface FlowApi extends State {
  /** the place on screen (an "app/..." cursor); null on a card or Home */
  place: Place | null;
  card: Card | null;
  hasStudy: boolean;
  /** go to an app-side screen ("app/..."); Back returns through the history. `back`: a step back to it (the thought cards' Back, the rail's earlier station): the history
   * returns to where it stood there when it holds it, and the card slides in from the left */
  enterPlace(cursor: string, place: Place, opts?: { back?: boolean }): void;
  /** the place on screen tells the skeleton its sentence or station (useShellFrame) */
  framePlace(patch: Partial<Place>): void;
  /** a sentence (Home's field) answers A1 at once and opens the study on the card after it */
  newStudy(): Promise<void>;
  /** Home's "Design a part": a new study that is saved nowhere, opened on an app place (the part screen alone) with
   * the System card under it; keepStudy makes it a draft like any new study's, saved from then on */
  newLoose(cursor: string, place: Place): Promise<void>;
  keepStudy(): void;
  /** no path: the open dialog */
  openStudy(path?: string, opts?: OpenOptions): Promise<void>;
  /** the answer to OPEN_CHOICE */
  chooseOpen(how: "copy" | "edit"): Promise<void>;
  goHome(): void;
  /** flow.answer; resolves to the refusal (null when accepted) */
  answer(cardId: string, value: Json): Promise<Txt | null>;
  accept(cardId: string): Promise<Txt | null>;
  /** run a call that returns {flow}; a Refused is thrown on */
  geometry<T extends { flow: Flow }>(call: () => Promise<T>): Promise<T>;
  /** after a thought-card edit: read the scene again (the stage) and save as any answer does */
  afterEdit(): Promise<void>;
  /** after thought.stand: where the person stands is saved, when the study already has a file (a copy
   * nobody has changed yet is not written by looking at it) */
  afterStand(): void;
  /** read the scene again for the stage (a card arrived; nothing is saved) */
  refreshScene(): Promise<void>;
  advance(): void;
  back(): void;
  backTo(accept: (id: string) => boolean): void;
  goto(cardId: string, opts?: { fromBar?: boolean }): void;
  /** Continue on this card goes straight back to returnTo (the sentence bar's detour) */
  canReturn: boolean;
  saveAs(): Promise<void>;
  findCard(id: string): Card | null;
  dismissNotice(): void;
}

const Ctx = createContext<FlowApi | null>(null);

function nextAfter(flow: Flow, id: string): string {
  const ids = flow.cards.map((c) => c.id);
  const i = ids.indexOf(id);
  if (i >= 0 && i + 1 < ids.length) return ids[i + 1];
  // C0.resolve leaves the flow once the resolver ran: the model station starts at its first card
  // (else an unanswered-card search lands past the zeros list and C3, often on C4)
  if (id === "C0.resolve") {
    const first = flow.stations.find((s) => s.id === "model")?.cards[0];
    if (first) return first;
  }
  return flow.current ?? ids[ids.length - 1] ?? id;
}

function sceneOf(flow: Flow): Scene | null {
  return flow.cards.find((c) => c.id === "A2.parts")?.scene ?? null;
}

/** the kind of question chosen at B1, as its label */
function kindOf(flow: Flow): Txt | null {
  const b1 = flow.cards.find((c) => c.id === "B1.type");
  if (!b1 || !b1.answered || typeof b1.value !== "string") return null;
  for (const fam of (b1.options ?? []) as { types?: { id: string; label: Txt }[] }[]) {
    const t = fam.types?.find((x) => x.id === b1.value);
    if (t) return t.label;
  }
  return null;
}

const NO_TARGET: SaveTarget = { kind: "none", path: null, copyOf: null };

/** thought.flow's `current`: a reopened draft lands on the first card not complete (system if unread) */
async function thoughtCurrent(): Promise<ThoughtCardPlace> {
  try {
    return (await thought.flow()).current;
  } catch {
    return "system";
  }
}

export function FlowProvider({ children }: { children: ReactNode }) {
  const { thoughtFlow } = useSettings();
  const thoughtOn = useRef(thoughtFlow);
  thoughtOn.current = thoughtFlow;
  const [s, setS] = useState<State>({
    status: "ready",
    flow: null,
    scene: null,
    cursor: HOME,
    history: [],
    direction: 1,
    busy: false,
    error: null,
    path: null,
    save: { state: "idle" },
    target: NO_TARGET,
    file: null,
    openChoice: null,
    transition: null,
    notice: null,
    places: {},
    returnTo: null,
    example: false,
    loose: false,
  });
  const ref = useRef(s);
  ref.current = s;
  const drafts = useRef<Promise<string | null> | null>(null);
  const draftsDir = () => (drafts.current ??= api.transport.draftsDir().catch(() => null));

  const fail = useCallback((e: unknown, retry: () => void) => {
    const message = e instanceof Error ? e.message : String(e);
    setS((p) => ({ ...p, busy: false, error: { message, retry } }));
  }, []);

  /** take a new flow from the service; scene from the A2 card, else asked for */
  const take = useCallback(async (flow: Flow, patch: Partial<State> = {}) => {
    let scene = sceneOf(flow);
    if (!scene) {
      try {
        scene = await api.scene();
      } catch {
        scene = null;
      }
    }
    setS((p) => {
      const cursor = patch.cursor ?? p.cursor;
      const ok = cursor === HOME || cursor === OPEN_CHOICE || isPlace(cursor) || flow.cards.some((c) => c.id === cursor);
      // a study opened anew (its save target given) is an example's copy only when its opening says so
      const example = patch.example ?? ("target" in patch ? false : p.example);
      const loose = patch.loose ?? ("target" in patch ? false : p.loose);
      return { ...p, ...patch, example, loose, flow, scene, busy: false, error: null, cursor: ok ? cursor : (flow.current ?? flow.cards[0]?.id ?? HOME) };
    });
  }, []);

  /* ---------------- saving ---------------- */

  const saveTimer = useRef<number | null>(null);
  const saveNow = useCallback(async () => {
    const cur = ref.current;
    const target = cur.target;
    if (!cur.flow || target.kind === "none") return;
    let path = target.path;
    try {
      if (!path) {
        const dir = await draftsDir();
        if (!dir) return;
        path = joinPath(dir, `${slug(cur.flow.title || "untitled")}-${stamp()}.json`);
      }
      setS((p) => ({ ...p, save: { state: "saving" } }));
      const r = await api.studySave(path);
      const now = ref.current;
      const flow = now.flow;
      if (flow) {
        const station = flow.cards.find((c) => c.id === now.cursor)?.station ?? null;
        rememberStudy({
          path: r.path,
          title: flow.title,
          ask: (flow.cards.find((c) => c.id === "A1.sentence")?.value as string | null) ?? null,
          modified: new Date().toISOString(),
          kind: kindOf(flow),
          station,
          answered: flow.cards.filter((c) => c.answered).length,
          cards: flow.cards.length,
          draft: target.kind === "draft",
        });
      }
      setS((p) => ({ ...p, path: r.path, file: r.file ?? p.file, target: { ...p.target, path: r.path }, save: { state: "saved", path: r.path } }));
    } catch (e) {
      const why = e instanceof Refused ? e.text.text : e instanceof Error ? e.message : String(e);
      setS((p) => ({ ...p, save: { state: "failed", why } }));
    }
  }, []);

  const autosave = useCallback(() => {
    if (ref.current.target.kind === "none") return;
    if (saveTimer.current) window.clearTimeout(saveTimer.current);
    saveTimer.current = window.setTimeout(() => void saveNow(), 500);
  }, [saveNow]);

  const nowhere = api.transport.kind === "mock" || api.transport.kind === "fixture";

  /* ---------------- study ---------------- */

  const newStudy = useCallback(async () => {
    setS((p) => ({ ...p, busy: true, error: null }));
    try {
      const { flow } = await api.studyNew();
      // a new study opens on A1, the sentence card (Home has no field); with the thought
      // cards, on the system card (there is no sentence card)
      const th = thoughtOn.current;
      await take(flow, {
        cursor: th ? thoughtCursor("system") : "A1.sentence",
        ...(th ? { places: { ...ref.current.places, [thoughtCursor("system")]: thoughtPlace("system") } } : {}),
        history: [HOME],
        direction: 1,
        path: null,
        file: null,
        openChoice: null,
        target: nowhere ? NO_TARGET : { kind: "draft", path: null, copyOf: null },
        save: { state: "idle" },
      });
    } catch (e) {
      fail(e, () => void newStudy());
    }
  }, [take, fail, nowhere, autosave]);

  const newLoose = useCallback(
    async (cursor: string, place: Place) => {
      setS((p) => ({ ...p, busy: true, error: null }));
      try {
        const { flow } = await api.studyNew();
        // under the place, the System card: a step back to it (the part put in the study) leaves Home behind it
        const sys = thoughtCursor("system");
        await take(flow, {
          cursor,
          places: { ...ref.current.places, [cursor]: place, [sys]: thoughtPlace("system") },
          history: [HOME, sys],
          direction: 1,
          path: null,
          file: null,
          openChoice: null,
          target: NO_TARGET,
          save: { state: "idle" },
          loose: true,
        });
      } catch (e) {
        fail(e, () => void newLoose(cursor, place));
      }
    },
    [take, fail],
  );
  const keepStudy = useCallback(() => {
    if (!ref.current.loose) return;
    const target: SaveTarget = nowhere ? NO_TARGET : { kind: "draft", path: null, copyOf: null };
    setS((p) => ({ ...p, loose: false, target }));
    ref.current = { ...ref.current, loose: false, target };
  }, [nowhere]);

  /** open as a copy: a new study with no file, saved into the drafts at its first change */
  const openCopy = useCallback(
    async (path: string, example = false, at?: ThoughtCardPlace) => {
      const r = await api.studyOpenCopy(path);
      // an example opens where a person can do something: its model worked out, at C4 ("Run it as it
      // is" or "Walk through it"); a study whose model still asks questions opens where they start
      let flow = r.flow;
      let cursor = r.flow.current ?? "A2.parts";
      if (thoughtOn.current) {
        const card: ThoughtCardPlace = at ?? (example ? "model" : await thoughtCurrent());
        cursor = thoughtCursor(card);
        await take(flow, {
          cursor,
          places: { ...ref.current.places, [cursor]: thoughtPlace(card) },
          history: [HOME],
          direction: 1,
          path: null,
          file: r.file,
          openChoice: null,
          target: nowhere ? NO_TARGET : { kind: "draft", path: null, copyOf: path },
          save: { state: "idle" },
          example,
        });
        return;
      }
      if (example && !at) {
        try {
          flow = (await api.call<{ flow: Flow }>("model.resolve")).flow;
          const open = flow.cards.some((c) => c.id.startsWith("C1.open:") && c.required && !c.answered);
          if (!open && flow.cards.some((c) => c.id === "C4.contract")) cursor = "C4.contract";
        } catch {
          flow = r.flow;
        }
      }
      await take(flow, {
        cursor: at ? "A2.parts" : cursor,
        history: [HOME],
        direction: 1,
        path: null,
        file: r.file,
        openChoice: null,
        target: nowhere ? NO_TARGET : { kind: "draft", path: null, copyOf: path },
        save: { state: "idle" },
      });
    },
    [take, nowhere],
  );

  const openStudy = useCallback(
    async (given?: string, opts: OpenOptions = {}) => {
      const path = given ?? (await api.transport.pickOpen());
      if (!path) return;
      setS((p) => ({ ...p, busy: true, error: null }));
      try {
        if (opts.example || opts.as === "copy") return await openCopy(path, !!opts.example, opts.at);
        const dir = await draftsDir();
        const r = await api.studyOpen(path);
        const ownDraft = isUnder(r.path ?? path, dir);
        if (ownDraft || opts.as === "edit") {
          // a draft of the app's own is edited in place (thought cards: on the first card not complete)
          const tc = thoughtOn.current ? thoughtCursor(await thoughtCurrent()) : null;
          await take(r.flow, {
            cursor: tc ?? r.flow.current ?? "A2.parts",
            ...(tc ? { places: { ...ref.current.places, [tc]: thoughtPlace(tc.slice(THOUGHT_PREFIX.length) as ThoughtCardPlace) } } : {}),
            history: [HOME],
            direction: 1,
            path: r.path,
            file: r.file,
            openChoice: null,
            target: nowhere || !r.file?.writable ? NO_TARGET : { kind: ownDraft ? "draft" : "file", path: r.path, copyOf: null },
            save: r.path ? { state: "saved", path: r.path } : { state: "idle" },
          });
          return;
        }
        // a file from elsewhere: ask once, a copy is the default; nothing is saved meanwhile
        await take(r.flow, {
          cursor: OPEN_CHOICE,
          history: [HOME],
          direction: 1,
          path: null,
          file: r.file,
          openChoice: { path: r.path ?? path, name: fileName(r.path ?? path), writable: !!r.file?.writable, because: r.file?.not_writable_because ?? null },
          target: NO_TARGET,
          save: { state: "idle" },
        });
      } catch (e) {
        fail(e, () => void openStudy(path, opts));
      }
    },
    [take, fail, openCopy, nowhere],
  );

  const chooseOpen = useCallback(
    async (how: "copy" | "edit") => {
      const cur = ref.current;
      const choice = cur.openChoice;
      if (!choice || !cur.flow) return;
      setS((p) => ({ ...p, busy: true, error: null }));
      try {
        if (how === "copy" || !choice.writable) return await openCopy(choice.path);
        // the study is already open on the file: from here on, answers are saved into it
        const tc = thoughtOn.current ? thoughtCursor(await thoughtCurrent()) : null;
        setS((p) => ({
          ...p,
          busy: false,
          cursor: tc ?? cur.flow!.current ?? cur.flow!.cards[0]?.id ?? "A2.parts",
          ...(tc ? { places: { ...p.places, [tc]: thoughtPlace(tc.slice(THOUGHT_PREFIX.length) as ThoughtCardPlace) } } : {}),
          path: choice.path,
          openChoice: null,
          target: nowhere ? NO_TARGET : { kind: "file", path: choice.path, copyOf: null },
          save: { state: "saved", path: choice.path },
        }));
        rememberStudy({ path: choice.path, title: cur.flow.title, ask: (cur.flow.cards.find((c) => c.id === "A1.sentence")?.value as string | null) ?? null, modified: new Date().toISOString(), kind: kindOf(cur.flow), draft: false });
      } catch (e) {
        fail(e, () => void chooseOpen(how));
      }
    },
    [openCopy, fail, nowhere],
  );

  const goHome = useCallback(() => {
    setS((p) => ({ ...p, cursor: HOME, history: [], direction: -1, error: null, openChoice: null, returnTo: null }));
  }, []);

  // where the person stands (flow.stand): moving to a card without answering it (goto, back,
  // advance) is recorded too, so Home's cards say where a study really stopped. Fire and forget.
  const stood = useRef<string | null>(null);
  const onCard = !!s.flow && s.flow.cards.some((c) => c.id === s.cursor);
  useEffect(() => {
    if (!onCard || stood.current === s.cursor) return;
    stood.current = s.cursor;
    api.call("flow.stand", { card: s.cursor }).catch(() => undefined);
  }, [s.cursor, onCard]);

  // the service was started again: it no longer holds the study; reopen the last save
  useEffect(
    () =>
      api.transport.onRestart(() => {
        const cur = ref.current;
        if (cur.target.kind !== "none" && cur.path && cur.flow) {
          void api.studyOpen(cur.path).then(
            (r) => take(r.flow, { notice: "restarted", file: r.file }),
            () => setS((p) => ({ ...p, cursor: HOME, flow: null, notice: "restarted" })),
          );
        } else if (cur.flow) setS((p) => ({ ...p, cursor: HOME, flow: null, notice: "restarted" }));
      }),
    [take],
  );

  /* ---------------- answers ---------------- */

  /**
   * Send an answer. A refusal resolves with its Txt. Any other failure shows the
   * error and keeps this promise pending: "Try again" re-sends, and the caller's
   * await continues when that succeeds. A matching answer transition runs around
   * every attempt, measured.
   */
  const send = useCallback(
    (cardId: string, value: Json | undefined, call: () => Promise<{ flow: Flow; refused?: { text: Txt } }>): Promise<Txt | null> =>
      new Promise<Txt | null>((resolve) => {
        const attempt = async () => {
          setS((p) => ({ ...p, busy: true, error: null }));
          const tr = transitionFor(cardId, value);
          const info: TransitionInfo | null = tr ? { id: tr.id, cardId, value, startedAt: performance.now() } : null;
          let shown = false;
          let ok = false;
          const timer = tr && info ? window.setTimeout(() => {
            shown = true;
            setS((p) => ({ ...p, transition: { ...info, shown: true } }));
            tr.onStart?.(info);
          }, tr.showAfter ?? 900) : null;
          if (info) setS((p) => ({ ...p, transition: { ...info, shown: false } }));
          try {
            const res = await call();
            if (res.refused) {
              await take(res.flow);
              resolve(res.refused.text);
              return;
            }
            const cur = ref.current;
            // an answer can replace its own card (B2.quantity:new becomes the new goal's B2.quantity:<g>):
            // move on from the card that took its place, not from the flow's first open card
            let from = cardId;
            if (!res.flow.cards.some((c) => c.id === cardId)) {
              const before = new Set(cur.flow?.cards.map((c) => c.id) ?? []);
              const born = res.flow.cards.find((c) => !before.has(c.id));
              if (born) from = born.id;
            }
            // an answer changed from the sentence bar: straight back to where the person was, when nothing between is open
            const back = cur.returnTo && cur.returnTo !== from && settledBefore(res.flow, cur.returnTo, from) ? cur.returnTo : null;
            const next = back ?? nextAfter(res.flow, from);
            await take(res.flow, { cursor: next, history: next !== cur.cursor ? [...cur.history, cur.cursor] : cur.history, direction: 1, returnTo: back || next === cur.returnTo ? null : cur.returnTo });
            autosave();
            ok = true;
            resolve(null);
          } catch (e) {
            if (e instanceof Refused) {
              setS((p) => ({ ...p, busy: false }));
              resolve(e.text);
            } else fail(e, () => void attempt());
          } finally {
            if (timer) window.clearTimeout(timer);
            if (tr && info) {
              setS((p) => ({ ...p, transition: null }));
              tr.onEnd?.({ ...info, ms: performance.now() - info.startedAt, shown, ok });
            }
          }
        };
        void attempt();
      }),
    [take, fail, autosave],
  );

  const answer = useCallback((cardId: string, value: Json) => send(cardId, value, () => api.answer(cardId, value)), [send]);
  const accept = useCallback((cardId: string) => send(cardId, undefined, () => api.accept(cardId)), [send]);

  const geometry = useCallback(
    <T extends { flow: Flow }>(call: () => Promise<T>): Promise<T> =>
      new Promise<T>((resolve, reject) => {
        const attempt = async () => {
          setS((p) => ({ ...p, busy: true, error: null }));
          try {
            const r = await call();
            await take(r.flow);
            autosave();
            resolve(r);
          } catch (e) {
            if (e instanceof Refused) {
              setS((p) => ({ ...p, busy: false }));
              reject(e);
            } else fail(e, () => void attempt()); // pending until "Try again" succeeds
          }
        };
        void attempt();
      }),
    [take, fail, autosave],
  );

  const refreshScene = useCallback(async () => {
    try {
      const scene = await api.scene();
      setS((p) => ({ ...p, scene }));
    } catch {
      /* the stage keeps what it shows */
    }
  }, []);
  const afterEdit = useCallback(async () => {
    await refreshScene();
    autosave();
  }, [autosave, refreshScene]);
  const afterStand = useCallback(() => {
    if (ref.current.target.path) autosave();
  }, [autosave]);

  /* ---------------- moving ---------------- */

  const advance = useCallback(() => {
    setS((p) => {
      if (!p.flow) return p;
      // a screen that answered through its own call (A3's matter.*) moves on here: the bar's detour ends the same way
      const back = p.returnTo && p.returnTo !== p.cursor && settledBefore(p.flow, p.returnTo, p.cursor) ? p.returnTo : null;
      const next = back ?? nextAfter(p.flow, p.cursor);
      if (next === p.cursor) return p;
      return { ...p, cursor: next, history: [...p.history, p.cursor], direction: 1, error: null, returnTo: back || next === p.returnTo ? null : p.returnTo };
    });
  }, []);

  const backTo = useCallback((accept?: (id: string) => boolean) => {
    setS((p) => {
      if (p.busy) return p;
      const ids = new Set(p.flow?.cards.map((c) => c.id) ?? []);
      const h = [...p.history];
      let prev: string | undefined;
      while ((prev = h.pop()) !== undefined) {
        if (prev === HOME) break;
        if ((ids.has(prev) || isPlace(prev)) && prev !== p.cursor && (!accept || accept(prev))) break;
      }
      if (prev === undefined) return p;
      return { ...p, cursor: prev, history: prev === HOME ? [] : h, direction: -1, error: null, openChoice: prev === HOME ? null : p.openChoice };
    });
  }, []);
  const back = useCallback(() => backTo(), [backTo]);

  const goto = useCallback((cardId: string, opts: { fromBar?: boolean } = {}) => {
    setS((p) => {
      if (!p.flow || cardId === p.cursor) return p;
      const ids = p.flow.cards.map((c) => c.id);
      const dir: Direction = ids.indexOf(cardId) < ids.indexOf(p.cursor) ? -1 : 1;
      // back through the bar from a card: remember where the person was (the first such place, until they are back)
      if (opts.fromBar) {
        const returnTo = dir < 0 && ids.includes(p.cursor) ? (p.returnTo ?? p.cursor) : p.returnTo;
        return { ...p, cursor: cardId, history: [...p.history, p.cursor], direction: dir, error: null, returnTo };
      }
      // a screen moving forward on its own (A3 to A4 after a pick) ends the bar's detour where it began
      const to = dir > 0 && p.returnTo && p.returnTo !== p.cursor && settledBefore(p.flow, p.returnTo, p.cursor) ? p.returnTo : cardId;
      const back: Direction = to === cardId ? dir : 1;
      return { ...p, cursor: to, history: [...p.history, p.cursor], direction: back, error: null, returnTo: to === p.returnTo ? null : p.returnTo };
    });
  }, []);

  const enterPlace = useCallback((cursor: string, place: Place, opts: { back?: boolean } = {}) => {
    setS((p) => {
      const places = { ...p.places, [cursor]: place };
      if (p.cursor === cursor) return { ...p, places };
      if (opts.back) {
        const home = p.history.lastIndexOf(HOME);
        const at = p.history.lastIndexOf(cursor);
        const history = at > home ? p.history.slice(0, at) : [...p.history, p.cursor];
        return { ...p, cursor, places, history, direction: -1, error: null, openChoice: null };
      }
      return { ...p, cursor, places, history: [...p.history, p.cursor], direction: 1, error: null, openChoice: null };
    });
  }, []);

  const framePlace = useCallback((patch: Partial<Place>) => {
    setS((p) => {
      const cur = isPlace(p.cursor) ? p.places[p.cursor] : undefined;
      if (!cur) return p;
      const next = { ...cur, ...patch };
      return next.station === cur.station && next.sentence === cur.sentence && next.detached === cur.detached ? p : { ...p, places: { ...p.places, [p.cursor]: next } };
    });
  }, []);

  const saveAs = useCallback(async () => {
    const cur = ref.current;
    if (!cur.flow || nowhere) return;
    const dir = await draftsDir();
    const suggested = cur.target.path ?? (dir ? joinPath(dir, `${slug(cur.flow.title || "untitled")}.json`) : `${slug(cur.flow.title)}.json`);
    const path = await api.transport.pickSave(suggested);
    if (!path) return;
    const target: SaveTarget = { kind: isUnder(path, dir) ? "draft" : "file", path, copyOf: cur.target.copyOf };
    setS((p) => ({ ...p, path, target }));
    ref.current = { ...ref.current, path, target };
    await saveNow();
  }, [saveNow, nowhere]);

  const value = useMemo<FlowApi>(() => {
    const card = s.cursor === HOME || s.cursor === OPEN_CHOICE || isPlace(s.cursor) ? null : (s.flow?.cards.find((c) => c.id === s.cursor) ?? null);
    const place = isPlace(s.cursor) ? (s.places[s.cursor] ?? null) : null;
    return {
      ...s,
      place,
      card,
      hasStudy: !!s.flow && s.cursor !== HOME && s.cursor !== OPEN_CHOICE && !place?.detached,
      canReturn: !!s.flow && !!s.returnTo && !!card && card.id !== s.returnTo && settledBefore(s.flow, s.returnTo, card.id),
      enterPlace,
      framePlace,
      newStudy,
      newLoose,
      keepStudy,
      openStudy,
      chooseOpen,
      goHome,
      answer,
      accept,
      geometry,
      afterEdit,
      afterStand,
      refreshScene,
      advance,
      back,
      backTo,
      goto,
      saveAs,
      findCard: (id: string) => s.flow?.cards.find((c) => c.id === id) ?? null,
      dismissNotice: () => setS((p) => ({ ...p, notice: null })),
    };
  }, [s, enterPlace, framePlace, newStudy, newLoose, keepStudy, openStudy, chooseOpen, goHome, answer, accept, geometry, afterEdit, afterStand, refreshScene, advance, back, backTo, goto, saveAs]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useFlow(): FlowApi {
  const v = useContext(Ctx);
  if (!v) throw new Error("useFlow outside FlowProvider");
  return v;
}

export { recentStudies, samePath };
