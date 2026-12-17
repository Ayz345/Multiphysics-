/**
 * The last ThoughtFlow a thought card read (thought.card / an edit's reply), for the shell's rail and
 * the bar: one value, no polling. The card on screen writes it; PathRail and SentenceBar read it.
 */
import { useSyncExternalStore } from "react";
import type { ThoughtFlow } from "./types";

let now: ThoughtFlow | null = null;
const subs = new Set<() => void>();

export function setThoughtFlow(f: ThoughtFlow | null) {
  if (f === now) return;
  now = f;
  for (const s of subs) s();
}

export function useThoughtFlow(): ThoughtFlow | null {
  return useSyncExternalStore(
    (fn) => {
      subs.add(fn);
      return () => subs.delete(fn);
    },
    () => now,
  );
}
