/**
 * The run package's two doors out of E1, for the explore/record package:
 *
 *   onExploreRequested(fn)   E1's "Explore" calls fn with the run folder (E2).
 *   onRecordRequested(fn)    E1's "Record" calls fn with the run folder (E3).
 *
 * Until somebody wires them, E1 says quietly that the page arrives next.
 * Both return an unsubscribe function.
 */
export interface RunRef {
  /** the run folder (holds study.json, status.json, saved/) */
  folder: string;
  /** true when the run is not the open study's (opened from Home) */
  detached: boolean;
  /** where Explore opens: on the run's contents (E1's "Open all data") or on its answer */
  start?: "contents" | "answer";
}

type Fn = (r: RunRef) => void;

let explore: Fn | null = null;
let record: Fn | null = null;

export function onExploreRequested(fn: Fn): () => void {
  explore = fn;
  return () => {
    if (explore === fn) explore = null;
  };
}

export function onRecordRequested(fn: Fn): () => void {
  record = fn;
  return () => {
    if (record === fn) record = null;
  };
}

/** true when somebody took the request */
export function requestExplore(r: RunRef): boolean {
  if (!explore) return false;
  explore(r);
  return true;
}

export function requestRecord(r: RunRef): boolean {
  if (!record) return false;
  record(r);
  return true;
}
