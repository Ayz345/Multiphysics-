/**
 * Package "explore": what lies behind the Answer page's quiet links.
 *   ExploreScreen({folder})        E2 Explore
 *   RecordScreen({folder})         E3 Record
 *   CompareScreen({folders})       E4 Side by side (fewer than two: it asks for them from run.list)
 * Each takes a run folder (or a saved run folder) and an optional onBack.
 * They are not cards of the flow: the run package mounts them as places
 * (app/explore, app/record, app/compare), from E1's quiet links and, for
 * development, from the query (screens/run/doors.tsx):
 *   ?explore=<run folder>   ?record=<run folder>   ?compare=<a>,<b>   (?compare= alone: the picker)
 *   a folder "simulated:flags" is served from simulated.ts and says so on screen.
 * Strings: i18n/en/explore.ts and i18n/tr/explore.ts.
 */
import type { ScreenDef } from "../types";
import "./explore.css";

export { ExploreScreen } from "./ExploreScreen";
export { RecordScreen } from "./RecordScreen";
export { CompareScreen } from "./CompareScreen";

export const screens: ScreenDef[] = [];
