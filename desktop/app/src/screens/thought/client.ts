/**
 * The thought cards' calls (PROTOCOL.md "Thought cards"), through the app's one RPC layer (api.call).
 *
 *   thought.flow()                      the rail and the four cards' heads
 *   thought.card(card, open?)           a card; `open` asks for that one row's form
 *   thought.stand(card)                 where the person stands (fire and forget)
 *   thought.edit(method, params)        part.*, contact.*, effect.*, goal.*, ... : always a ThoughtReply
 *
 * Every read and edit carries `open` ({row, section}), so the reply comes back with the row still
 * open. A refusal of an edit comes back in the reply (`refused`), not as an error. With ?api=mock the
 * calls are answered from protocol/fixtures/thought_*.json (./mock.ts; ?story=A|B|C).
 */
import { api } from "../../api";
import { Refused } from "../../api/types";
import { thoughtMock } from "./mock";
import type { OpenRowRef, ThoughtCardId, ThoughtFlow, ThoughtReply } from "./types";

const mock = () => (api.transport.kind === "mock" ? thoughtMock() : null);

/** the open row as the protocol takes it: null when nothing is open */
const openParam = (open: OpenRowRef | null | undefined) => (open ? { row: open.row, section: open.section ?? null } : undefined);

export const thought = {
  /** the mock answers from fixtures (?api=mock): screens may seed the stage for it */
  get isMock(): boolean {
    return api.transport.kind === "mock";
  },

  flow(): Promise<ThoughtFlow> {
    const m = mock();
    return m ? m.flow() : api.call<ThoughtFlow>("thought.flow");
  },

  card(card: ThoughtCardId, open?: OpenRowRef | null): Promise<ThoughtReply> {
    const m = mock();
    const params = { card, open: openParam(open) };
    return m ? m.card(card, params.open ?? null) : api.call<ThoughtReply>("thought.card", params);
  },

  stand(card: ThoughtCardId): Promise<unknown> {
    const m = mock();
    return m ? m.stand(card) : api.call("thought.stand", { card });
  },

  /**
   * One edit of a card (part.edit, contact.set, effect.set, ...): the card rebuilt. `card` and
   * `open` say which card the reply is about and which row stays open. A Refused thrown by the RPC
   * layer (an addressing error the service still words) is turned into the reply's `refused`.
   */
  async edit(card: ThoughtCardId, method: string, params: Record<string, unknown>, open: OpenRowRef | null): Promise<ThoughtReply> {
    const m = mock();
    const p = { ...params, open: openParam(open) };
    try {
      return m ? await m.edit(card, method, p) : await api.call<ThoughtReply>(method, p);
    } catch (e) {
      if (!(e instanceof Refused)) throw e;
      const now = await this.card(card, open);
      return { ...now, refused: { row: open?.row ?? "", code: e.code ?? "refused", text: e.text } };
    }
  },
};
