/**
 * The page side of `multiphysics.exe --shot <png>` and `--shot-walk <dir>`.
 * In the Tauri shell it asks Rust for the plan once; with one, it waits for the
 * first paint (fonts loaded, the stage drawn), then captures its own window
 * (Rust: PrintWindow) - once, or after each step of the walk.
 *
 * The walk goes through the whole flow, start to end, on a tiny study the
 * built-in solvers answer in a second or two (a 10 cm steel box, 10 W for a
 * day: a few seconds of run, no outside engine):
 *   Home -> the sentence typed in Home's field -> A2 a part -> A3 its material
 *   -> A4 -> B1 -> B2 quantity, where, what to see (two forms on), ... -> B3 ...
 *   B7 -> C0 the model being built -> C1.. C4 -> launch -> the run -> the Answer
 *   -> All the data -> Record -> back Home.
 * Its run goes into `runsRoot` (the desktop walk: <dir>/runs beside its frames), set for the
 * session and set back at the end; its study into the drafts folder, which must not be the
 * person's Documents (MULTIPHYSICS_DRAFTS, ?drafts=): the walk refuses to start otherwise.
 * It moves the way a person does (Enter on a card's default, the screens'
 * own buttons), and through the flow controller only where a value must be
 * typed. Frames are also taken in the middle of the station changes (named
 * "..._mid_..."), to see the transitions themselves.
 *
 * The same walk runs in the dev page for a browser screenshot script (not in
 * this repository): there `window.__shotWalk()` runs it and each frame
 * is taken by the script's `window.__shotCapture(name)`.
 *
 * A second plan walks the thought flow (./shotThought.ts): chosen when the flow switch is on, or in
 * the desktop app when the walk's folder is named thought* (`--shot-walk <dir>\thought_walk`). Both
 * plans go through runWalk, so both keep its guards (drafts and runs never in the person's folders,
 * the recent-studies list put back).
 */
import { useEffect, useRef } from "react";
import { api } from "../api";
import { isTauri } from "../api/transport";
import { stage } from "../stage/Stage";
import { useFlow, type FlowApi } from "./flow";
import { useSettings } from "./settings";
import { thoughtWalk, type ThoughtWalkOptions } from "./shotThought";

interface Plan {
  mode: "single" | "walk";
  path: string;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function invoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T> {
  const { invoke } = await import("@tauri-apps/api/core");
  return invoke<T>(cmd, args);
}

async function firstPaint() {
  await document.fonts.ready;
  for (let i = 0; i < 100 && stage.renderCount === 0; i++) await sleep(100);
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  await sleep(1800); // the horizon's arrival drift and the first screen's entrance
}

/* ------------------------------------------------------------------ the walk */

export interface WalkOptions {
  /** the person's sentence, typed into Home's field (in the page's language) */
  sentence?: string;
  /** the limit the answer is judged by (K); null: none */
  limitK?: number | null;
  /** how long the run watches it (h); a day unless said: long enough to see the run itself */
  hours?: number;
  /** the heating power (W) */
  watts?: number;
  /** start with an empty field: Home's Start opens A1, and the sentence is typed there */
  /** kept for older callers: every walk now goes through A1 (Home has no field) */
  viaA1?: boolean;
  /** stop once B7 is shot (no model, no run): the composition pass */
  questionOnly?: boolean;
  /** the runs folder for this walk (for the session only; set back at the end). Without one, the
   *  walk refuses a runs folder inside Documents/Multiphysics: a test never writes there */
  runsRoot?: string;
  /** B5.heat_loss: surroundings the part loses heat to (°C, W/m2/K); none: insulated, the default */
  heatLoss?: { surroundingsC: number; h: number } | null;
  /** walk the thought flow (./shotThought.ts) instead of the question cards */
  thought?: boolean;
  /** the window's settings, for the thought walk (its Turkish pass; the switch on for the walk) */
  settings?: ThoughtWalkOptions["settings"];
}

/** the person's own folders: a walk never leaves anything in them */
// A person's own folder: anything under a user profile that holds Multiphysics. The Documents folder
// need not be called "Documents" (OneDrive\Documentos on the owner's machine: the old pattern looked
// for the word and walks left their drafts there), and since 3da6266 the person's runs live in
// AppData\Local\Multiphysics\runs: a walk writes there no more than into Documents.
const PERSONAL = /[\\/]Users[\\/][^\\/]+[\\/].*Multiphysics/i;
const RECENT_KEY = "mp.recent.v1";

type Settings = { settings: { runs_root: string } };

/** the walk's runs go to opts.runsRoot (or the root must already be outside Documents); returns how to set it back */
async function walkRoots(opts: WalkOptions): Promise<() => Promise<void>> {
  const drafts = await api.transport.draftsDir().catch(() => null);
  if (drafts && PERSONAL.test(drafts)) throw new Error(`the walk would save its study into ${drafts}: set MULTIPHYSICS_DRAFTS (or ?drafts=) to a scratch folder`);
  const before = (await api.call<Settings>("service.settings")).settings.runs_root;
  if (!opts.runsRoot) {
    if (PERSONAL.test(before)) throw new Error(`the walk would run into ${before}: give it a runs folder (runsRoot, or MPSERVICE_RUNS)`);
    return async () => undefined;
  }
  await api.call<Settings>("service.set_settings", { runs_root: opts.runsRoot });
  return async () => {
    await api.call<Settings>("service.set_settings", { runs_root: before }).catch(() => undefined);
  };
}

type Capture = (name: string) => Promise<string>;

/** the card or place on screen (the last mounted screen) */
const at = () => [...document.querySelectorAll("main.screen")].pop()?.getAttribute("data-card") ?? "";

async function until(pred: () => boolean, ms = 15000, step = 100): Promise<boolean> {
  const end = performance.now() + ms;
  while (performance.now() < end) {
    if (pred()) return true;
    await sleep(step);
  }
  return pred();
}

/** Enter, as the keyboard gives it to the shell (nothing focused: the screen's Continue) */
function enter() {
  (document.activeElement as HTMLElement | null)?.blur?.();
  window.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
}

/** a digit or letter, as the keyboard gives it (1-9 choose an option) */
function key(k: string) {
  (document.activeElement as HTMLElement | null)?.blur?.();
  window.dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true }));
}

function escape() {
  (document.activeElement as HTMLElement | null)?.blur?.();
  window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));
}

function click(selector: string, text?: RegExp): boolean {
  const all = [...document.querySelectorAll<HTMLElement>(selector)].filter((e) => e.offsetParent !== null || e.getClientRects().length);
  const el = text ? all.find((e) => text.test(e.textContent ?? "")) : all[all.length - 1];
  if (!el) return false;
  el.click();
  return true;
}

/** type into a React-controlled input the way the browser does (value setter + input event) */
function typeInto(el: HTMLInputElement, text: string) {
  const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set;
  el.focus();
  set?.call(el, text);
  el.dispatchEvent(new Event("input", { bubbles: true }));
}

/** what a card name looks like as a file name: B2.form:g1 -> b2_form */
const slugOf = (cursor: string) =>
  cursor
    .replace(/^app\//, "")
    .replace(/:.*$/, "")
    .replace(/[^a-zA-Z0-9]+/g, "_")
    .toLowerCase();

export async function runWalk(f: () => FlowApi, capture: Capture, opts: WalkOptions = {}): Promise<string[]> {
  const restore = await walkRoots(opts);
  // the walk's study must not stay in the person's list of recent studies
  const recent = localStorage.getItem(RECENT_KEY);
  try {
    if (opts.thought && opts.settings) return await thoughtWalk(f, capture, { settings: opts.settings, sentence: opts.sentence, watts: opts.watts });
    return await walk(f, capture, opts);
  } finally {
    if (recent === null) localStorage.removeItem(RECENT_KEY);
    else localStorage.setItem(RECENT_KEY, recent);
    await restore();
  }
}

async function walk(f: () => FlowApi, capture: Capture, opts: WalkOptions): Promise<string[]> {
  const notes: string[] = [];
  let n = 0;
  const shot = async (name: string) => {
    n += 1;
    const file = `${String(n).padStart(2, "0")}_${name}.png`;
    notes.push(`${file} at ${at() || "?"}`);
    await capture(file);
  };
  /** start an action, take a frame `ms` into it, then let it finish */
  const mid = async (name: string, ms: number, action: () => unknown) => {
    const p = Promise.resolve(action());
    await sleep(ms);
    await shot(name);
    await p;
  };
  const settle = (ms = 1500) => sleep(ms);
  const leave = async (from: string, ms = 12000) => {
    const ok = await until(() => at() !== from, ms);
    if (!ok) throw new Error(`stayed on ${from}`);
  };

  const sentence = opts.sentence ?? "How hot does the block get in a day?";
  const limitK = opts.limitK === undefined ? 523.15 : opts.limitK;
  const hours = opts.hours ?? 24;
  const watts = opts.watts ?? 10;

  /* ---- Home (no field): N starts a study, the white circle becomes A1's caret, the sentence is typed there */
  await shot("home");
  const plus = await until(() => !!document.querySelector(".home-plus"), 5000).then(() => document.querySelector<HTMLButtonElement>(".home-plus"));
  if (!plus) throw new Error("Home's New study is not there");
  await mid("home_to_a1_mid_circle_to_caret", 260, () => key("n"));
  await leave("home");
  await settle(1800);
  await shot("a1_sentence");
  const a1 = document.querySelector<HTMLInputElement>(".a1-input");
  if (!a1) throw new Error("A1 has no field");
  typeInto(a1, sentence);
  await sleep(400);
  await shot("a1_typed");
  enter();
  await leave("A1.sentence");
  await settle(1600);

  /* ---- A2: a part */
  await shot("a2_parts");
  // 1 picks the box: it appears on the stage at once; its name, size and place are asked in turn
  await mid("a2_box_appears_mid", 260, () => key("1"));
  await settle(1400);
  await shot("a2_box_name");
  // Enter takes each step's default (name, size, place) until the list of parts
  const prompt = () => [...document.querySelectorAll(".a2-card h1.question")].pop()?.textContent ?? "";
  for (let i = 0; i < 4 && !document.querySelector(".a2-add"); i++) {
    const before = prompt();
    enter();
    await until(() => prompt() !== before && !f().busy, 4000);
    await settle(900);
    if (i === 0) await shot("a2_box_size");
  }
  await shot("a2_parts_list");
  await mid("a2_to_a3_mid_camera", 420, () => enter());
  await leave("A2.parts");
  await settle(1600);

  /* ---- A3: its material */
  await shot("a3_matter");
  const body = f().scene?.bodies[0]?.name ?? "Body 1";
  const lib = (await api.catalog.materials()).library as { name: string }[] | undefined;
  const steel = lib?.find((m) => /316/.test(m.name))?.name ?? lib?.[0]?.name;
  if (steel) await mid("a3_filling_mid", 300, () => f().answer(`A3.matter:${body}`, { source: "library", name: steel }));
  await until(() => !at().startsWith("A3."), 8000);
  await settle(1600);

  /* ---- A4 */
  await shot("a4_start_temperature");
  await mid("a4_next_mid", 300, () => enter());
  await settle(1400);
  await shot("a4_fixed");
  await mid("a_to_b_mid_system_right", 450, () => enter());
  await leave("A4.fixed");
  await settle(1800);

  /* ---- B: the question, card by card */
  for (let guard = 0; guard < 24; guard++) {
    const cur = at();
    if (!/^B/.test(cur)) break;
    const name = slugOf(cur);
    if (cur === "B1.type") {
      await shot(name);
      await mid("b1_to_b2_mid_card_into_chip", 200, () => enter());
    } else if (cur.startsWith("B2.quantity")) {
      await shot(name);
      await mid("b2_quantity_mid", 200, () => f().answer(cur, "temperature"));
    } else if (cur.startsWith("B2.form")) {
      await shot(`${name}_untouched`);
      click('[data-form="over_time"]');
      await sleep(500);
      await shot(`${name}_two_on`);
      enter();
    } else if (cur.startsWith("B3.limit") && limitK !== null) {
      await shot(`${name}_none`);
      await f().answer(cur, { choice: "yours", sense: "not_above", value: limitK });
      await settle(400);
      // back to it, to see the limit as the card draws it
      f().goto(cur);
      await settle(1400);
      await shot(`${name}_typed`);
      enter();
    } else if (cur === "B4.duration") {
      await shot(name);
      // the duration typed and its unit picked, as a person would
      const field = [...document.querySelectorAll<HTMLInputElement>(".q-face-B4 input")].find((i) => i.offsetParent !== null);
      if (field && hours % 24 === 0) {
        typeInto(field, String(hours / 24));
        click(".q-face-B4 button", /^(day|gün)$/);
        await settle(500);
        await shot(`${name}_typed`);
      } else if (hours !== 1) await f().answer(cur, { value: hours, unit: "h" });
      enter();
    } else if (cur === "B5.loads") {
      await f().answer(cur, [{ load: "ambient_pressure", value: 101325.0 }, { load: "heat_load", value: watts }]);
      await settle(300);
      f().goto(cur);
      await settle(1400);
      await shot(`${name}_heating_on`);
      enter();
    } else if (cur === "B5.heat_loss" && opts.heatLoss) {
      await shot(`${name}_insulated`);
      await f().answer(cur, { choice: "own", surroundings: { value: opts.heatLoss.surroundingsC, unit: "C" }, h: { value: opts.heatLoss.h, unit: "W/m2/K" } });
      await settle(300);
      f().goto(cur);
      await settle(1400);
      await shot(`${name}_own`);
      enter();
    } else if (cur === "B7.rigor") {
      await shot(name);
      // B7's answer runs the resolver; past 700 ms the bar opens and its chips reach the parts (a tiny
      // study answers faster than that and shows nothing, as planned: the evidence script slows it)
      await mid("b_to_c_mid_model_being_built", 1100, () => enter());
    } else {
      await shot(name);
      enter();
    }
    await leave(cur, 20000);
    await settle(cur.startsWith("B7") ? 600 : 1300);
  }

  if (opts.questionOnly) return notes;

  /* ---- C: the model */
  await until(() => !at().startsWith("C0"), 30000);
  await settle(1200);
  for (let guard = 0; guard < 16; guard++) {
    const cur = at();
    if (!/^C/.test(cur) || cur === "C4.contract") break;
    await shot(slugOf(cur));
    if (cur === "C3.model") await mid("c3_to_c4_mid_labels_gather", 380, () => enter());
    else enter();
    await leave(cur, 20000);
    await settle(1400);
  }
  if (at() !== "C4.contract") throw new Error(`the walk did not reach C4 (at ${at()})`);
  await settle(800);
  await shot("c4_contract");

  /* ---- the run */
  // C4's Run is the screen's Continue: Enter runs
  await mid("c_to_d_mid_card_folds", 300, () => enter());
  await until(() => at().startsWith("app/"), 8000);
  await settle(1200);
  if (/launch/.test(at())) {
    await shot("d1_launch");
    const launch = at();
    await mid("d1_to_d2_mid", 300, () => enter());
    await leave(launch, 10000);
  }
  await sleep(250);
  await shot("d2_run");
  await until(() => /answer/.test(at()), 60000, 50);
  await sleep(300);
  await shot("d_to_e_mid_verdict_spreads");
  await settle(1800);
  await shot("e1_answer");

  /* ---- All the data, Record, back */
  if (click("button", /^(Open all data|Bütün veriyi aç|Tüm veriyi aç)/)) {
    await mid("e1_to_all_data_mid", 300, () => leave(at(), 8000));
    await settle(1800);
    await shot("e2_all_data");
    await mid("all_data_back_to_e1_mid", 220, () => escape());
    await until(() => /answer/.test(at()), 6000);
    await settle(1500);
  } else notes.push("E1 had no 'Open all data'");
  if (click(".run-link", /^(Record|Kayıt)/)) {
    await leave(at(), 8000);
    await settle(1800);
    await shot("e3_record");
  } else notes.push("E1 had no Record link");
  f().goHome();
  await settle(2200);
  await shot("home_again");
  return notes;
}

/* ------------------------------------------------------------------ drivers */

declare global {
  interface Window {
    /** dev: run the walk; frames go to window.__shotCapture (the evidence script's) */
    __shotWalk?: (opts?: WalkOptions) => Promise<string[]>;
    __shotCapture?: (name: string) => Promise<string>;
  }
}

export function ShotDriver() {
  const flow = useFlow();
  const ref = useRef(flow);
  ref.current = flow;
  const settings = useSettings();
  const sref = useRef(settings);
  sref.current = settings;
  // the settings as the thought walk reads and sets them (read at each call: the walk changes them)
  const walkSettings: ThoughtWalkOptions["settings"] = {
    get locale() {
      return sref.current.locale;
    },
    get thoughtFlow() {
      return sref.current.thoughtFlow;
    },
    set: (p) => sref.current.set(p),
  };
  const started = useRef(false);

  // the dev page: the evidence script runs the same walk and takes the frames itself
  useEffect(() => {
    if (!import.meta.env.DEV || isTauri()) return;
    window.__shotWalk = (opts?: WalkOptions) =>
      runWalk(
        () => ref.current,
        (name) => window.__shotCapture?.(name) ?? Promise.resolve(name),
        { ...opts, thought: opts?.thought ?? sref.current.thoughtFlow, settings: walkSettings },
      );
    return () => {
      delete window.__shotWalk;
    };
  }, []);

  useEffect(() => {
    if (!isTauri() || started.current) return;
    started.current = true;
    void (async () => {
      let plan: Plan | null = null;
      try {
        plan = await invoke<Plan | null>("shot_plan");
      } catch {
        return;
      }
      if (!plan) return;
      const sep = plan.path.includes("\\") ? "\\" : "/";
      const shotTo = (name: string) => invoke<string>("shot_capture", { path: plan!.mode === "walk" ? `${plan!.path}${sep}${name}` : plan!.path });
      let taken = 0;
      try {
        await firstPaint();
        if (plan.mode === "single") {
          await shotTo("");
          await invoke("shot_done", { ok: true }); // each capture already printed its own line
          return;
        }
        const notes = await runWalk(
          () => ref.current,
          async (name) => {
            taken += 1;
            return shotTo(name);
          },
          // the walk's run goes next to its frames, never into the person's Documents; the thought
          // flow's plan when the switch is on or the walk's folder is named thought*
          { runsRoot: `${plan.path}${sep}runs`, thought: sref.current.thoughtFlow || /[\\/]thought[^\\/]*$/i.test(plan.path), settings: walkSettings },
        );
        // what the walk noticed on its way (a step it could not take), into the log before SHOT OK
        const said = (Array.isArray(notes) ? notes : []).filter((n) => !/\.png at /.test(n)).map((n) => `note: ${n}`);
        await invoke("shot_done", { ok: true, note: said.length ? said.join("\n") : null });
      } catch (e) {
        await invoke("shot_done", { ok: false, note: `failed after ${taken} shot(s): ${e instanceof Error ? e.message : String(e)}` });
      }
    })();
  }, []);

  return null;
}
