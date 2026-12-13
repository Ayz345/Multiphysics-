/**
 * Package "model": "The model is being built" (C0.resolve), C1.open:*, C1.zeros,
 * C2.vary, C2.samples, C3.model, C4.contract.
 * Strings: i18n/en/model.ts and i18n/tr/model.ts. Styles: ./model.css.
 *
 * Doors for later packages (./handoff.ts): onRunRequested (C4's Run) and
 * onMachineRequested (C4's "This machine"); playModelTransition(ms, ctx)
 * plays the B -> C transition for a slow call (./transition.tsx).
 */
import "./model.css";
import type { ScreenDef } from "../types";
import { registerAnswerTransition } from "../../app/answerTransitions";
import { BuildingLayer, BuildingScreen, SHOW_AFTER } from "./Building";
import { C1Screen } from "./C1Questions";
import { C2Screen } from "./C2Varies";
import { C3C4Screen } from "./C3C4";

export { onRunRequested, onMachineRequested, type RunRequest } from "./handoff";
/** the "model is being built" transition for a given duration (for the flow controller's transition hook) */
export { playModelTransition, type TransitionContext } from "./transition";

// B -> C: "the model is being built", around the answer that runs the resolver, as long as it
// takes: B7's (the service resolves as soon as the question is complete, and C0 leaves the
// flow) or C0's own (arriving there another way). Under SHOW_AFTER nothing is drawn (a
// transition under about a second is skipped).
registerAnswerTransition({
  id: "model.build",
  match: (card) => card === "B7.rigor" || card === "C0.resolve",
  showAfter: SHOW_AFTER,
  component: BuildingLayer,
});

export const screens: ScreenDef[] = [
  { key: "C0", match: (cursor) => cursor === "C0.resolve", component: BuildingScreen },
  // every C1 card on one mounted screen: questions slide inside it, the counter stays
  { key: "C1", match: (cursor) => cursor.startsWith("C1."), component: C1Screen },
  { key: "C2", match: (cursor) => cursor === "C2.vary" || cursor === "C2.samples", component: C2Screen },
  // C3 and C4 share a screen so C3's stage labels can gather into C4's boxes
  { key: "C34", match: (cursor) => cursor === "C3.model" || cursor === "C4.contract", component: C3C4Screen },
];
