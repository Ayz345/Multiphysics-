/**
 * A method's level (screening, working, reference) and its cost class (free,
 * seconds, minutes, hours) arrive as the catalogue's ids; on screen they are
 * words in the person's language. An id the table lacks shows as it came.
 */
import type { MessageKey } from "./index";

type T = (k: MessageKey, v?: Record<string, string | number>) => string;
const LEVELS = new Set(["screening", "working", "reference"]);
const COSTS = new Set(["free", "seconds", "minutes", "hours"]);

export function levelWord(id: string | null | undefined, t: T): string {
  return id && LEVELS.has(id) ? t(`level.${id}` as MessageKey) : (id ?? "");
}

export function costWord(id: string | null | undefined, t: T): string {
  return id && COSTS.has(id) ? t(`cost.${id}` as MessageKey) : (id ?? "");
}
