/**
 * What the panel's buttons do. The model loop (a separate helper process, later) and the service
 * (stage B: study.confirm, the turn's undo) plug in here; until then everything that would need a
 * model is disabled in the panel, and the demo page plugs in its own steps between the mockup states.
 *
 *   send(text)        the person's words to the model             (needs a connected model)
 *   apply(answers)    the questions' answers to the cards         (the loop)
 *   correct(text)     one line of correction / a last touch       (needs a connected model)
 *   undo()            the whole turn taken back                   (stage B: the turn snapshot)
 *   confirm(id|null)  one proposal, or all of the turn's          (stage B: study.confirm)
 *   change(finding)   to the row that holds the proposed value    (default: go)
 *
 * Go (a finding's card row) is the dock's own: it needs the flow and the frame's row opener.
 */
import type { Finding } from "./state";

export interface AssistantHandlers {
  send(text: string): void;
  apply(answers: Record<string, string[]>): void;
  correct(text: string): void;
  undo(): void;
  confirm(id: string | null): void;
  change: ((f: Finding) => void) | null;
  /** Go, in place of the dock's own (the demo page has no flow to move) */
  go: ((f: Finding) => void) | null;
}

const none: AssistantHandlers = {
  send: () => undefined,
  apply: () => undefined,
  correct: () => undefined,
  undo: () => undefined,
  confirm: () => undefined,
  change: null,
  go: null,
};

let handlers: AssistantHandlers = none;

/** plug in (the demo now, the loop and stage B later); returns the way back to the previous ones */
export function setAssistantHandlers(h: Partial<AssistantHandlers>): () => void {
  const was = handlers;
  handlers = { ...none, ...h };
  return () => {
    handlers = was;
  };
}

export function assistantHandlers(): AssistantHandlers {
  return handlers;
}
