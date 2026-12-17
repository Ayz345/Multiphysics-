/**
 * Station B, "the question" (B1-B7), as one mounted screen.
 *
 * The system stands to the right as a witness (SceneSync's "system-right").
 * One glass card holds one question; going forward it slides up while a small
 * chip of the answer flies into the sentence bar, and the next card rises from
 * below; back is the reverse. The four goal cards
 * (B2.quantity/where/reduce/at) are one card whose content slides. Complete
 * goals settle under the sentence as one readable line each.
 */
import { AnimatePresence, motion, useIsPresent } from "motion/react";
import { forwardRef, useEffect, useMemo, useRef, useState, type MutableRefObject, type ReactNode } from "react";
import type { Card } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { useBottom, useDetail, useDigits, type BottomConfig } from "../../app/shell";
import { ErrorState, GlassCard } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { stage } from "../../stage/Stage";
import type { ScreenProps } from "../types";
import { CardPresent, FaceCtx, faceOf, headingId, type FaceConfig, type FaceHost, type StageView } from "./face";
import { goalIdOf, goalLine, goals, limitPhrase } from "./goals";
import { useQuantities } from "./quantities";
import { B1Face } from "./B1Type";
import { B2Face } from "./B2Goal";
import { B2MoreFace } from "./B2More";
import { B3Face } from "./B3Limit";
import { B4Face } from "./B4Duration";
import { B5Face } from "./B5Loads";
import { B5HeatLossFace } from "./B5HeatLoss";
import { B6Face } from "./B6Have";
import { B7Face } from "./B7Rigor";
import "./question.css";

export function isQuestionCard(id: string): boolean {
  return /^B[1-7]\./.test(id);
}

const WIDTH: Record<string, string> = { B1: "w640", B2: "w520", "B2.more": "w560", B4: "w560", B5: "w640", "B5.heat_loss": "w560", B6: "w600", B7: "w600" };

function FaceBody({ face, card }: { face: string; card: Card }) {
  if (face === "B1") return <B1Face card={card} />;
  if (face === "B2") return <B2Face card={card} />;
  if (face === "B2.more") return <B2MoreFace card={card} />;
  if (face.startsWith("B3:")) return <B3Face card={card} />;
  if (face === "B4") return <B4Face card={card} />;
  if (face === "B5") return <B5Face card={card} />;
  if (face === "B5.heat_loss") return <B5HeatLossFace card={card} />;
  if (face === "B6") return <B6Face card={card} />;
  return <B7Face card={card} />;
}

export function QuestionScreen({ card: given }: ScreenProps) {
  const card = given!;
  const flow = useFlow();
  const { t, locale } = useSettings();
  useQuantities(); // the goal lines read the quantities by their plain labels
  const m = useMotionPresets();
  const present = useIsPresent();
  const face = faceOf(card.id);

  /* ---------------- the present face's configuration ---------------- */
  const cfg = useRef<MutableRefObject<FaceConfig> | null>(null);
  const [, setVisible] = useState("");
  const [flight, setFlight] = useState<{ text: string; from: DOMRect; to: DOMRect; n: number } | null>(null);
  const host = useMemo<FaceHost>(
    () => ({
      register(ref, key) {
        cfg.current = ref;
        setVisible(`${key}|${Math.random()}`);
      },
      fly(text) {
        if (m.reduce || !text) return;
        const from = document.querySelector('.q-face[data-present="true"] .question')?.getBoundingClientRect();
        const to = document.querySelector(".sentence-bar")?.getBoundingClientRect();
        if (from && to) setFlight({ text, from, to, n: Date.now() });
      },
    }),
    [m.reduce],
  );
  const c = cfg.current?.current;

  const bottom: BottomConfig = {
    showBack: true,
    showContinue: true,
    canContinue: !flow.busy && (c?.canContinue ?? true),
    continueLabel: c?.continueLabel,
    busy: flow.busy,
    hints: c?.hints ?? ["choose", "back"],
    onContinue: () => {
      if (!flow.busy) cfg.current?.current.onContinue();
    },
    onBack: () => {
      const f = cfg.current?.current;
      if (f?.onBack) f.onBack();
      else flow.back();
    },
  };
  // a screen sliding out keeps what it had: it never takes the bottom row back
  const frozen = useRef(bottom);
  if (present) frozen.current = bottom;
  useBottom(frozen.current);
  useDigits((n) => cfg.current?.current.onDigit?.(n));
  const detailNode = useRef<ReactNode>(null);
  const detailKey = useRef("");
  if (present) {
    detailNode.current = c?.detail ?? null;
    detailKey.current = `${card.id}|${c?.detailKey ?? ""}`;
  }
  useDetail(detailNode.current, detailKey.current);

  /* ---------------- the camera: witness, or forward when the stage is where the answer is picked ---------------- */
  const view: StageView = c?.stage ?? "witness";
  const lastView = useRef<StageView>("witness");
  useEffect(() => {
    if (!present || view === lastView.current) return;
    lastView.current = view;
    if (view === "forward") {
      stage.setFrameOffset(0.71);
      stage.preset("frame");
    } else stage.preset("system-right");
  }, [view, present]);

  /* ---------------- goals settled under the sentence ---------------- */
  // the goal being built in the card is said there ("So far"), not twice
  const editing = face === "B2" ? goalIdOf(card.id) : null;
  const gs = goals(flow.flow).filter((g) => g.complete && g.id !== editing);
  // on a goal's limit card, its line under the sentence is the one lit: that is what the card is about
  const about = face.startsWith("B3:") ? face.slice(3) : null;
  // the goal lines sit in one row (two when they do not fit), so the card keeps its height
  const top = 64 + (gs.length ? (gs.length > 2 ? 2 : 1) * 30 + 8 : 0);

  return (
    <FaceCtx.Provider value={host}>
      <div className="q">
        <AnimatePresence initial={false}>
          {gs.length ? (
            <motion.ul key="strip" className="q-strip" aria-label={t("question.goals")} {...m.fade}>
              <AnimatePresence initial={false}>
                {gs.slice(0, 4).map((g) => {
                  const lim = limitPhrase(g, t, locale);
                  return (
                    <motion.li key={g.id} className={g.id === about ? "is-current" : undefined} layout={!m.reduce} initial={m.reduce ? { opacity: 0 } : { opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={m.reduce ? m.react : { type: "spring", stiffness: 300, damping: 30 }}>
                      <button type="button" tabIndex={-1} className="q-strip-line" onClick={() => flow.goto(g.cards.quantity.id)} title={t("question.goal.change")}>
                        <span className="q-strip-dot" aria-hidden="true" />
                        <span>{goalLine(g, t, locale)}</span>
                        {lim ? <span className="q-strip-limit">{lim}</span> : null}
                      </button>
                    </motion.li>
                  );
                })}
              </AnimatePresence>
            </motion.ul>
          ) : null}
        </AnimatePresence>

        {/* the B2 face is the sample of the card pattern: its card sits 56 px right of the rail */}
        <div className={`q-wrap ${face === "B2" ? "is-v2" : ""}`} style={{ top }}>
          <AnimatePresence mode="popLayout" custom={flow.direction} initial={false}>
            <FaceShell key={face} face={face} labelledBy={headingId(card.id)} dir={flow.direction}>
              <FaceBody face={face} card={card} />
            </FaceShell>
          </AnimatePresence>
        </div>

        {flight ? (
          <motion.div
            key={flight.n}
            className="q-flight"
            aria-hidden="true"
            initial={{ left: flight.from.left, top: flight.from.top, opacity: 0, scale: 1 }}
            animate={{
              left: [flight.from.left, flight.to.left + flight.to.width / 2 - 60],
              top: [flight.from.top, flight.to.top + flight.to.height / 2 - 14],
              opacity: [0, 1, 0],
              scale: [1, 0.7],
            }}
            transition={{ duration: 0.62, ease: [0.65, 0, 0.35, 1], opacity: { times: [0, 0.2, 1], duration: 0.62 } }}
            onAnimationComplete={() => setFlight(null)}
          >
            {flight.text}
          </motion.div>
        ) : null}
      </div>
    </FaceCtx.Provider>
  );
}

/** The glass card of one face. It parks focus on itself so Enter means "continue". */
const FaceShell = forwardRef<HTMLDivElement, { face: string; labelledBy: string; dir: number; children: ReactNode }>(function FaceShell({ face, labelledBy, dir, children }, outer) {
  const present = useIsPresent();
  const m = useMotionPresets();
  const flow = useFlow();
  const { t } = useSettings();
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    if (present && ref.current && !ref.current.contains(document.activeElement)) ref.current.focus({ preventScroll: true });
  }, [present]);
  return (
    <motion.div ref={outer} className="q-face" data-present={present} data-face={face} custom={dir} variants={m.card} initial="enter" animate="center" exit="exit">
      <GlassCard ref={ref} tabIndex={-1} width="auto" className={`q-card q-${WIDTH[face.split(":")[0]] ?? "w640"} q-face-${face.split(":")[0].replace(".", "-")}`} aria-labelledby={labelledBy}>
        <div className="q-scroll">
          <CardPresent.Provider value={present}>{children}</CardPresent.Provider>
        </div>
        {flow.error && present ? (
          <div className="q-error">
            <ErrorState title={t("state.error.title")} body={t("state.error.body")} detail={flow.error.message} retryLabel={t("state.retry")} onRetry={flow.error.retry} />
          </div>
        ) : null}
      </GlassCard>
    </motion.div>
  );
});
