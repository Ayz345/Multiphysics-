/**
 * Which screen draws which card. Each package exports its own `screens[]`
 * from screens/<package>/index.ts; this file only concatenates them, so
 * packages never edit the same file. Order: start, the five packages, then the
 * generic renderer, which draws any card from its kind alone.
 *
 * To add a screen: write a component taking ScreenProps in your package
 * folder and add `{ key, match, component }` to that folder's index.ts.
 */
import type { Card } from "../api/types";
import { screens as start } from "./start";
import { screens as system } from "./system";
import { screens as matter } from "./matter";
import { screens as question } from "./question";
import { screens as model } from "./model";
import { screens as run } from "./run";
import { screens as explore } from "./explore";
import { screens as thought } from "./thought";
import { screens as parts } from "./parts";
import { GenericScreen } from "./generic/GenericScreen";
import type { ScreenDef } from "./types";

export type { ScreenDef, ScreenProps } from "./types";

export const screens: ScreenDef[] = [...start, ...system, ...matter, ...question, ...model, ...run, ...explore, ...thought, ...parts];

const generic: ScreenDef = { key: "generic", match: () => true, component: GenericScreen };

export function screenFor(cursor: string, card: Card | null): ScreenDef {
  return screens.find((s) => s.match(cursor, card)) ?? generic;
}
