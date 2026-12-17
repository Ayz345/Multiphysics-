/** The shell's own screens: Home (no study), the open-file choice, and A1, the sentence. */
import { HOME, OPEN_CHOICE } from "../../app/flow";
import type { ScreenDef } from "../types";
import { HomeScreen } from "./Home";
import { OpenChoiceScreen } from "./OpenChoice";
import { A1Screen } from "./A1Sentence";

export const screens: ScreenDef[] = [
  { key: "home", match: (cursor) => cursor === HOME, component: HomeScreen },
  { key: "open-choice", match: (cursor) => cursor === OPEN_CHOICE, component: OpenChoiceScreen },
  { key: "A1", match: (cursor) => cursor === "A1.sentence", component: A1Screen },
];

export { onRunOpened } from "./runRows";
