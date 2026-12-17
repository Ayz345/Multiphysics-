/**
 * A catalogue material's name in the window's language, by its material id. Used wherever a material
 * name is printed: the thought cards' lines, pills and fields (through i18n/text.ts thoughtArg, the
 * `material` + `material_id` args) and the matter screens. A name the table does not hold (a person's
 * own material, a study's named mixture) is said as given.
 */
import type { Locale } from "../api/types";
import { materialNamesTr } from "./tr/materials";
import { substanceNamesTr } from "./tr/substances";

export function materialName(id: string | null | undefined, given: string, locale: Locale): string {
  if (locale !== "tr") return given;
  return (id ? materialNamesTr[id] : undefined) ?? materialNamesTr[given] ?? given;
}

/** a recipe substance's name in the window's language, by its substance id (ca23999) */
export function substanceName(id: string | null | undefined, given: string, locale: Locale): string {
  if (locale !== "tr") return given;
  return (id ? substanceNamesTr[id] : undefined) ?? substanceNamesTr[given] ?? given;
}

/** the substance id a name typed or shown in the window's language stands for (the name itself otherwise) */
export function substanceId(typed: string, locale: Locale): string {
  if (locale !== "tr") return typed;
  const t = typed.trim().toLocaleLowerCase("tr-TR");
  for (const [id, name] of Object.entries(substanceNamesTr)) if (name.toLocaleLowerCase("tr-TR") === t) return id;
  return typed.trim();
}
