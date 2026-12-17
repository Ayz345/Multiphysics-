/**
 * Package "system": A2 parts and its side doors (layered, turn, repeat; from a
 * file, motion and naming a face are said plainly as not in this version).
 * Strings: i18n/en/system.ts and i18n/tr/system.ts.
 */
import type { ScreenDef } from "../types";
import { A2Screen } from "./A2Parts";

export const screens: ScreenDef[] = [{ key: "A2", match: (cursor) => cursor === "A2.parts", component: A2Screen }];
