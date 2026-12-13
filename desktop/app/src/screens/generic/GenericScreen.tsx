/**
 * The generic card: draws any card from its kind alone (cards.schema.json), so
 * every card of the service is usable while its real screen is being built.
 * Packages replace it card by card (screens/<package>/index.ts).
 *
 * Continue: an edited answer goes as flow.answer {value}; an untouched card is
 * accepted as it stands (flow.answer {accept}); a read-only card just moves on.
 */
import { motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import type { Json } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { useBottom, type HintKind } from "../../app/shell";
import { CardHeader, ErrorState, GlassCard } from "../../components";
import { useMotionPresets } from "../../design/motion";
import type { ScreenProps } from "../types";
import { KindBody, isReadOnly } from "./kinds";

export function GenericScreen({ card: given }: ScreenProps) {
  const card = given!;
  const flow = useFlow();
  const { t, tx } = useSettings();
  const m = useMotionPresets();
  const [stored, setDraft] = useState<{ id: string; value: Json; dirty: boolean }>({ id: card.id, value: card.value, dirty: false });
  // a draft belongs to its card: another card starts from its own value
  const draft = stored.id === card.id ? stored : { id: card.id, value: card.value, dirty: false };
  const [refusal, setRefusal] = useState<string | null>(null);
  const cardRef = useRef<HTMLElement>(null);
  const readOnly = isReadOnly(card);

  useEffect(() => {
    setDraft({ id: card.id, value: card.value, dirty: false });
    setRefusal(null);
    cardRef.current?.focus({ preventScroll: true });
  }, [card.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = async () => {
    if (flow.busy) return;
    if (readOnly) return flow.advance();
    const r = draft.dirty ? await flow.answer(card.id, draft.value) : await flow.accept(card.id);
    setRefusal(r ? tx(r) : null);
  };

  const hints: HintKind[] = ["choose", "back"];
  useBottom({ showBack: true, showContinue: true, canContinue: !flow.busy, busy: flow.busy, hints, onContinue: () => void submit(), onBack: () => flow.back() });

  const shownRefusal = refusal ?? (card.refusal ? tx(card.refusal) : null);

  return (
    <div className="generic">
      <motion.div custom={flow.direction} variants={m.card} initial="enter" animate="center" exit="exit" key={card.id}>
        <GlassCard ref={cardRef} tabIndex={-1} width="wide" className="generic-card" aria-labelledby="g-q">
          <div className="generic-meta">
            <span className="generic-kind num">{card.kind}</span>
            {card.answered ? <span className="generic-answered">{t("generic.answered")}</span> : null}
            {readOnly ? <span className="generic-answered">{t("generic.read_only")}</span> : null}
          </div>
          <CardHeader id="g-q" prompt={tx(card.prompt)} why={card.why ? tx(card.why) : null} size="m" />
          <div className="generic-body">
            <KindBody key={card.id} card={card} value={draft.value} onChange={(value) => setDraft({ id: card.id, value, dirty: true })} />
          </div>
          {shownRefusal ? (
            <p className="refusal" role="alert">
              {shownRefusal}
            </p>
          ) : null}
          {flow.error ? (
            <div className="a2-error">
              <ErrorState title={t("state.error.title")} detail={flow.error.message} retryLabel={t("state.retry")} onRetry={flow.error.retry} />
            </div>
          ) : null}
        </GlassCard>
      </motion.div>
    </div>
  );
}
