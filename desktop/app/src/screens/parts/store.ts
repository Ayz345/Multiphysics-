/**
 * Which part the part screen is about: null is a new one. Set by openPartScreen before its place is
 * entered; the screen itself keeps the steps while it is on (nothing is written to the study before "Finish").
 * from Home ("Design a part") the screen is on its own, in a study saved nowhere: Back goes Home, the part
 * may be written as a file, and "Put in a study" makes the study a draft with the part in it.
 */
import type { FlowApi } from "../../app/flow";

export const PART_CURSOR = "app/part";

let target: string | null = null;
let alone = false;

export function openPartScreen(flow: Pick<FlowApi, "enterPlace">, part: string | null) {
  target = part;
  alone = false;
  flow.enterPlace(PART_CURSOR, { station: "system", detached: false });
}

/** Home's "Design a part": the part screen on its own */
export function openPartAlone(flow: Pick<FlowApi, "newLoose">) {
  target = null;
  alone = true;
  // not detached: the study is there (saved nowhere), so the helper is on as on any part screen
  return flow.newLoose(PART_CURSOR, { station: "system", detached: false });
}

export const partScreenTarget = () => target;
export const partScreenAlone = () => alone;
