/**
 * The model package's two doors out, for the packages built after it.
 *
 *   onRunRequested(fn)      C4's Run button calls fn. The run station (D1) wires it;
 *                           until then Run says the run station arrives next and
 *                           starts nothing.
 *   onMachineRequested(fn)  C4's "This machine" link calls fn. Until the run package
 *                           wires its This-machine page, the link opens the Detail
 *                           drawer with machine.engines as the service lists them.
 *
 * Both return an unsubscribe function (call it when the wiring screen unmounts).
 */
import type { Flow } from "../../api";
import type { Contract } from "./shapes";

export interface RunRequest {
  /** the flow as it stood when Run was pressed */
  flow: Flow;
  /** model.contract as the C4 card carried it (can_run.state is "ready") */
  contract: Contract;
}

type Fn<T> = (x: T) => void;

let runHandler: Fn<RunRequest> | null = null;
let machineHandler: Fn<void> | null = null;

export function onRunRequested(fn: Fn<RunRequest>): () => void {
  runHandler = fn;
  return () => {
    if (runHandler === fn) runHandler = null;
  };
}

export function onMachineRequested(fn: Fn<void>): () => void {
  machineHandler = fn;
  return () => {
    if (machineHandler === fn) machineHandler = null;
  };
}

/** true when somebody took the request */
export function requestRun(r: RunRequest): boolean {
  if (!runHandler) return false;
  runHandler(r);
  return true;
}

export function requestMachine(): boolean {
  if (!machineHandler) return false;
  machineHandler();
  return true;
}
