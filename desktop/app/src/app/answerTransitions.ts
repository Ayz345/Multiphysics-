/**
 * Transition screens around a slow or meaningful flow.answer ("B -> C:
 * the model is being built"). A package registers one; the flow controller
 * runs it around every matching answer, measured, never padded:
 *
 *   registerAnswerTransition({
 *     id: "model.build",
 *     match: (card) => card === "B7.rigor" || card === "C0.resolve",
 *     showAfter: 900,                 // ms; an answer faster than this shows nothing
 *     component: BuildingWires,       // drawn by the shell over the screen while shown
 *     onStart: ({ cardId }) => ...,   // when it becomes visible
 *     onEnd: ({ cardId, ms, shown, ok }) => ...,  // always, with the measured duration
 *   });
 *
 * Under `showAfter` nothing is drawn at all (skip under about a second); past
 * it the component stays exactly as long as the call takes. No artificial wait.
 * Register from a package's index.ts (once, at load); the call returns an
 * unregister function.
 */
import type { ComponentType } from "react";
import type { Json } from "../api/types";

export interface TransitionInfo {
  id: string;
  cardId: string;
  value: Json | undefined;
  /** performance.now() when the answer was sent */
  startedAt: number;
}

export interface TransitionEnd extends TransitionInfo {
  /** the measured duration of the call */
  ms: number;
  /** whether it was shown (it took longer than showAfter) */
  shown: boolean;
  /** the answer was taken (false: refused or failed) */
  ok: boolean;
}

export interface AnswerTransition {
  id: string;
  match(cardId: string, value: Json | undefined): boolean;
  /** ms before it shows; default 900 */
  showAfter?: number;
  /** drawn by the shell (TransitionLayer) over the screen while shown */
  component?: ComponentType<{ info: TransitionInfo }>;
  onStart?(info: TransitionInfo): void;
  onEnd?(info: TransitionEnd): void;
}

const registry: AnswerTransition[] = [];

export function registerAnswerTransition(t: AnswerTransition): () => void {
  const i = registry.findIndex((x) => x.id === t.id);
  if (i >= 0) registry.splice(i, 1);
  registry.push(t);
  return () => {
    const j = registry.indexOf(t);
    if (j >= 0) registry.splice(j, 1);
  };
}

export function transitionFor(cardId: string, value: Json | undefined): AnswerTransition | null {
  for (let i = registry.length - 1; i >= 0; i--) if (registry[i].match(cardId, value)) return registry[i];
  return null;
}

export function transitionById(id: string): AnswerTransition | null {
  return registry.find((t) => t.id === id) ?? null;
}
