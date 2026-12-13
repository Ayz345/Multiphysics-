/**
 * A1 Soru cümlesi. No card: the user types straight onto the stage. Faint
 * examples turn below. On continue the sentence shrinks and flies up to become
 * the sentence bar, which stays from then on.
 */
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { useBottom, useShell } from "../../app/shell";
import { handoff } from "../../app/transitions";
import { ErrorState } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { easeInOut } from "../../design/tokens";
import { useStage } from "../../stage/StageView";
import type { ScreenProps } from "../types";

const MAX_FS = 52;
const MIN_FS = 30;

/** the sentence's size: smaller as it grows longer, and larger on a large window (1280 wide: as before; 1920: 1.35 times) */
function fontSizeFor(text: string) {
  const extra = Math.max(0, text.length - 26);
  const k = typeof window === "undefined" ? 1 : Math.min(1.35, Math.max(1, window.innerWidth / 1280));
  return Math.round(k * Math.max(MIN_FS, MAX_FS - extra * 0.7));
}

export function A1Screen({ card: given }: ScreenProps) {
  const card = given!;
  const flow = useFlow();
  const shell = useShell();
  const { t, tx } = useSettings();
  const m = useMotionPresets();
  const stage = useStage();
  const [text, setText] = useState(typeof card.value === "string" ? card.value : "");
  // read, not consumed, while rendering: StrictMode runs an initializer twice in development, and a
  // flag reset inside it left the second run without the morph (the circle simply vanished)
  const [morph, setMorph] = useState(() => handoff.morphToCaret);
  useEffect(() => {
    handoff.morphToCaret = false;
  }, []);
  const [handed, setHanded] = useState(false);
  const [ex, setEx] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const mirror = useRef<HTMLSpanElement>(null);
  const examples = (card.examples ?? []).map(tx);
  const fs = fontSizeFor(text);

  useEffect(() => {
    stage.setMode("void");
  }, [stage]);

  useEffect(() => {
    if (!morph) input.current?.focus();
  }, [morph]);

  // safety: if the morph is interrupted, never leave the field unfocusable
  useEffect(() => {
    if (!morph) return;
    const id = window.setTimeout(() => setMorph(false), 900);
    return () => window.clearTimeout(id);
  }, [morph]);

  // turning examples, only while the field is empty
  useEffect(() => {
    if (text || examples.length < 2 || m.reduce) return;
    const id = window.setInterval(() => setEx((i) => (i + 1) % examples.length), 3800);
    return () => window.clearInterval(id);
  }, [text, examples.length, m.reduce]);

  // a failed answer gives the text back
  useEffect(() => {
    if (flow.error && handed) {
      shell.endFlight();
      setHanded(false);
    }
  }, [flow.error, handed]); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = async () => {
    if (flow.busy || handed) return;
    const value = text.trim();
    if (value && !m.reduce && mirror.current) {
      shell.startFlight({ text: value, from: mirror.current.getBoundingClientRect(), fontSize: fs });
      setHanded(true);
    }
    const refusal = await flow.answer("A1.sentence", value);
    if (refusal) {
      shell.endFlight();
      setHanded(false);
    }
  };

  useBottom({
    showBack: true,
    showContinue: true,
    canContinue: !flow.busy,
    busy: flow.busy && !handed,
    hints: ["back"],
    onContinue: () => void submit(),
    onBack: () => flow.back(),
  });

  const leave = m.reduce ? { opacity: 0, transition: m.react } : { opacity: 0, y: -12, transition: { duration: 0.24 } };

  return (
    <div className="a1">
      <motion.header className="a1-head" initial={{ opacity: 0, y: m.reduce ? 0 : 6 }} animate={{ opacity: 1, y: 0, transition: { delay: m.reduce ? 0 : 0.28, duration: 0.4 } }} exit={leave}>
        <label htmlFor="a1-input" className="a1-prompt">
          {tx(card.prompt)}
        </label>
        {card.why ? <p className="why a1-why">{tx(card.why)}</p> : null}
        {card.refusal ? <p className="refusal a1-refusal" role="alert">{tx(card.refusal)}</p> : null}
      </motion.header>

      <div className="a1-line">
        <input
          id="a1-input"
          ref={input}
          className="a1-input"
          value={text}
          onChange={(e) => setText(e.target.value)}
          spellCheck={false}
          autoComplete="off"
          maxLength={200}
          aria-describedby="a1-skip"
          style={{ fontSize: fs, color: handed ? "transparent" : undefined, caretColor: handed || morph ? "transparent" : undefined }}
        />
        <span ref={mirror} className="a1-mirror" aria-hidden="true" style={{ fontSize: fs }}>
          {text.trim() || "​"}
        </span>
        {morph ? (
          <motion.span
            layoutId="primary-morph"
            className="caret-morph"
            style={{ borderRadius: 2, height: Math.round(fs * 1.05) }}
            transition={{ layout: { duration: 0.56, ease: easeInOut } }}
            onLayoutAnimationComplete={() => setMorph(false)}
          />
        ) : null}
      </div>

      <motion.div className="a1-examples" initial={{ opacity: 0 }} animate={{ opacity: text ? 0 : 1, transition: { delay: text ? 0 : 0.4, duration: 0.3 } }} exit={leave}>
        {examples.length ? (
          <>
            <span className="a1-example-label">{t("a1.example")}</span>
            <AnimatePresence mode="wait" initial={false}>
              <motion.button
                key={ex}
                type="button"
                className="a1-example"
                tabIndex={text ? -1 : 0}
                onClick={() => {
                  setText(examples[ex]);
                  input.current?.focus();
                }}
                initial={{ opacity: 0, y: m.reduce ? 0 : 6 }}
                animate={{ opacity: 1, y: 0, transition: { duration: 0.35 } }}
                exit={{ opacity: 0, y: m.reduce ? 0 : -6, transition: { duration: 0.25 } }}
              >
                {examples[ex]}
              </motion.button>
            </AnimatePresence>
          </>
        ) : null}
      </motion.div>

      <motion.p id="a1-skip" className="a1-skip" exit={leave}>
        {t("a1.skip")}
      </motion.p>

      {flow.error ? (
        <div className="a1-error glass">
          <ErrorState title={t("state.error.title")} body={t("state.error.body")} detail={flow.error.message} retryLabel={t("state.retry")} onRetry={flow.error.retry} />
        </div>
      ) : null}
    </div>
  );
}
