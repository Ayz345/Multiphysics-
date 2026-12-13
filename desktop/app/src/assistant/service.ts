/**
 * The service's side of the assistant (PROTOCOL.md "Assistant", stage-1 contract): the model-free
 * check-up, confirming proposals, the turn's snapshot and its undo. No model here, and the service has
 * none either. With ?api=mock the answers come from protocol/fixtures/assistant_*.json (./mock); live,
 * a method the service does not serve yet (JSON-RPC -32601) is remembered as "not there" and the panel
 * falls back (the check-up to what thought.flow says) instead of failing.
 *
 *   checkup()               study.checkup            {findings, counts, line, verdict, run}
 *   confirm(params)         study.confirm            {fields?} | {all: true}, card?, open?  -> ThoughtReply
 *   snapshot(label)         study.snapshot           {id, label, depth, kept}
 *   summary(id)             study.snapshot_summary   {id, cards, proposals, line, rail}
 *   restore(id)             study.restore            {restored, flow, depth}
 */
import { useSyncExternalStore } from "react";
import { api } from "../api";
import { ServiceError, type Json, type Txt } from "../api/types";
import type { OpenRowRef, ThoughtCardId, ThoughtReply } from "../screens/thought/types";
import { mockAnswer } from "./mock";

export interface CheckupFinding {
  id: string;
  severity: "blocks" | "confirm" | "attention";
  card: ThoughtCardId;
  row: string | null;
  rows?: string[];
  section: string | null;
  field?: string;
  text: Txt;
  core?: Txt;
  action?: { method: string; params: Record<string, Json> } | null;
  /** where Go goes: thought.card {card, open: {row, section}} (b4b0917) */
  open?: { method: string; params: { card: ThoughtCardId; open: OpenRowRef } } | null;
  change?: { card: ThoughtCardId; open: OpenRowRef };
}

export interface CheckupReply {
  findings: CheckupFinding[];
  counts: { blocks: number; confirm: number; attention: number };
  line: Txt;
  verdict?: Json;
  run?: { proposals: number };
}

export interface SnapshotReply {
  id: string;
  label?: string;
  depth: number;
  kept: number;
}

export interface SummaryReply {
  id: string;
  since?: string;
  cards: Partial<Record<ThoughtCardId, { added: string[]; changed: string[]; removed: string[]; count: number }>>;
  proposals: number;
  line: Txt;
  rail: Partial<Record<ThoughtCardId, number>>;
}

export interface RestoreReply {
  restored: string;
  depth: number;
}

/* ---------------------------------------------------------------- what the service does not serve yet */

const missing = new Set<string>();
const subs = new Set<() => void>();
let missingNow: string[] = [];

function markMissing(method: string) {
  if (missing.has(method)) return;
  missing.add(method);
  missingNow = [...missing];
  for (const fn of subs) fn();
}

/** the assistant's methods the service answered "method not found" to, in this session */
export function useMissing(): string[] {
  return useSyncExternalStore(
    (fn) => {
      subs.add(fn);
      return () => {
        subs.delete(fn);
      };
    },
    () => missingNow,
  );
}

/** null: the method is not there yet (it is remembered; the caller falls back) */
async function call<T>(method: string, params?: Record<string, unknown>): Promise<T | null> {
  if (missing.has(method)) return null;
  try {
    if (api.transport.kind === "mock") return (await mockAnswer(method, params ?? {})) as T;
    return await api.call<T>(method, params);
  } catch (e) {
    if (e instanceof ServiceError && e.code === -32601) {
      markMissing(method);
      return null;
    }
    throw e;
  }
}

export const assistantService = {
  checkup: () => call<CheckupReply>("study.checkup", {}),
  confirm: (params: { fields?: string[]; all?: boolean; card?: ThoughtCardId; open?: OpenRowRef | null }) => call<ThoughtReply>("study.confirm", params),
  snapshot: (label: string) => call<SnapshotReply>("study.snapshot", { label }),
  summary: (id: string) => call<SummaryReply>("study.snapshot_summary", { id }),
  restore: (id: string) => call<RestoreReply>("study.restore", { id }),
};

/** "part:Hücre A" -> "Hücre A"; a row id without a kind is said as it is */
export const rowName = (id: string) => id.replace(/^[a-z_]+:/, "");
