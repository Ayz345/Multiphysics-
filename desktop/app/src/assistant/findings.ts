/**
 * The check-up's model-free findings before study.checkup exists: what thought.flow already says about
 * each card (its `needs` sentence while it is not complete), a block when the study cannot run. No
 * call of its own: it reads the flow the card on screen last read. Stage B replaces it with the
 * service's list (every finding with its row and section).
 */
import type { Txt } from "../api/types";
import type { ThoughtFlow } from "../screens/thought/types";
import type { Finding } from "./state";

export function flowFindings(tf: ThoughtFlow | null, tx: (t: Txt | null | undefined) => string): Finding[] {
  if (!tf) return [];
  const blocked = tf.run ? !tf.run.can_run : false;
  return tf.cards
    .filter((c) => !c.complete && c.needs)
    .map((c) => ({
      id: `flow:${c.id}`,
      kind: blocked ? "blocks" : "attention",
      text: tx(c.needs),
      card: c.id,
      row: null,
      section: null,
      actions: ["go"],
    }));
}
