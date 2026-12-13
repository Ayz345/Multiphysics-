/**
 * The thought cards (PROTOCOL.md "Thought cards"), behind the flow switch
 * (settings.thoughtFlow, ?flow=thought). One screen per card at the place "app/thought/<card>";
 * every card is the same frame (ThoughtScreen) with its own row bodies (cards/<card>.tsx).
 *
 * Add a card body: write cards/<card>.tsx calling registerCard("<card>", { built: true, bodies:
 * { <row kind>: Body }, onAdd }) and import it below. Bodies take { row, ctx } (./cards.ts): draw
 * the row's form with SectionView / FieldControl (./FieldControl.tsx) and call ctx.edit(method,
 * params) for each change; the frame sends `open`, applies the reply, says a refusal on the row.
 */
import type { ScreenDef } from "../types";
// the cards built so far (each registers itself)
import "./cards/system";
import "./cards/effects";
import "./cards/question";
import "./cards/model";
import { ThoughtScreen } from "./ThoughtScreen";
import { THOUGHT_CARDS, type ThoughtCardId } from "./types";

const screenOf = (id: ThoughtCardId) =>
  function ThoughtCardScreen() {
    return <ThoughtScreen cardId={id} />;
  };

export const screens: ScreenDef[] = THOUGHT_CARDS.map((id) => ({ key: `thought:${id}`, match: (cursor: string) => cursor === `app/thought/${id}`, component: screenOf(id) }));
