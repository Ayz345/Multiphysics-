/**
 * "The current run": the one run the Run and Answer screens are about. A tiny
 * external store (no React context): the doors (C4's Run, Home's rows) set it,
 * D1 / D2 / E1 read it. The run itself lives on disk (its folder); nothing here
 * is the source of truth for its state - D2 reads status.json through
 * run.status every time.
 */
import { useSyncExternalStore } from "react";
import type { Contract } from "../model/shapes";
import type { Opened, Status } from "./types";

export interface FoldBox {
  rect: { left: number; top: number; width: number; height: number };
  title: string;
}

export interface CurrentRun {
  /** the run folder; null before run.start (D1) */
  folder: string | null;
  /** last status read (for screens that mount before their first read) */
  status: Status | null;
  /** C4's contract when Run was pressed (D1 reads its cost) */
  contract: Contract | null;
  /** the person's sentence (A1), when the run is the open study's */
  ask: string | null;
  /** C4's three boxes where they stood when Run was pressed: D1 folds them */
  fold: FoldBox[] | null;
  /** E1 reached from a live D2: the trace draws once, the verdict spreads */
  arrival: "live" | null;
  /** result.open, when D2 read it on the way to E1 */
  opened: Opened | null;
  /** Side by side: the runs chosen (A first; fewer than two: the picker) */
  compare: string[];
  /** where Explore opens (E1's "Open all data": on the run's contents) */
  exploreStart: "contents" | "answer" | null;
}

const empty: CurrentRun = { folder: null, status: null, contract: null, ask: null, fold: null, arrival: null, opened: null, compare: [], exploreStart: null };
let current: CurrentRun = empty;
const subs = new Set<() => void>();

export const runStore = {
  get: () => current,
  set(patch: Partial<CurrentRun>) {
    current = { ...current, ...patch };
    subs.forEach((f) => f());
  },
  reset(patch: Partial<CurrentRun> = {}) {
    current = { ...empty, ...patch };
    subs.forEach((f) => f());
  },
  subscribe(f: () => void) {
    subs.add(f);
    return () => {
      subs.delete(f);
    };
  },
};

export function useCurrentRun(): CurrentRun {
  return useSyncExternalStore(runStore.subscribe, runStore.get);
}
