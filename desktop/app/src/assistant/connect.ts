/**
 * The panel against the service (stage B): what Undo, Confirm and Change do, the check-up's findings,
 * and the mock's turn (?api=mock&story=B&assistant=…). The model loop, when it comes, starts a turn
 * with study.snapshot and ends it with study.snapshot_summary (summaryTurn below); Apply of the
 * questions is its (the person's answers go in as the person's own edits), so live it stays with the
 * loop's handler.
 */
import { useCallback, useEffect, useRef } from "react";
import type { Txt } from "../api/types";
import type { ThoughtCardId } from "../screens/thought/types";
import type { FlowApi } from "../app/flow";
import { api } from "../api";
import { setAssistantHandlers } from "./actions";
import { answer, starterParts, starters, turn } from "./turn";
import { answerAsk, asking, sendWords } from "./conversation";
import { tables } from "../i18n";
import { mockApply, mockFixtures, mockTurn, type ServiceQuestion } from "./mock";
import { assistantService, rowName, type CheckupFinding, type SummaryReply } from "./service";
import { dispatch, getAssistant, getClaim, type Finding, type Question, type Turn } from "./state";

type Tx = (t: Txt | null | undefined) => string;

// a row said by its part's name ("part:Hücre A" -> "Hücre A"); a row with no kind ("contacts") has no name to say
const names = (ids: string[]) => ids.filter((id) => id.startsWith("part:")).map(rowName).join(", ");

/** a finding as the panel draws it: its severity, its words, its row and section, its actions */
export function findingOf(f: CheckupFinding, tx: Tx): Finding {
  // Go: the finding's `open` (that row AT that section), else an open as its action, else its row
  const viaOpen = f.open?.params?.open ?? (f.action?.method === "thought.card" ? (f.action.params.open as { row?: string; section?: string | null } | undefined) : undefined);
  const card = (f.open?.params?.card as ThoughtCardId | undefined) ?? f.card;
  const confirm = f.action?.method === "study.confirm" ? f.action.params : undefined;
  // an edit the finding offers (not a confirm, not an open): its button calls it
  const apply = f.action && f.action.method !== "study.confirm" && f.action.method !== "thought.card" ? { method: f.action.method, params: f.action.params } : undefined;
  const row = viaOpen?.row ?? f.row;
  return {
    id: f.id,
    kind: f.severity,
    text: tx(f.text),
    card,
    row,
    section: viaOpen?.section ?? f.section,
    rows: (f.rows?.length ? names(f.rows) : f.row ? names([f.row]) : "") || undefined,
    // a finding with no row (the model's open lines) still goes to its card
    actions: confirm ? ["confirm", "change"] : apply ? ["apply", "go"] : ["go"],
    confirm,
    apply,
    change: f.change ? { card: f.change.card, row: f.change.open.row, section: f.change.open.section ?? null } : viaOpen?.row ? { card, row: viaOpen.row, section: viaOpen.section ?? null } : undefined,
    core: f.core ? tx(f.core) : undefined,
  };
}

/** a question as the panel asks it: assistant.ask's kind, units and choices (closed lists) */
export function questionOf(q: ServiceQuestion, tx: Tx): Question {
  const oneDim = q.kind === "size" && (q.dims?.length ?? 0) === 1;
  const input: Question["input"] =
    (q.kind as string) === "words" ? { kind: "words" } : q.kind === "size" && !oneDim ? { kind: "size", unit: q.unit ?? "cm", units: q.units } : q.kind === "material" ? { kind: "material", options: [] } : { kind: "number", unit: q.unit ?? "", units: q.units };
  return { id: q.id, title: tx(q.prompt), card: q.card, rows: names(q.rows), input, note: q.note ? tx(q.note) : undefined, row: q.rows[0], fields: q.fields };
}

/** the strip and the rail from a turn's summary (study.snapshot_summary) */
export function summaryTurn(s: SummaryReply, base?: Partial<Turn>): Turn {
  const a = (s.line?.args ?? {}) as Record<string, number>;
  return {
    words: "",
    questions: [],
    phrases: [],
    marks: {},
    waiting: 0,
    ...base,
    stage: "applied",
    made: { parts: a.parts ?? 0, effects: a.effects ?? 0, goals: a.goals ?? 0 },
    wrote: s.rail ?? {},
    proposals: s.proposals ?? 0,
    undoId: s.id,
  };
}

/** the check-up's findings from study.checkup; without it, what thought.flow says (findingsFrom "flow") */
export async function loadCheckup(tx: Tx) {
  try {
    const r = await assistantService.checkup();
    if (r) dispatch({ type: "seed", state: { findings: r.findings.map((f) => findingOf(f, tx)), findingsFrom: "store" } });
    else dispatch({ type: "seed", state: { findingsFrom: "flow" } });
  } catch {
    dispatch({ type: "seed", state: { findingsFrom: "flow" } });
  }
}

/**
 * Plug the service in (not on the demo page): Undo (study.restore), Confirm (study.confirm), the mock's
 * Apply, and the mock's turn once a study has started.
 */
export function useServiceSide(on: boolean, study: number, tx: Tx, flow: FlowApi) {
  const txRef = useRef(tx);
  txRef.current = tx;
  const after = useCallback(async () => {
    getClaim()?.reload?.();
    if (getAssistant().open && getAssistant().view === "checkup") await loadCheckup(txRef.current);
    const t = getAssistant().turn;
    if (t?.undoId && t.stage === "applied") {
      const s = await assistantService.summary(t.undoId).catch(() => null);
      if (s) dispatch({ type: "seed", state: { turn: summaryTurn(s, t) } });
    }
  }, []);

  useEffect(() => {
    if (!on) return;
    return setAssistantHandlers({
      undo: () => {
        const id = getAssistant().turn?.undoId;
        if (!id) return;
        void assistantService.restore(id).then((r) => {
          if (!r) return;
          turn.forget();
          dispatch({ type: "seed", state: { turn: null, answers: {}, view: getAssistant().view === "checkup" ? "checkup" : "invite" } });
          getClaim()?.reload?.();
          void flow.refreshScene();
        });
      },
      confirm: (id) => {
        const f = id ? getAssistant().findings.find((x) => x.id === id) : null;
        if (f?.apply) {
          // the finding's own edit, as its action says (b4b0917)
          void api.call(f.apply.method, f.apply.params).catch(() => undefined).then(() => after());
          return;
        }
        const params = f?.confirm ? (f.confirm as { fields?: string[] }) : { all: true };
        void assistantService.confirm(params).then(() => after());
      },
      send: (text) => void sendWords(text),
      correct: (text) => void sendWords(text),
      apply: (answers) => {
        // the model asked: the person's own edits, then person.answer to the helper
        if (asking()) {
          void answerAsk(answers);
          return;
        }
        // live: each answer through the card's own edit, as the person's (stated); the turn's summary then
        if (api.transport.kind !== "mock") {
          const t = getAssistant().turn;
          if (!t || !turn.open) return;
          void answer(t.questions, answers).then(async (left) => {
            if (left.length) return; // unanswered questions stay asked: nothing is guessed for them
            turn.reopen();
            // a starter recipe has no density of its own: asked, never proposed
            if (starters.length) {
              const lang = document.documentElement.lang === "tr" ? "tr" : "en";
              await turn.ask([{ fields: starters.map((p) => `part:${p}/density`), prompt: tables[lang]["assistant.ask.density"].replace("{parts}", starterParts.join(", ")) }]);
            }
            await turn.end();
          });
          return;
        }
        // the mock steps its turn on
        if (mockTurn() !== "asking") return;
        mockApply();
        void assistantService.summary("s1").then((s) => {
          if (s) dispatch({ type: "seed", state: { turn: summaryTurn(s, { words: getAssistant().turn?.words ?? "" }), view: "applied", answers: {} } });
          getClaim()?.reload?.();
        });
      },
      change: (f) => {
        if (!f.change) return;
        getClaim()?.openRow?.(f.change.row, f.change.section ?? null);
      },
    });
  }, [on, flow, after]);

  // the mock's turn (?assistant=soru|acik|kontrol), once per study
  useEffect(() => {
    if (!on || !study) return;
    let dead = false;
    void mockFixtures().then(async (fx) => {
      if (!fx || dead) return;
      if (mockTurn() === "asking") {
        const r = fx.questions.result;
        const qs = r.ask.questions;
        const parts = r.system.card.rows.filter((x) => x.id.startsWith("part:")).length;
        const turn: Turn = { words: "", stage: "asking", questions: qs.map((q) => questionOf(q, txRef.current)), phrases: [], wrote: { system: parts }, waiting: qs.length, proposals: 0, marks: {}, undoId: "s1" };
        dispatch({ type: "seed", state: { turn, view: getAssistant().open ? "asking" : getAssistant().view } });
      } else if (mockTurn() === "applied") {
        const s = await assistantService.summary("s1");
        if (s && !dead) dispatch({ type: "seed", state: { turn: summaryTurn(s), view: getAssistant().open ? "applied" : getAssistant().view } });
      }
      getClaim()?.reload?.();
    });
    return () => {
      dead = true;
    };
  }, [on, study]);
}
