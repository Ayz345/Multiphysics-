/**
 * Back inside the model station. The flow's history can hold cards that no
 * longer exist (C0.resolve leaves the flow once the resolver ran; an answered
 * zeros line becomes its own card), and Back then falls through to Home. Here
 * Back goes to the card the history would reach if that is a card of the
 * study; otherwise to the card just before this one in the flow.
 */
import { HOME, type FlowApi } from "../../app/flow";

export function backFrom(flow: FlowApi, cardId: string) {
  const ids = new Set(flow.flow?.cards.map((c) => c.id) ?? []);
  const h = [...flow.history];
  let prev: string | undefined;
  while ((prev = h.pop()) !== undefined) {
    if (prev === HOME) break;
    if (ids.has(prev) && prev !== cardId) break;
  }
  if (prev !== undefined && prev !== HOME) return flow.back();
  const list = flow.flow?.cards.map((c) => c.id) ?? [];
  const i = list.indexOf(cardId);
  if (i > 0) return flow.goto(list[i - 1]);
  return flow.back();
}
