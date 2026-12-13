/**
 * The Run and Answer stations' cursors (app-side, flow.enterPlace) and the
 * ways in: C4's Run, Home's rows, D2 -> E1, This machine, and E1's quiet links
 * to the explore package's screens (Explore, Record, Side by side).
 */
import { isThoughtCursor, thoughtCursor, thoughtPlace, type FlowApi } from "../../app/flow";
import { runStore } from "./store";
import type { Opened, Status } from "./types";

export const CURSOR = {
  launch: "app/run/launch",
  live: "app/run/live",
  answer: "app/answer",
  machine: "app/machine",
  explore: "app/explore",
  record: "app/record",
  compare: "app/compare",
} as const;

/** a run from Home (or a dev link): not the open study's, unless it is */
export function openRun(flow: FlowApi, status: Status, opts: { detached?: boolean } = {}) {
  const detached = opts.detached ?? true;
  runStore.reset({ folder: status.folder, status, ask: null });
  const sentence = status.title ?? null;
  if (status.state === "done") flow.enterPlace(CURSOR.answer, { station: "answer", detached, sentence });
  else flow.enterPlace(CURSOR.live, { station: "run", detached, sentence });
}

export function toAnswer(flow: FlowApi, opened: Opened | null, arrival: "live" | null) {
  runStore.set({ opened, arrival });
  flow.enterPlace(CURSOR.answer, { station: "answer", detached: flow.place?.detached ?? true, sentence: flow.place?.sentence ?? null });
}

/** E1's quiet links: the explore package's screens, as places; Back returns to E1 */
export function toBeyond(flow: FlowApi, where: "explore" | "record" | "compare", folder: string, start: "contents" | "answer" | null = null) {
  runStore.set(where === "compare" ? { compare: [folder] } : where === "explore" ? { exploreStart: start } : {});
  flow.enterPlace(CURSOR[where], { station: "answer", detached: flow.place?.detached ?? true, sentence: flow.place?.sentence ?? null });
}

export function toMachine(flow: FlowApi) {
  flow.enterPlace(CURSOR.machine, { station: flow.card?.station ?? flow.place?.station ?? null, detached: !flow.hasStudy });
}

/** the open study is on the thought cards (a thought card has been entered) */
const onThought = (flow: FlowApi) => Object.keys(flow.places).some(isThoughtCursor);

/** the run on screen is the open study's (not a saved run opened from Home) */
export function ownStudy(flow: FlowApi): boolean {
  if (flow.place?.detached || !flow.hasStudy) return false;
  return onThought(flow) || !!flow.flow?.cards.some((c) => c.id === "C4.contract");
}

/** Back from a run screen: to the study's Model card (C4 on the old cards) when the run is the open study's, else Home */
export function backOut(flow: FlowApi) {
  if (!ownStudy(flow)) return flow.goHome();
  if (onThought(flow)) return flow.enterPlace(thoughtCursor("model"), thoughtPlace("model"), { back: true });
  if (flow.history.includes("C4.contract")) flow.backTo((id) => id === "C4.contract");
  else flow.goto("C4.contract");
}
