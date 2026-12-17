/**
 * What opening a run row on Home does belongs to the run package. It registers
 * here, from its own index.ts:
 *
 *   import { onRunOpened } from "../start/runRows";
 *   onRunOpened((run) => { ...open the live run or its answer... });
 *
 * Until something is registered, Home says one quiet line instead.
 */
import type { RunStatus } from "../../api/types";

type Handler = (run: RunStatus) => void;
let handler: Handler | null = null;

/** Register what a click on a run row does; returns the unregister function. */
export function onRunOpened(fn: Handler): () => void {
  handler = fn;
  return () => {
    if (handler === fn) handler = null;
  };
}

export function runOpener(): Handler | null {
  return handler;
}
