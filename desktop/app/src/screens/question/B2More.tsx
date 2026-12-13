/**
 * B2.more "Is there anything else you want to know?" Every goal so far is one
 * readable line, each can be removed (goal.remove); "Yes, add another" opens a
 * new goal's first card, "No, go on" (the default) moves on.
 */
import { useState } from "react";
import { api, type Card, type Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { CardHeader, EmptyState, OptionList, OptionRow } from "../../components";
import { focusCard, headingId, useFace, useFly } from "./face";
import { goalLine, goals, limitPhrase } from "./goals";
import { useQuantities } from "./quantities";

export function B2MoreFace({ card }: { card: Card }) {
  const flow = useFlow();
  const fly = useFly();
  const { t, tx, locale } = useSettings();
  useQuantities();
  const opts = (Array.isArray(card.options) ? card.options : []) as { id: string; label: Txt }[];
  const [choice, setChoice] = useState<string>("done");
  const [confirm, setConfirm] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const gs = goals(flow.flow);

  const submit = async () => {
    if (choice === "add") {
      // stays on this screen: the new goal's first card is the next one shown
      try {
        const r = await flow.geometry(() => api.answer(card.id, "add"));
        if (r.refused) return setRefusal(tx(r.refused.text));
      } catch {
        return;
      }
      flow.goto("B2.quantity:new");
      return;
    }
    fly(tx(opts.find((o) => o.id === "done")?.label));
    const r = await flow.answer(card.id, "done");
    setRefusal(r ? tx(r) : null);
  };

  const remove = async (id: string) => {
    setConfirm(null);
    try {
      const r = await flow.geometry(() => api.call<{ flow: never; removed: string }>("goal.remove", { goal: id }));
      void r;
    } catch (e) {
      setRefusal(e instanceof Error ? e.message : String(e));
    }
  };

  useFace({
    onContinue: () => void submit(),
    hints: ["choose", "back"],
    onDigit: (n) => {
      const o = opts[n - 1];
      if (o) setChoice(o.id);
    },
    onBack: () => (confirm ? setConfirm(null) : flow.back()),
  });

  return (
    <>
      <CardHeader id={headingId(card.id)} prompt={tx(card.prompt)} why={tx(card.why)} size="s" />
      {gs.length ? (
        <ul className="q-goals" aria-label={t("question.goals")}>
          {gs.map((g, i) => {
            const lim = limitPhrase(g, t, locale);
            return (
              <li key={g.id} className="q-goal">
                <span className="q-goal-n num">{i + 1}</span>
                <button type="button" className="q-goal-line" onClick={() => flow.goto(g.cards.quantity.id)} title={t("question.goal.change")}>
                  <span>{g.quantity ? goalLine(g, t, locale) : t("question.goal.unfinished")}</span>
                  {lim ? <span className="q-goal-limit">{lim}</span> : null}
                </button>
                {confirm === g.id ? (
                  <span className="q-goal-confirm" role="group" aria-label={t("question.goal.remove_confirm")}>
                    <button type="button" className="part-act is-danger" onClick={() => void remove(g.id)}>
                      {t("question.goal.remove_yes")}
                    </button>
                    <button type="button" className="part-act" autoFocus onClick={() => setConfirm(null)}>
                      {t("question.goal.remove_no")}
                    </button>
                  </span>
                ) : (
                  <button type="button" className="part-icon" aria-label={t("question.goal.remove", { n: i + 1 })} title={t("question.goal.remove", { n: i + 1 })} onClick={() => setConfirm(g.id)}>
                    <svg width="11" height="11" viewBox="0 0 11 11" stroke="currentColor" strokeWidth="1.15" aria-hidden="true">
                      <path d="M2 2 L9 9 M9 2 L2 9" strokeLinecap="round" />
                    </svg>
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      ) : (
        <EmptyState text={t("question.b2.more.empty")} />
      )}
      <OptionList label={tx(card.prompt)}>
        {opts.map((o, i) => (
          <OptionRow
            key={o.id}
            index={i + 1}
            label={tx(o.label)}
            selected={choice === o.id}
            onSelect={() => {
              setChoice(o.id);
              focusCard();
            }}
          />
        ))}
      </OptionList>
      {refusal ? (
        <p className="refusal" role="alert">
          {refusal}
        </p>
      ) : null}
    </>
  );
}
