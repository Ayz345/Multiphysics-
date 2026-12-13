/**
 * Package "matter": A3 materials (A3.matter:<body>, A3.matter list), A4 start state (A4.start_temperature, A4.fixed).
 * Strings: i18n/en/matter.ts and i18n/tr/matter.ts.
 *
 * The A3 cards share one mounted screen (the camera goes from part to part,
 * the card's content slides); so do the two A4 cards (the second question
 * appears in the same card once the first is answered).
 */
import type { ScreenDef } from "../types";
import { A3Screen } from "./A3Screen";
import { A4Screen } from "./A4Screen";

export const screens: ScreenDef[] = [
  { key: "A3", match: (cursor) => cursor === "A3.matter" || cursor.startsWith("A3.matter:"), component: A3Screen },
  { key: "A4", match: (cursor) => cursor === "A4.start_temperature" || cursor === "A4.fixed", component: A4Screen },
];
