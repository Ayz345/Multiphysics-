/**
 * What the assistant leaves on the cards and the shell: the turn's strip at the top of a card, the
 * rail's counters, one mark on a closed row (only what needs action: waiting, proposed), a field's
 * source in the open row, the count beside Run. All of them read the one store (./state).
 */
import type { ReactNode } from "react";
import { useSettings } from "../app/settings";
import type { MessageKey } from "../i18n";
import { Pill } from "../ui/thought";
import type { ThoughtCardId } from "../screens/thought/types";
import { assistantHandlers } from "./actions";
import { useThoughtFlow } from "../screens/thought/store";
import type { Txt } from "../api/types";
import { useAssistant, useAssistantTurn, type RowMark, type Source } from "./state";

/** the reticle: a lens, not a face (the merged decision took Antigravity's geometric sign) */
export function AssistantIcon({ className = "ya-icon" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 20 20" aria-hidden="true">
      <circle cx="10" cy="10" r="7.4" />
      <circle cx="10" cy="10" r="2.6" />
      <path d="M10 .8v2.6M10 16.6v2.6M.8 10h2.6M16.6 10h2.6" />
    </svg>
  );
}

/** one/other by n (the tables carry both forms; Turkish says them the same) */
export function plural(t: (k: MessageKey, v?: Record<string, string | number>) => string, base: string, n: number): string {
  return t(`${base}.${n === 1 ? "one" : "other"}` as MessageKey, { n });
}

/**
 * The turn's strip at the top of the card ("Drafted from your words. 3 things you did not say were not
 * made up; they wait for your answer. · Undo"). Shown on a card the turn wrote to.
 */
export function TurnStrip({ card, onUndo = () => assistantHandlers().undo(), onConfirm = () => assistantHandlers().confirm(null) }: { card: ThoughtCardId; onUndo?: () => void; onConfirm?: () => void }) {
  const { t } = useSettings();
  const s = useAssistant();
  const tf = useThoughtFlow();
  const turn = s.turn;
  if (!turn || !turn.wrote[card]) return null;
  // the counts the service keeps (thought.flow pending) over the turn's own
  const proposals = tf?.pending ? tf.pending.confirm : turn.proposals;
  const waiting = turn.waiting;
  if (turn.stage === "asking")
    return (
      <div className="ya-strip" role="status">
        <span>
          <b>{t("assistant.strip.asking.a")}</b> {t("assistant.strip.asking.b", { n: waiting })}
        </span>{" "}
        <span className="ya-strip-end">
          <button type="button" className="ya-link" onClick={onUndo}>
            {t("assistant.strip.undo")}
          </button>
        </span>
      </div>
    );
  const made = [
    turn.made?.parts ? plural(t, "assistant.strip.parts", turn.made.parts) : null,
    turn.made?.effects ? plural(t, "assistant.strip.effects", turn.made.effects) : null,
    turn.made?.goals ? plural(t, "assistant.strip.goals", turn.made.goals) : null,
  ].filter(Boolean);
  return (
    <div className="ya-strip" role="status">
      <span>
        <b>{t("assistant.strip.applied.a")}</b> {made.join(", ")}
        {proposals ? (
          <>
            {" · "}
            <b>{plural(t, "assistant.strip.proposals", proposals)}</b> {plural(t, "assistant.strip.awaits", proposals)}
          </>
        ) : null}
      </span>{" "}
      <span className="ya-strip-end">
        {proposals ? (
          <button type="button" className="ya-link" onClick={onConfirm}>
            {plural(t, "assistant.strip.confirm", proposals)}
          </button>
        ) : null}{" "}
        <button type="button" className="ya-link" onClick={onUndo}>
          {t("assistant.strip.undo_turn")}
        </button>
      </span>
    </div>
  );
}

/** the one mark of a closed row: waiting (a diamond) or proposed (dashed); nothing else is marked closed */
export function RowMarkView({ mark }: { mark: RowMark }) {
  const { t } = useSettings();
  const text = mark.text ?? (mark.kind === "waiting" ? t("assistant.mark.waiting") : mark.value ? t("assistant.mark.proposed_value", { v: mark.value }) : t("assistant.mark.proposed"));
  return <span className={`ya-mark is-${mark.kind}`}>{text}</span>;
}

/** the closed row's mark from the turn, if any ("card/row") */
export function useRowMark(card: ThoughtCardId, row: string): RowMark | null {
  const s = useAssistant();
  return s.turn?.marks[`${card}/${row}`] ?? null;
}

/** a closed row's trailing with the assistant's mark first */
export function withRowMark(mark: RowMark | null, trailing: ReactNode): ReactNode {
  if (!mark) return trailing;
  return (
    <>
      <RowMarkView mark={mark} />
      {trailing}
    </>
  );
}

/**
 * A field's source beside it in the open row: proposed and waiting as marks (they ask for action),
 * the others as faint words ("from your answer").
 */
export function SourceMark({ source, value }: { source: Source; value?: string }) {
  const { t } = useSettings();
  if (source === "proposed") return <RowMarkView mark={{ kind: "proposed", value }} />;
  if (source === "waiting") return <RowMarkView mark={{ kind: "waiting" }} />;
  return <span className="ya-source">{t(`assistant.source.${source}`)}</span>;
}

/**
 * A field's source in an open row, from the service (Field.source). The person's own (stated) says
 * nothing. Proposed, waiting and confirmed always show; catalogue, default, estimate and file show
 * while the assistant has a turn in this study, so a study built by hand is not covered in words.
 */
export function FieldSource({ source }: { source: string | undefined }) {
  const turn = useAssistantTurn();
  if (!source || source === "stated") return null;
  if (source !== "proposed" && source !== "waiting" && source !== "confirmed" && !turn) return null;
  if (!["proposed", "waiting", "confirmed", "catalogue", "default", "estimate", "file", "rule"].includes(source)) return null;
  return <SourceMark source={source as Source} />;
}

/** the closed row's one mark from the service (row.marks), else the turn's (the demo) */
export function rowMarkOf(marks: { action: "waiting" | "proposed" | null; text: Txt | null } | undefined, own: RowMark | null, tx: (t: Txt | null | undefined) => string): RowMark | null {
  if (!marks) return own;
  if (!marks.action) return null;
  // the service's words, in both languages (b4b0917: values with their unit, fields by their label)
  if (marks.text) return { kind: marks.action, text: tx(marks.text) };
  // no words sent: the panel's own
  return { kind: marks.action };
}

/** the rail's counter beside a station the assistant wrote to in this turn */
export function RailCount({ station }: { station: string }) {
  const { t } = useSettings();
  const s = useAssistant();
  const n = s.turn?.wrote[station as ThoughtCardId] ?? 0;
  if (!n || s.path === "off") return null;
  return (
    <span className="ya-rail-count" aria-label={t("assistant.rail.count", { n })}>
      {n}
    </span>
  );
}

/** "n awaiting confirmation" beside Run (the Model card); nothing when nothing waits */
export function RunCount({ show }: { show: boolean }) {
  const { t } = useSettings();
  const s = useAssistant();
  const tf = useThoughtFlow();
  const n = tf?.pending ? tf.pending.confirm : s.toConfirm;
  if (!show || !n) return null;
  return (
    <Pill plain className="ya-run-count">
      {t("assistant.run.count", { n })}
    </Pill>
  );
}
