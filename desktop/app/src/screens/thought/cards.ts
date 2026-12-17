/**
 * What each thought card adds to the shared frame (ThoughtScreen). A card registers once, from
 * its own file under cards/, imported by ./index.ts:
 *
 *   registerCard("effects", {
 *     built: true,
 *     bodies: { effect: EffectBody },            // the open row's body per Row.kind
 *     onAdd: (entry, ctx) => ctx.edit("effect.add", { kind: entry.kind ?? entry.id }),
 *   });
 *
 * A row kind with no body does not open (its closed line still shows). A card not registered, or
 * registered with built: false, shows the "not built yet" frame from the same screen.
 */
import type { ComponentType, ReactNode } from "react";
import type { Txt } from "../../api/types";
import type { BottomConfig } from "../../app/shell";
import type { MessageKey } from "../../i18n";
import type { RowRename } from "../../ui/thought";
import type { AddEntry, OpenRowRef, Row, RowKind, ThoughtCard, ThoughtCardId, ThoughtFlow, ThoughtReply } from "./types";

export interface CardCtx {
  card: ThoughtCard;
  cardId: ThoughtCardId;
  /** the open row and the part of its form in focus (sent with every read and edit) */
  open: OpenRowRef | null;
  /**
   * one edit (part.edit, contact.set, effect.set, ...): `open` is added, the reply replaces the card,
   * a refusal shows on its row. Resolves to the reply (null when the call failed and was retried).
   */
  edit(method: string, params: Record<string, unknown>, opts?: { open?: OpenRowRef | null }): Promise<ThoughtReply | null>;
  /**
   * a call whose reply is only read, never applied (a dry run: what removing a part would change).
   * Resolves to the reply, or null when the service did not answer it.
   */
  ask(method: string, params: Record<string, unknown>, opts?: { open?: OpenRowRef | null }): Promise<ThoughtReply | null>;
  /** the card's single-row first moment (one row that opens): no "Enter to close", shape tiles */
  firstMoment: boolean;
  /** the last edit's notes (said under the open row until the next edit) */
  notes: Txt[];
  /** close the open row (its edits stay) */
  close(): void;
  /**
   * light these parts on the stage instead of the open row's (a node of the model card's chain strip
   * under focus or the pointer), and name the row it stands for; null gives the stage back to the open row
   */
  light(l: { parts: string[]; row: string | null } | null): void;
  /** what `light` set, or null */
  lit: { parts: string[]; row: string | null } | null;
  /** open a row, focused at one section of its form (an in-place link elsewhere on the card) */
  openRow(row: string, section?: string | null): void;
  /** to another thought card (a step back when it is earlier) */
  go(card: ThoughtCardId): void;
  /**
   * the last edit's refusal when its row is not drawn (an add's "add_effect", "add_phenomenon"): said
   * where the add was made until the next edit (B7); the frame says it under the card's own words unless
   * the card says it itself (`refusalHere`)
   */
  refusedAway: Txt | null;
}

export interface RowBodyProps {
  row: Row;
  ctx: CardCtx;
}

export interface CardDef {
  built: boolean;
  /** the open row's body, by Row.kind */
  bodies?: Partial<Record<RowKind, ComponentType<RowBodyProps>>>;
  /** whether this row opens (default: it has a body); a row with nothing to edit stays one line */
  opens?(row: Row): boolean;
  /** a click on an entry of the add line */
  /** say: the window's words (a new part's name by its shape, "Kutu 1") */
  onAdd?(entry: AddEntry, ctx: CardCtx, say: { t: (key: MessageKey, vars?: Record<string, string | number>) => string }): void;
  /**
   * The card's first moment (the mockup's "ilk"): the first part not described yet. Default: none.
   * `closed`: the rows the person has opened and closed on this visit.
   */
  firstMoment?(card: ThoughtCard, closed: ReadonlySet<string>): boolean;
  /** an edit the card makes on its first read, before anyone touches it (a new study's first part) */
  firstEdit?(reply: ThoughtReply, say: { t: (key: MessageKey, vars?: Record<string, string | number>) => string }): { method: string; params: Record<string, unknown> } | null;
  /** which entries of card.add the add line shows (default: all) */
  addFilter?(entry: AddEntry): boolean;
  /** a row drawn as it is, not as a row that opens (the question's sentence, "+ Goal"), by kind */
  inline?: Partial<Record<RowKind, ComponentType<RowBodyProps>>>;
  /** the card draws ctx.refusedAway itself, beside the control that made it */
  refusalHere?: boolean;
  /** a row that does not open: Enter or a click on it does this (an effect a solver gives: to the Model card) */
  activate?(row: Row, ctx: CardCtx): (() => void) | null;
  /** quiet lines under a row, after the service's own `said` and `note` (a part's overlaps) */
  under?(row: Row, ctx: CardCtx): ReactNode;
  /**
   * the open row's form parts this card leaves out on purpose ("shape.name": the head says the name; a
   * section id for all of it): the development check of undrawn fields does not list them
   */
  onPurpose?(row: Row, ctx: CardCtx): string[];
  /** the closed line drawn by the card (a goal as pills); null: the row's own line and pills */
  closed?(row: Row, ctx: CardCtx): { summary?: ReactNode; trailing?: ReactNode } | null;
  /** the open row's name changed in place (a part's name) */
  rename?(row: Row, ctx: CardCtx): RowRename | null;
  /** args of a closed line said white (<b>): "material" */
  boldArgs?: string[];
  /** the closed row's chevron (default: when it has no pills) */
  chevron?(row: Row): boolean;
  /** a hairline before this row (between the parts and the contacts) */
  dividerBefore?(row: Row, index: number, rows: Row[]): boolean;
  /** at the title's right (the model card's rigour pill) */
  aside?(ctx: CardCtx): ReactNode;
  /** under the rows and the assumptions, before the add line */
  below?(ctx: CardCtx): ReactNode;
  /** the card's own add line in place of the frame's (Effects: a label, faded kinds with their reason) */
  addLine?(ctx: CardCtx): ReactNode;
  /** between the note and the rows (the model card's chain strip) */
  above?(ctx: CardCtx): ReactNode;
  /** the rows drawn, in order (default card.rows; the model card puts its pending questions first) */
  rowsOf?(card: ThoughtCard): Row[];
  /** a class on a row's slot (the model card marks the solver lit on its strip) */
  rowClass?(row: Row, ctx: CardCtx): string | undefined;
  /** the refusal said on a row (default row.refusal; the model card says "does not run here" in its verdict) */
  refusal?(row: Row): Txt | null;
  /** Continue's words, state and action, over the frame's own (the model card's Run) */
  bottom?(
    ctx: CardCtx,
    say: {
      t: (key: MessageKey, vars?: Record<string, string | number>) => string;
      tx: (text: Txt | null | undefined) => string;
      locale: string;
      /** the flow this card's reply carried (opened_as, the rail) */
      flow: ThoughtFlow;
      /** the open study is a copy of a shipped example (the app's own knowledge: the service says "copy") */
      example: boolean;
      /** to another thought card (a step back when it is earlier) */
      go: (card: ThoughtCardId) => void;
    },
  ): Partial<BottomConfig> | null;
  /** the compact rules on a small window (default "question") */
  dense?: "question" | "model";
}

const defs = new Map<ThoughtCardId, CardDef>();

export function registerCard(id: ThoughtCardId, def: CardDef) {
  defs.set(id, def);
}

/**
 * A row to open on arriving at a card (another card's way out: the model card's question "take the rule
 * off the goal" lands on the question card with that goal open). Taken once, by the card's first read.
 */
const arrivals = new Map<ThoughtCardId, OpenRowRef>();
export function arriveOpen(card: ThoughtCardId, open: OpenRowRef) {
  arrivals.set(card, open);
}
export function takeArrival(card: ThoughtCardId): OpenRowRef | null {
  const a = arrivals.get(card) ?? null;
  arrivals.delete(card);
  return a;
}

export function cardDef(id: ThoughtCardId): CardDef {
  return defs.get(id) ?? { built: false };
}
