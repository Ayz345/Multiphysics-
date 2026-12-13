/**
 * The plumbing of station B's one mounted screen.
 *
 * Every B card is drawn by QuestionScreen; what is on the card is a "face"
 * (B1, the goal B2.*, B2.more, B3 for a goal, B4 ... B7). A face says what
 * Continue, Back and the digit keys do, and what the Detail drawer shows, by
 * calling useFace(...). Only the face that is present (not the one sliding
 * out) is heard, so a leaving face can never take the bottom row back.
 *
 * Picking on the stage goes through claimPick/releasePick: a face that leaves
 * after the next one arrived cannot switch the next one's pick mode off.
 */
import { createContext, useContext, useEffect, useRef, type MutableRefObject, type ReactNode } from "react";
import { useIsPresent } from "motion/react";
import type { HintKind } from "../../app/shell";
import { stage } from "../../stage/Stage";
import type { PickHit, PickMode } from "../../stage/layers";

export type StageView = "witness" | "forward";

/** Which face draws a card: B1, B2 (its four goal cards), B2.more, B3:<goal>, B4, B5, B5.heat_loss, B6, B7. */
export function faceOf(id: string): string {
  if (id === "B2.more") return "B2.more";
  if (id === "B5.heat_loss") return "B5.heat_loss";
  if (id.startsWith("B2.")) return "B2";
  if (id.startsWith("B3.")) return `B3:${id.slice(id.indexOf(":") + 1)}`;
  return id.split(".")[0];
}

/**
 * After a choice is made with a click or with Enter on a focused option, focus
 * goes back to the card, so the next Enter means "continue" (the shell lets a
 * focused control take Enter for itself).
 */
export function focusCard() {
  const el = document.querySelector<HTMLElement>('.q-face[data-present="true"] .q-card');
  if (el && document.activeElement !== el && !(document.activeElement as HTMLElement | null)?.matches?.("input, textarea")) el.focus({ preventScroll: true });
}

/** the id of a face's question heading (the card is labelled by it) */
export function headingId(cardId: string): string {
  return `q-${faceOf(cardId).replace(/[^\w]/g, "-")}`;
}

export interface FaceConfig {
  onContinue(): void;
  onBack?(): void;
  canContinue?: boolean;
  continueLabel?: string;
  hints?: HintKind[];
  onDigit?(n: number): void;
  detail?: ReactNode;
  /** changes when the detail content changes */
  detailKey?: string;
  /** where the camera puts the system while this face is on */
  stage?: StageView;
}

export interface FaceHost {
  register(cfg: MutableRefObject<FaceConfig>, visibleKey: string): void;
  /** a forward answer was taken: fly this short text up into the sentence bar */
  fly(text: string): void;
}

export const FaceCtx = createContext<FaceHost | null>(null);

/** whether the face's glass card itself is present (B2's steps sit in a second AnimatePresence) */
export const CardPresent = createContext(true);

export function usePresent(): boolean {
  const own = useIsPresent();
  const card = useContext(CardPresent);
  return own && card;
}

export function useFace(cfg: FaceConfig) {
  const host = useContext(FaceCtx);
  const present = usePresent();
  const latest = useRef(cfg);
  latest.current = cfg;
  const visible = JSON.stringify([cfg.canContinue, cfg.continueLabel, cfg.hints, cfg.detailKey, cfg.stage]);
  useEffect(() => {
    if (present && host) host.register(latest, visible);
  }, [present, visible, host]);
}

export function useFly() {
  return useContext(FaceCtx)?.fly ?? (() => undefined);
}

/* ------------------------------------------------------------ stage picking with an owner */

let pickOwner: symbol | null = null;

export function claimPick(mode: PickMode, handler: (hit: PickHit | null) => void): symbol {
  const me = Symbol("pick");
  pickOwner = me;
  stage.setPick(mode, handler);
  return me;
}

export function releasePick(me: symbol | null) {
  if (me && pickOwner === me) {
    pickOwner = null;
    stage.setPick("body", null);
  }
}

/** Pick on the stage while `on`; released when it goes off or the face leaves. */
export function useStagePick(on: boolean, mode: PickMode, handler: (hit: PickHit | null) => void) {
  const present = usePresent();
  const latest = useRef(handler);
  latest.current = handler;
  useEffect(() => {
    if (!on || !present) return;
    const me = claimPick(mode, (hit) => latest.current(hit));
    return () => releasePick(me);
  }, [on, present, mode]);
}
