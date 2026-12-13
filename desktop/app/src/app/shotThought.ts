/**
 * The walk of the thought flow, the second plan of `--shot-walk <dir>` and of the dev page's
 * `window.__shotWalk({ thought: true })`: chosen when the flow switch is on (settings.thoughtFlow),
 * or, in the desktop app, when the walk's folder is named thought* (`--shot-walk C:\...\thought_walk`).
 *
 *   Home -> New study -> System (one 10 cm box of 316 stainless steel) -> Effects (heating 100 W)
 *   -> Question (the sentence, a temperature goal with a 250 C limit, one day) -> Model (the card;
 *   its level list opened and closed when the card has one) -> Run -> the Answer,
 *   then the four cards once more in Turkish (each closed, one row open).
 *
 * A frame at every state: each card closed, one row open per card, the model card's level list, the
 * run, the answer. It moves as a person does (the cards' own boxes, pills and keys); it types into a
 * box the way the browser does and presses Enter or Escape on it. It runs on the LIVE service, with
 * every guard of the first walk (shot.tsx walkRoots: no draft and no run in the person's folders), and
 * the language and the flow switch it set for itself are put back at the end, in the app and in
 * storage, so the person's window starts as it did.
 */
import { api } from "../api";
import { requestRun } from "../screens/model/handoff";
import { thoughtCursor, thoughtPlace, type FlowApi, type ThoughtCardPlace } from "./flow";

type Capture = (name: string) => Promise<string>;

export interface ThoughtWalkOptions {
  /** the person's sentence, typed into the question card */
  sentence?: string;
  /** the heating power (W) */
  watts?: number;
  /** the goal's limit (°C) */
  limitC?: number;
  /** the walk sets the window's language for its Turkish pass, and the flow switch on if it was off */
  settings: { locale: "en" | "tr"; thoughtFlow: boolean; set(p: { locale?: "en" | "tr"; thoughtFlow?: boolean }): void };
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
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
const visible = (e: Element) => (e as HTMLElement).offsetParent !== null || e.getClientRects().length > 0;
const $ = <T extends HTMLElement = HTMLElement>(sel: string) => [...document.querySelectorAll<T>(sel)].filter(visible).pop() ?? null;
const $first = <T extends HTMLElement = HTMLElement>(sel: string) => [...document.querySelectorAll<T>(sel)].find(visible) ?? null;
function clickText(sel: string, text: RegExp): boolean {
  const el = [...document.querySelectorAll<HTMLElement>(sel)].filter(visible).find((e) => text.test((e.textContent ?? "").trim()));
  el?.click();
  return !!el;
}
/** a key on the focused element (a row, a box), as the keyboard gives it: the cards' own handlers take it */
function press(k: string, el: Element | Window | null = document.activeElement) {
  (el ?? window).dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true }));
}
/** Enter with nothing in focus: the screen's Continue (the shell's) */
function continueOn() {
  (document.activeElement as HTMLElement | null)?.blur?.();
  window.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
}
/** type into a React-controlled input the way the browser does (value setter + input event) */
function typeInto(el: HTMLInputElement, text: string) {
  const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set;
  el.focus();
  set?.call(el, text);
  el.dispatchEvent(new Event("input", { bubbles: true }));
}
const openRow = () => $first(".tc-item.is-open")?.getAttribute("data-row") ?? null;

export async function thoughtWalk(f: () => FlowApi, capture: Capture, opts: ThoughtWalkOptions): Promise<string[]> {
  const notes: string[] = [];
  let n = 0;
  const shot = async (name: string) => {
    n += 1;
    const file = `${String(n).padStart(2, "0")}_${name}.png`;
    notes.push(`${file} at ${at() || "?"}`);
    await capture(file);
  };
  const settle = (ms = 1500) => sleep(ms);
  const onCard = (card: ThoughtCardPlace, ms = 20000) => until(() => at() === thoughtCursor(card) && !!$(".tc-card .tc-title") && !f().busy, ms);
  const waitOpen = (ms = 10000) => until(() => !!openRow(), ms);
  const waitClosed = (ms = 10000) => until(() => !openRow(), ms);
  const sentence = opts.sentence ?? "How hot does the block get in a day?";
  const watts = opts.watts ?? 100;
  const limitC = opts.limitC ?? 250;

  // the walk's own language and switch, put back at the end (in the app and in storage)
  const was = { locale: opts.settings.locale, thoughtFlow: opts.settings.thoughtFlow };
  const stored = ["mp.settings.v1", "mp.flow.v1"].map((k) => [k, localStorage.getItem(k)] as const);
  if (!was.thoughtFlow || was.locale !== "en") opts.settings.set({ thoughtFlow: true, locale: "en" });
  await sleep(400);
  try {
    /* ---- Home -> New study: the system card (the thought flow has no sentence card) */
    if (at() !== "home") f().goHome();
    await until(() => at() === "home", 5000);
    await settle(800);
    await shot("home");
    press("n", window);
    if (!(await onCard("system"))) throw new Error(`New study did not open the system card (at ${at()})`);
    /* ---- System: a new study opens on its first part (a 10 cm box), open on its shape tiles */
    if (!(await waitOpen())) {
      // a build that opens an empty card: + Part
      if (!clickText(".tc-add .tc-plus", /./)) throw new Error("the system card has no part and no + Part");
      // "+ Part" asks which kind: one shape
      await settle(400);
      clickText('[data-choose="shape"]', /./);
      if (!(await waitOpen())) throw new Error("+ Part did not open the new part");
      notes.push("the new study opened with no part: + Part");
    }
    await settle(1400);
    await shot("system_new");
    await shot("system_part_open");
    const mat = $<HTMLInputElement>('.tc-item.is-open [data-field="material"] input');
    if (mat) {
      typeInto(mat, "316");
      await until(() => !!$(".tc-menu .tc-menu-item"), 6000);
      if (!clickText(".tc-menu .tc-menu-item", /316/)) notes.push("the material list had no 316");
      await until(() => !f().busy, 8000);
      await settle(1500);
      await shot("system_part_material");
    } else notes.push("the open part had no material box");
    press("Escape", $(".tc-item.is-open .tc-open-head") ?? document.activeElement);
    await waitClosed();
    await settle(1000);
    await shot("system_closed");

    /* ---- Effects: heating, its power typed */
    continueOn();
    if (!(await onCard("effects"))) throw new Error(`Continue did not reach the effects card (at ${at()})`);
    await settle(1400);
    await shot("effects_new");
    if (!clickText(".tc-card button", /^(\+\s*)?(Heating|Isıtma)$/)) throw new Error("the effects card has no Heating");
    if (!(await waitOpen())) throw new Error("Heating did not open its row");
    await settle(1200);
    const power = $<HTMLInputElement>('.tc-item.is-open [data-field="power"] input') ?? $<HTMLInputElement>(".tc-item.is-open input");
    if (!power) throw new Error("the heating row has no box for its power");
    typeInto(power, String(watts));
    await sleep(300);
    await shot("effects_heating_open");
    press("Enter", power);
    await until(() => !f().busy, 8000);
    await waitClosed();
    await settle(1200);
    await shot("effects_closed");

    /* ---- Question: the sentence, a goal with its limit, a day */
    continueOn();
    if (!(await onCard("question"))) throw new Error(`Continue did not reach the question card (at ${at()})`);
    await settle(1400);
    await shot("question_new");
    const said = $<HTMLInputElement>('[data-field="sentence"] input');
    if (said) {
      typeInto(said, sentence);
      press("Enter", said);
      await until(() => !f().busy, 8000);
      await settle(800);
    } else notes.push("the question card has no sentence box");
    // the goal the service proposed (a new study's) is the one given its limit; else + Goal
    const proposed = $<HTMLElement>('[data-tc-head^="goal:"]');
    if (proposed) proposed.click();
    else if (!clickText(".tc-add .tc-plus", /./)) throw new Error("the question card has no goal and no + Goal");
    if (!(await waitOpen())) throw new Error("the goal did not open");
    await settle(1200);
    const radios = [...document.querySelectorAll<HTMLElement>('.tc-item.is-open [data-section="limit"] [role="radio"]')].filter(visible);
    radios[1]?.click(); // "must stay under"
    await until(() => !!$('.tc-item.is-open [data-section="limit"] input'), 4000);
    const lim = $<HTMLInputElement>('.tc-item.is-open [data-section="limit"] input');
    if (lim) {
      typeInto(lim, String(limitC));
      await sleep(300);
      await shot("question_goal_open");
      press("Enter", lim);
      await until(() => !f().busy, 8000);
      await waitClosed();
    } else notes.push("the goal's limit had no box");
    await settle(900);
    $<HTMLElement>('[data-tc-head="study"]')?.click();
    if (await waitOpen()) {
      await settle(900);
      const dur = $<HTMLInputElement>('.tc-item.is-open [data-field="duration"] input');
      if (dur) {
        typeInto(dur, "1");
        await sleep(200);
        if (!clickText('.tc-item.is-open [data-field="duration"] [role="radio"]', /^(day|days|gün)$/)) press("Enter", dur);
        await until(() => !f().busy, 8000);
        await settle(1000);
      } else notes.push("the study row has no duration box");
      await shot("question_study_open");
      press("Escape", $(".tc-item.is-open .tc-open-head") ?? document.activeElement);
      await waitClosed();
    } else notes.push("the study row did not open");
    await settle(1000);
    await shot("question_closed");

    /* ---- Model: the card, its level list opened and closed (when the card has one) */
    continueOn();
    if (!(await onCard("model", 60000))) throw new Error(`Continue did not reach the model card (at ${at()})`);
    await settle(2000);
    await shot("model");
    const level = $<HTMLElement>('.tc-card [data-opens="level"]') ?? $<HTMLElement>(".tc-card [data-tc-head]");
    if (level) {
      level.click();
      if (await waitOpen()) {
        await settle(1400);
        if (!$(".tc-item.is-open [data-section='level']")) notes.push("the model card's open row has no level list");
        await shot("model_level_open");
        press("Escape", $(".tc-item.is-open .tc-open-head") ?? document.activeElement);
        await waitClosed();
        await settle(800);
      }
    } else notes.push("the model card has no row to open");

    /* ---- Run: the model card's own Run when it has one, else the run station's door (as C4's Run) */
    const runButton = [...document.querySelectorAll<HTMLElement>(".bottom-row .btn-primary, .tc-card button")].filter(visible).find((b) => /^(Run|Koş)\b/.test((b.textContent ?? "").trim()));
    if (runButton) runButton.click();
    else {
      const contract = await api.call<Record<string, unknown>>("model.contract");
      const fl = f().flow;
      if (!fl || !requestRun({ flow: fl, contract: contract as never })) throw new Error("no run station took the run");
    }
    await until(() => at().startsWith("app/run"), 15000);
    await settle(1200);
    if (/launch/.test(at())) {
      await shot("run_launch");
      const launch = at();
      continueOn();
      await until(() => at() !== launch, 15000);
    }
    await sleep(300);
    await shot("run");
    if (!(await until(() => /answer/.test(at()), 120000, 100))) throw new Error(`the run did not reach the answer (at ${at()})`);
    await settle(2500);
    await shot("answer");

    /* ---- the four cards once more, in Turkish: each closed, one row open */
    opts.settings.set({ locale: "tr" });
    await settle(600);
    for (const card of ["system", "effects", "question", "model"] as const) {
      f().enterPlace(thoughtCursor(card), thoughtPlace(card));
      if (!(await onCard(card, 30000))) {
        notes.push(`tr: the ${card} card did not come`);
        continue;
      }
      await settle(1400);
      await shot(`tr_${card}_closed`);
      const head = card === "model" ? ($<HTMLElement>('.tc-card [data-opens="level"]') ?? $first<HTMLElement>(".tc-card [data-tc-head]")) : $first<HTMLElement>(".tc-card [data-tc-head]");
      if (head) {
        head.click();
        if (await waitOpen()) {
          await settle(1200);
          await shot(`tr_${card}_open`);
          press("Escape", $(".tc-item.is-open .tc-open-head") ?? document.activeElement);
          await waitClosed();
          await settle(600);
        }
      }
    }
    /* ---- a part from a file - the core's own example STEP part, read where it is (never
       copied), added beside the block; the system card's line, its open row and the stage's drawing */
    try {
      const ex = await api.call<{ examples: { path?: string }[] }>("catalog.examples", { scenes: false });
      const beside = (ex.examples ?? []).map((e) => e.path ?? "").find((p) => /bracket_study\.json$/i.test(p));
      if (!beside) notes.push("part file: no bracket example to find its STEP file beside");
      else {
        const step = beside.replace(/bracket_study\.json$/i, "bracket.step");
        const look = await api.call<{ solids: { name: string; size_mm: number[] }[] }>("geometry.part_file_look", { path: step });
        notes.push(`part file: ${look.solids.map((s) => `${s.name} ${s.size_mm.map((v) => v.toFixed(1)).join("x")} mm`).join("; ")}`);
        await api.call("part.add_file", { path: step, position: { x: 20, y: 0, z: 0 }, pos_unit: "cm" });
        f().enterPlace(thoughtCursor("system"), thoughtPlace("system"));
        if (!(await onCard("system", 30000))) notes.push("part file: the system card did not come");
        await settle(3500); // the part's triangles are asked once, then drawn
        await shot("tr_system_part_file");
        const head = $<HTMLElement>('[data-tc-head="part:bracket"]');
        if (head) {
          head.click();
          if (await waitOpen()) {
            await settle(1500);
            if (!$('.tc-item.is-open [data-field="part_file"]')) notes.push("part file: the open row has no part_file field");
            await shot("tr_system_part_file_open");
            press("Escape", $(".tc-item.is-open .tc-open-head") ?? document.activeElement);
            await waitClosed();
          }
        } else notes.push("part file: no row part:bracket on the system card");
      }
    } catch (e) {
      notes.push(`part file: ${(e as Error)?.message ?? String(e)}`);
    }
    /* ---- a part made of others - the mockup's heat sink (a base and five fins spread on it by
       the service's rule), its recipe in the open row and the solid on the stage */
    try {
      const fin = { shape: "box", size: { x: 0.2, y: 6, z: 4 }, unit: "cm", on: { piece: "of", face: "z+" }, spread: { count: 5, along: "x" } };
      const made = await api.call<{ refused?: unknown; card?: { rows?: { id: string }[] } }>("part.add_combined", {
        name: "Sink",
        op: "fuse",
        of: { shape: "box", size: { x: 10, y: 6, z: 0.8 }, unit: "cm" },
        with: [fin],
        position: { x: -20, y: 0, z: 0 },
        pos_unit: "cm",
      });
      if (made?.refused) notes.push(`combined refused: ${JSON.stringify(made.refused).slice(0, 400)}`);
      if (!(made?.card?.rows ?? []).some((r) => r.id === "part:Sink")) notes.push("combined: the reply has no row part:Sink");
      // already on the system card: entering it again reads nothing new, so step to Effects and back
      f().enterPlace(thoughtCursor("effects"), thoughtPlace("effects"));
      await onCard("effects", 30000);
      f().enterPlace(thoughtCursor("system"), thoughtPlace("system"));
      if (!(await onCard("system", 30000))) notes.push("combined: the system card did not come");
      await settle(3500);
      const head = $<HTMLElement>('[data-tc-head="part:Sink"]');
      if (head) {
        head.click();
        if (await waitOpen()) {
          await settle(1500);
          if (!$('.tc-item.is-open .tc-recipe')) notes.push("combined: the open row has no recipe");
          const lines = document.querySelectorAll(".tc-item.is-open .tc-recipe-line").length;
          notes.push(`combined: ${lines} recipe lines`);
          await shot("tr_system_combined_open");
          /* ---- the same part on its own screen - its steps, the solid, a change and back */
          const way = [...document.querySelectorAll<HTMLElement>(".tc-item.is-open .tc-part-screen .tc-link")][0];
          if (!way) notes.push("part screen: the open row has no way to it");
          else {
            way.click();
            const steps = () => [...document.querySelectorAll<HTMLElement>(".ps-step")];
            await until(() => steps().length > 1 && !document.querySelector(".ps[data-building]"), 30000);
            await settle(2500);
            notes.push(`part screen: ${steps().map((x) => x.textContent).join(" · ")}; ${document.querySelector(".ps-state")?.textContent ?? ""}`);
            await shot("tr_part_screen");
            steps()[1]?.click();
            await settle(900);
            await shot("tr_part_screen_step");
            $<HTMLElement>(".ps-back")?.click();
            if (!(await onCard("system", 30000))) notes.push("part screen: it did not come back to the card");
            await settle(1500);
          }
          press("Escape", $(".tc-item.is-open .tc-open-head") ?? document.activeElement);
          await waitClosed();
        }
      } else notes.push("combined: no row part:Sink on the system card");
    } catch (e) {
      notes.push(`combined: ${(e as Error)?.message ?? String(e)}`);
    }
    f().goHome();
    await settle(2000);
    await shot("home_again");
    return notes;
  } finally {
    opts.settings.set({ locale: was.locale, thoughtFlow: was.thoughtFlow });
    await sleep(50);
    for (const [k, v] of stored) {
      if (v === null) localStorage.removeItem(k);
      else localStorage.setItem(k, v);
    }
  }
}
