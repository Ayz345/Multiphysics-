/**
 * The app's own strings: one table per package and language, merged here.
 * Packages never edit each other's tables, so parallel work merges cleanly.
 *
 *   en/core.ts     shell, Home, A1, shared components, generic card
 *   en/shell.ts    shell strings since (saving, opening a file)
 *   en/start.ts    Home and A1 strings since (examples, runs, recent)
 *   en/system.ts   A2 parts (+ side doors)
 *   en/matter.ts   A3, A4
 *   en/question.ts B1-B7
 *   en/model.ts    "building the model", C0-C4
 *   en/run.ts      D, E, run list, This machine
 *   en/thought.ts  the thought card's shared words (src/ui/thought)
 *   en/thoughtEffects.ts  Card 2 (Effects): its own few words
 *   en/thoughtModel.ts  Card 4, Model's own words (src/screens/thought/cards/model*)
 *   en/assistant.ts  the assistant panel's own words (src/assistant)
 *   en/part.ts     the part screen (src/screens/parts)
 *
 * The service's own sentences (Text with source "app") are in en/service.ts and
 * tr/service.ts and are looked up by `tx` (./text.ts), not by `t`.
 */
import { core } from "./en/core";
import { shell } from "./en/shell";
import { start } from "./en/start";
import { system } from "./en/system";
import { matter } from "./en/matter";
import { question } from "./en/question";
import { model } from "./en/model";
import { run } from "./en/run";
import { explore } from "./en/explore";
import { thought } from "./en/thought";
import { thoughtEffects } from "./en/thoughtEffects";
import { thoughtModel } from "./en/thoughtModel";
import { assistant } from "./en/assistant";
import { part } from "./en/part";
import { coreTr } from "./tr/core";
import { shellTr } from "./tr/shell";
import { startTr } from "./tr/start";
import { systemTr } from "./tr/system";
import { matterTr } from "./tr/matter";
import { questionTr } from "./tr/question";
import { modelTr } from "./tr/model";
import { runTr } from "./tr/run";
import { exploreTr } from "./tr/explore";
import { thoughtTr } from "./tr/thought";
import { thoughtEffectsTr } from "./tr/thoughtEffects";
import { thoughtModelTr } from "./tr/thoughtModel";
import { assistantTr } from "./tr/assistant";
import { partTr } from "./tr/part";
import type { Locale } from "../api/types";

export const en = { ...core, ...shell, ...start, ...system, ...matter, ...question, ...model, ...run, ...explore, ...thought, ...thoughtEffects, ...thoughtModel, ...assistant, ...part };
export type MessageKey = keyof typeof en;

export const tr: Record<MessageKey, string> = { ...coreTr, ...shellTr, ...startTr, ...systemTr, ...matterTr, ...questionTr, ...modelTr, ...runTr, ...exploreTr, ...thoughtTr, ...thoughtEffectsTr, ...thoughtModelTr, ...assistantTr, ...partTr };

export const tables: Record<Locale, Record<MessageKey, string>> = { en, tr };

export function format(template: string, vars?: Record<string, string | number>): string {
  if (!vars) return template;
  let s = template;
  for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v));
  return s;
}
