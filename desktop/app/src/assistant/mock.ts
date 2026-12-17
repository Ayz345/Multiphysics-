/**
 * The assistant on the in-memory mock (?api=mock&story=B&assistant=soru|acik|kontrol), answered from the
 * stage-1 contract's fixtures (protocol/fixtures/assistant_B_*.json, read through the dev bridge):
 *
 *   ?assistant=soru     a turn that asked: the System card's rows "size and material wait" with their
 *                       waiting mark, the three questions in the panel, flow.pending.waiting
 *   ?assistant=acik     a turn applied: one mark per row, a source on every field of an open part,
 *   ?assistant=kontrol  flow.pending.confirm 1, the snapshot's summary for the strip and the rail
 *
 *   study.checkup  study.confirm  study.snapshot  study.snapshot_summary  study.restore
 *
 * Apply (the questions) steps soru -> acik, Confirm takes the proposal away, Undo takes the turn back.
 * Without ?assistant the mock serves none of these (as a service that has not got them yet), so the
 * panel's fallbacks are what shows. Nothing here is product data.
 */
import { api } from "../api";
import { ServiceError, type Json, type Txt } from "../api/types";
import { registerMockReplyHook } from "../screens/thought/mock";
import type { Field, Row, RowMarks, ThoughtFlow, ThoughtReply } from "../screens/thought/types";
import type { CheckupReply, SummaryReply } from "./service";

type MockTurn = "none" | "asking" | "applied";

const wanted = (): MockTurn => {
  if (typeof location === "undefined") return "none";
  const a = new URLSearchParams(location.search).get("assistant");
  return a === "soru" ? "asking" : a === "acik" || a === "kontrol" ? "applied" : "none";
};

let turn: MockTurn = "none";
let confirmed = false;

interface Fx {
  questions: { result: { ask: { questions: ServiceQuestion[]; flow_pending: Json }; system: { card: { rows: Row[] }; flow: ThoughtFlow } } };
  applied: { result: { card: { rows: Row[] }; flow: ThoughtFlow } };
  checkup: { result: CheckupReply };
  snapshot: { result: SummaryReply };
}
let fx: Fx | null = null;
let loading: Promise<Fx> | null = null;

/** a question as assistant.ask gives it: its kind, units and choices from the field itself */
export interface ServiceQuestion {
  id: string;
  n: number;
  card: "system" | "effects" | "question" | "model";
  rows: string[];
  field: string;
  prompt: Txt;
  kind: string;
  shape?: string;
  units?: string[];
  unit?: string;
  search?: string;
  fields: string[];
  /** a size asked one dimension at a time (part:X/size.x) */
  dims?: string[] | null;
  search_kind?: string | null;
  section?: string | null;
  note?: Txt;
}

const get = (name: string) => fetch(`/fixtures/${encodeURIComponent(name)}.json`).then((r) => r.json());

/** the fixtures, once (mock only); resolves to null when no turn is asked for */
export async function mockFixtures(): Promise<Fx | null> {
  if (api.transport.kind !== "mock" || !asked) return null;
  loading ??= Promise.all([get("assistant_B_1_questions"), get("assistant_B_2_applied"), get("assistant_B_3_checkup"), get("assistant_B_4_snapshot")]).then(([questions, applied, checkup, snapshot]) => (fx = { questions, applied, checkup, snapshot }));
  return loading;
}

export const mockTurn = () => turn;

/* ---------------------------------------------------------------- the cards, made over */

const noAction = (m: RowMarks): RowMarks => ({ ...m, action: null, proposed: 0, text: null });

const hook = {
  reply(card: string, r: ThoughtReply): ThoughtReply {
    if (!fx || turn === "none" || card !== "system") return r;
    const rows = r.card.rows.map((row) => {
      if (turn === "asking") {
        const q = fx!.questions.result.system.card.rows.find((x) => x.id === row.id);
        return q ? { ...row, line: q.line, status: q.status, marks: q.marks } : row;
      }
      const a = fx!.applied.result.card.rows.find((x) => x.id === row.id);
      if (!a?.marks) return row;
      const marks = confirmed ? noAction(a.marks) : a.marks;
      // an open part: each field's source as the applied card gives Hücre B's (its start temperature proposed)
      const model = fx!.applied.result.card.rows.find((x) => x.form)?.form;
      const form = row.form && model ? { ...row.form, sections: row.form.sections.map((sec) => ({ ...sec, fields: (sec.fields ?? []).map((f) => withSource(f, model.sections.find((s) => s.id === sec.id)?.fields?.find((m) => m.id === f.id), marks)) })) } : row.form;
      // the placement as the service says it (the place section's `place` field) on the part it was placed by
      const placeModel = fx!.applied.result.card.rows.find((x) => x.id === row.id)?.form?.sections.find((s) => s.id === "place");
      const placed = form && placeModel ? { ...form, sections: form.sections.map((sec) => (sec.id === "place" ? { ...sec, fields: placeModel.fields } : sec)) } : form;
      return { ...row, marks, form: placed };
    });
    return { ...r, card: { ...r.card, rows } };
  },
  flow(f: ThoughtFlow): ThoughtFlow {
    if (!fx || turn === "none") return f;
    const pending = turn === "asking" ? (fx.questions.result.ask.flow_pending as unknown as ThoughtFlow["pending"]) : confirmed ? { confirm: 0, confirm_fields: 0, waiting: 0 } : fx.applied.result.flow.pending;
    return { ...f, pending };
  },
};

function withSource(f: Field, model: Field | undefined, marks: RowMarks): Field {
  const s = model?.source;
  if (!s) return f;
  if (s === "proposed") return { ...f, source: confirmed ? "confirmed" : marks.action === "proposed" ? "proposed" : "stated" };
  return { ...f, source: s };
}

/* ---------------------------------------------------------------- the methods */

const notHere = (method: string) => new ServiceError(`The mock does not offer ${method}.`, method, -32601);

export async function mockAnswer(method: string, params: Record<string, unknown>): Promise<unknown> {
  const f = await mockFixtures();
  if (!f) throw notHere(method);
  switch (method) {
    case "study.checkup": {
      const c = structuredClone(f.checkup.result);
      if (confirmed || turn !== "applied") {
        c.findings = c.findings.filter((x) => x.severity !== "confirm");
        c.counts.confirm = 0;
        if (c.run) c.run.proposals = 0;
      }
      return c;
    }
    case "study.confirm":
      confirmed = true;
      return null;
    case "study.snapshot":
      return { id: "s1", label: String(params.label ?? ""), depth: 1, kept: 8 };
    case "study.snapshot_summary": {
      const s = structuredClone(f.snapshot.result);
      if (confirmed) s.proposals = 0;
      return s;
    }
    case "study.restore":
      turn = "none";
      confirmed = false;
      return { restored: "s1", depth: 0 };
    default:
      throw notHere(method);
  }
}

/** the person answered the questions: the mock's turn moves on to "applied" (the loop does this live) */
export function mockApply() {
  if (turn === "asking") turn = "applied";
}

/* ---------------------------------------------------------------- on load: the mock's turn, asked for by the page */

const asked = typeof location !== "undefined" && api.transport.kind === "mock" && wanted() !== "none";
if (asked) {
  turn = wanted();
  registerMockReplyHook(hook);
  void mockFixtures();
}
