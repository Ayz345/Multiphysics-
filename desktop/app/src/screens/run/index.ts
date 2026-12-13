/**
 * Package "run": D1 launch, D2 live run, E1 answer, This machine, and the
 * places behind E1's quiet links (the explore package's E2 Explore, E3 Record,
 * E4 Side by side). Their cursors are app-side (flow.enterPlace, "app/..."),
 * not service cards: the service's flow ends at C4.
 * Strings: i18n/en/run.ts and i18n/tr/run.ts. Styles: ./run.css.
 *
 * Doors in: <RunDoors/> (mounted by the shell) wires C4's Run and "This
 * machine" (model/handoff), Home's run rows (start/runRows onRunOpened) and the
 * dev links (?run=, ?explore=, ?record=, ?compare=). E1's Explore and Record go
 * through ./handoff.ts (onExploreRequested, onRecordRequested): the doors take
 * them to the places here unless another package registers its own.
 */
import "./run.css";
import type { ScreenDef } from "../types";
import { D1Launch } from "./D1Launch";
import { D2Live } from "./D2Live";
import { E1Answer } from "./E1Answer";
import { MachineScreen } from "./Machine";
import { ComparePlace, ExplorePlace, RecordPlace } from "./Beyond";
import { CURSOR } from "./nav";

export { onExploreRequested, onRecordRequested, type RunRef } from "./handoff";
export { RunDoors } from "./doors";
export { CURSOR as RUN_CURSORS } from "./nav";

export const screens: ScreenDef[] = [
  { key: "D1", match: (cursor) => cursor === CURSOR.launch, component: D1Launch },
  { key: "D2", match: (cursor) => cursor === CURSOR.live, component: D2Live },
  { key: "E1", match: (cursor) => cursor === CURSOR.answer, component: E1Answer },
  { key: "machine", match: (cursor) => cursor === CURSOR.machine, component: MachineScreen },
  { key: "E2", match: (cursor) => cursor === CURSOR.explore, component: ExplorePlace },
  { key: "E3", match: (cursor) => cursor === CURSOR.record, component: RecordPlace },
  { key: "E4", match: (cursor) => cursor === CURSOR.compare, component: ComparePlace },
];
