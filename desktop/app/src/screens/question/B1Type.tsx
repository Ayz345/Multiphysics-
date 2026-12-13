/**
 * B1 "What kind of question is this?" (-> study.type).
 * Five sentence rows, the families; choosing one opens its 2-5 kinds in place.
 * Each kind shows a small drawing of what the study will hand back at the end.
 * A kind the service marks not implemented is faint, with the reason.
 *
 * Keys: 1-5 open a family (and take its default kind), Left/Right move between
 * its kinds, Enter continues.
 */
import { AnimatePresence, motion } from "motion/react";
import { useState, type KeyboardEvent } from "react";
import type { Card, Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { CardHeader, OptionRow } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { AnswerDrawing } from "./drawings";
import { focusCard, headingId, useFace, useFly } from "./face";

interface StudyType {
  id: string;
  label: Txt;
  says: Txt;
  produces: Txt | null;
  note: Txt | null;
  needs: string[];
  clock: boolean;
  runs: string;
  implemented: boolean;
}
interface Family {
  id: string;
  label: Txt;
  default: string;
  types: StudyType[];
}

export function B1Face({ card }: { card: Card }) {
  const flow = useFlow();
  const fly = useFly();
  const { t, tx } = useSettings();
  const m = useMotionPresets();
  const fams = (Array.isArray(card.options) ? card.options : []) as Family[];
  const famOf = (id: string) => fams.find((f) => f.types.some((x) => x.id === id))?.id ?? fams[0]?.id ?? "";
  const [choice, setChoice] = useState<string>(((card.value as string) || (card.default as string) || "transient") as string);
  // closed until a family is chosen, unless the study already says another kind than the default
  const [open, setOpen] = useState<string | null>(() => (choice !== card.default ? famOf(choice) : null));
  const typeOf = (id: string) => fams.flatMap((f) => f.types).find((x) => x.id === id) ?? null;
  const chosen = typeOf(choice);
  const fam = fams.find((f) => f.id === open) ?? null;

  const openFamily = (f: Family) => {
    focusCard();
    setOpen(f.id);
    if (!f.types.some((x) => x.id === choice)) {
      const d = f.types.find((x) => x.id === f.default && x.implemented) ?? f.types.find((x) => x.implemented);
      if (d) setChoice(d.id);
    }
  };
  const pick = (ty: StudyType) => {
    if (!ty.implemented) return;
    setChoice(ty.id);
    focusCard();
  };

  const onKey = (e: KeyboardEvent) => {
    if (!fam || (e.target as HTMLElement).closest("input")) return;
    const ok = fam.types.filter((x) => x.implemented);
    const i = ok.findIndex((x) => x.id === choice);
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      const n = ok[(i + (e.key === "ArrowRight" ? 1 : -1) + ok.length) % ok.length];
      if (n) setChoice(n.id);
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const fi = fams.findIndex((f) => f.id === open);
      const nf = fams[(fi + (e.key === "ArrowDown" ? 1 : -1) + fams.length) % fams.length];
      if (nf) openFamily(nf);
    }
  };

  const submit = () => {
    if (!chosen?.implemented) return;
    fly(tx(chosen.label));
    void flow.answer(card.id, choice);
  };

  useFace({
    onContinue: submit,
    canContinue: !!chosen?.implemented,
    hints: ["choose", "back"],
    onDigit: (n) => {
      const f = fams[n - 1];
      if (f) openFamily(f);
    },
    detailKey: `${open}|${choice}`,
    detail: fam ? <B1Detail fam={fam} /> : null,
  });

  return (
    <div className="q-b1" onKeyDown={onKey}>
      <CardHeader id={headingId(card.id)} prompt={tx(card.prompt)} why={tx(card.why)} size="s" />
      <div className="option-list q-families" role="radiogroup" aria-label={tx(card.prompt)}>
        {fams.map((f, i) => {
          const isOpen = f.id === open;
          const holds = f.types.some((x) => x.id === choice);
          return (
            <div key={f.id} className={`expandable ${isOpen ? "is-open" : ""}`}>
              <OptionRow
                index={i + 1}
                label={tx(f.label)}
                selected={isOpen || (!open && holds)}
                aside={!isOpen && holds && chosen ? <span className="q-fam-chosen">{tx(chosen.label)}</span> : null}
                onSelect={() => openFamily(f)}
              />
              <AnimatePresence initial={false}>
                {isOpen ? (
                  <motion.div
                    className="expandable-body"
                    initial={m.reduce ? { opacity: 0 } : { height: 0, opacity: 0 }}
                    animate={m.reduce ? { opacity: 1 } : { height: "auto", opacity: 1 }}
                    exit={m.reduce ? { opacity: 0 } : { height: 0, opacity: 0 }}
                    transition={m.reduce ? m.react : { type: "spring", stiffness: 420, damping: 40 }}
                  >
                    <div className={`q-kinds q-kinds-${f.types.length}`} role="radiogroup" aria-label={tx(f.label)}>
                      {f.types.map((ty) => {
                        const on = ty.id === choice;
                        const reason = ty.note ? tx(ty.note) : t("question.b1.not_built");
                        return (
                          <button
                            key={ty.id}
                            type="button"
                            role="radio"
                            aria-checked={on}
                            aria-disabled={!ty.implemented || undefined}
                            className={`q-kind ${on ? "is-on" : ""} ${ty.implemented ? "" : "is-off"}`}
                            title={ty.implemented ? tx(ty.says) : reason}
                            onClick={() => pick(ty)}
                          >
                            <span className="q-kind-drawing">
                              <AnswerDrawing type={ty.id} />
                            </span>
                            <span className="q-kind-label">{tx(ty.label)}</span>
                            {!ty.implemented ? <span className="q-kind-reason">{t("question.b1.not_built")}</span> : null}
                          </button>
                        );
                      })}
                    </div>
                    {chosen && f.types.includes(chosen) ? (
                      <p className="q-kind-says">
                        <span>{tx(chosen.says)}</span>
                        {chosen.produces ? (
                          <span className="q-kind-produces">
                            {t("question.b1.you_get")} {tx(chosen.produces)}
                          </span>
                        ) : null}
                      </p>
                    ) : null}
                  </motion.div>
                ) : null}
              </AnimatePresence>
            </div>
          );
        })}
      </div>
      {card.refusal ? (
        <p className="refusal" role="alert">
          {tx(card.refusal)}
        </p>
      ) : null}
    </div>
  );
}

function B1Detail({ fam }: { fam: Family }) {
  const { t, tx } = useSettings();
  return (
    <section className="facts-section q-detail">
      <h3 className="q-detail-title">{tx(fam.label)}</h3>
      <ul className="q-detail-list">
        {fam.types.map((ty) => (
          <li key={ty.id}>
            <p className="q-detail-k">
              {tx(ty.label)} <span className="num q-detail-code">{ty.id}</span>
            </p>
            <p>{tx(ty.says)}</p>
            {ty.produces ? (
              <p>
                {t("question.b1.you_get")} {tx(ty.produces)}
              </p>
            ) : null}
            <p className="num q-detail-code">
              {t("question.b1.detail.runs", { runs: ty.runs })} · {ty.clock ? t("question.b1.detail.clock") : t("question.b1.detail.no_clock")}
              {ty.needs.length ? ` · ${t("question.b1.detail.needs", { needs: ty.needs.join(", ") })}` : ""}
            </p>
            {ty.note ? <p className="q-detail-note">{tx(ty.note)}</p> : null}
            {!ty.implemented ? <p className="q-detail-note">{t("question.b1.not_built")}</p> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}
