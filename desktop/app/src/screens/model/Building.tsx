/**
 * Station B -> C: "the model is being built".
 * The C0.resolve action card. Arriving forward, the resolver starts at once
 * (flow.answer C0.resolve true). The transition is the call's real duration:
 * nothing is drawn for the first SHOW_AFTER ms, so a resolve under about a
 * second shows nothing at all; past that the sentence bar opens, its chips
 * connect to each other and reach the parts on the stage with thin lines, and
 * the lines light one by one while the resolver runs. When it returns, the
 * flow moves on and the lines fade with the screen. No artificial wait.
 *
 * Arriving any other way (back, or after an error), the card waits for Enter.
 *
 * The drawing itself is the flow controller's answer transition "model.build"
 * (registered in ./index.ts, drawn by the shell's TransitionLayer around the
 * C0.resolve answer, measured): this screen only shows its card when it waits
 * for Enter, fails, or (reduce motion) while the resolver works.
 */
import { motion, useIsPresent } from "motion/react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { STATIONS, type Card, type Flow, type Scene, type Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { useBottom, useShell } from "../../app/shell";
import { CardHeader, ErrorState, GlassCard, LoadingState } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { partPoints } from "./stageMarks";
import type { TransitionInfo } from "../../app/answerTransitions";
import type { ScreenProps } from "../types";

/** below this the transition never shows (under about a second it is skipped) */
export const SHOW_AFTER = 700;
/** one more line lights every LIGHT_EVERY ms while the resolver runs */
const LIGHT_EVERY = 240;

interface Wire {
  id: string;
  d: string;
}

export function BuildingScreen({ card }: ScreenProps) {
  const flow = useFlow();
  const shell = useShell();
  const { t, tx } = useSettings();
  const m = useMotionPresets();
  const auto = useRef(flow.direction === 1);
  const [phase, setPhase] = useState<"idle" | "waiting">(auto.current ? "waiting" : "idle");
  const [refusal, setRefusal] = useState<Txt | null>(null);
  const started = useRef(false);
  /** the resolver answered: nothing in this (now leaving) screen changes any more */
  const settled = useRef(false);

  const run = useCallback(async () => {
    if (flow.busy) return;
    settled.current = false;
    setRefusal(null);
    setPhase("waiting");
    const r = await flow.answer(card!.id, true);
    settled.current = true;
    shell.setBarOpen(false);
    // on success the cursor has moved on and this screen is leaving: its tree must not
    // change while it leaves (a motion element mounted mid-exit holds the exit open)
    if (r) {
      setRefusal(r);
      setPhase("idle");
    }
  }, [flow, card, shell]);

  // a failed call leaves the cursor here: back to the card, with the error
  useEffect(() => {
    if (flow.error && phase !== "idle") setPhase("idle");
  }, [flow.error]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (auto.current && !started.current) {
      started.current = true;
      void run();
    }
  }, [run]);

  // past SHOW_AFTER the answer transition is visible (the shell draws it: BuildingLayer)
  const showing = phase === "waiting" && !settled.current && flow.transition?.id === "model.build" && flow.transition.shown;
  useEffect(() => () => shell.setBarOpen(false), []); // eslint-disable-line react-hooks/exhaustive-deps

  useBottom({
    showBack: true,
    showContinue: phase === "idle",
    canContinue: !flow.busy,
    busy: flow.busy,
    continueLabel: t("model.build.go"),
    hints: ["back"],
    onContinue: () => void run(),
    onBack: () => flow.back(),
  });

  const showCard = phase === "idle" || (showing && m.reduce);

  return (
    <div className="mdl mdl-build" data-phase={showing ? "showing" : phase}>
      {showCard ? (
        <motion.div className="mdl-col" {...m.fade}>
          <GlassCard width="narrow" className="mdl-card">
            <CardHeader prompt={tx(card!.prompt)} why={tx(card!.why)} size="s" />
            {showing ? (
              <div className="mdl-gap">
                <LoadingState label={t("model.build.working")} />
              </div>
            ) : null}
            {refusal ? (
              <p className="refusal" role="alert">
                {tx(refusal)}
              </p>
            ) : null}
            {flow.error ? (
              <div className="mdl-gap">
                <ErrorState title={t("state.error.title")} body={t("model.build.error")} detail={flow.error.message} retryLabel={t("state.retry")} onRetry={() => void run()} />
              </div>
            ) : null}
            {phase === "idle" && !flow.error ? (
              <p className="mdl-quiet">{t("model.build.manual")}</p>
            ) : null}
          </GlassCard>
        </motion.div>
      ) : null}
    </div>
  );
}

/**
 * B -> C, drawn by the shell around a C0.resolve answer slower than SHOW_AFTER
 * (answer transition "model.build", ./index.ts): the sentence bar opens, its
 * chips join and reach the parts, and a quiet line says what is happening.
 * It stays exactly as long as the resolver works. Reduce motion: the quiet line
 * alone (around C0's own answer the C0 card shows its loading line instead).
 */
export function BuildingLayer({ info }: { info: TransitionInfo }) {
  const flow = useFlow();
  const shell = useShell();
  const { t } = useSettings();
  const m = useMotionPresets();
  useEffect(() => {
    if (m.reduce) return;
    shell.setBarOpen(true);
    return () => shell.setBarOpen(false);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  // reduce motion: no lines, only the quiet line (C0's own card says it when the answer is C0's)
  if (m.reduce)
    return info.cardId === "C0.resolve" ? null : (
      <p className="mdl-build-line text-scrim" role="status" aria-live="polite">
        {t("model.build.working")}
      </p>
    );
  return (
    <>
      <Wires flow={flow.flow} scene={flow.scene} />
      <p className="mdl-build-line text-scrim" role="status" aria-live="polite">
        {t("model.build.working")}
      </p>
    </>
  );
}

/**
 * The chips of the opened sentence bar, joined in reading order, each reaching
 * the parts it is about. A wire lights every LIGHT_EVERY ms; the last one stays
 * dark until the resolver answers (the screen then leaves).
 */
export function Wires({ flow, scene }: { flow: Flow | null; scene: Scene | null }) {
  // inside a leaving transition layer the lines fade with it (they are drawn in a portal)
  const present = useIsPresent();
  const [wires, setWires] = useState<Wire[]>([]);
  const [lit, setLit] = useState(0);

  const measure = useCallback(() => {
    const chips = [...document.querySelectorAll<HTMLElement>(".bar-panel .chip-answer")];
    const pts = partPoints(scene);
    const out: Wire[] = [];
    const cards = flow?.cards ?? [];
    // the bar lists its chips grouped by station, in station order (shell/SentenceBar)
    const stationOf = (id: string) => cards.find((c) => c.id === id)?.station ?? "system";
    const raw = (flow?.sentence ?? []).filter((c) => c.card !== "A1.sentence");
    const sentence = STATIONS.flatMap((st) => raw.filter((c) => stationOf(c.card) === st));
    const bar = document.querySelector<HTMLElement>(".sentence-bar")?.getBoundingClientRect();
    let prev: { x: number; y: number } | null = null;
    chips.forEach((el, i) => {
      const r = el.getBoundingClientRect();
      const from = { x: r.left + r.width / 2, y: r.bottom };
      if (prev) out.push({ id: `chain-${i}`, d: `M${prev.x},${prev.y - 2} Q${(prev.x + from.x) / 2},${Math.max(prev.y, from.y) + 14} ${from.x},${from.y - 2}` });
      prev = from;
      const chip = sentence[i];
      for (const body of chipBodies(chip?.card, cards, scene)) {
        const to = pts.get(body);
        if (!to) continue;
        out.push({ id: `${i}-${body}`, d: curve(from, to) });
      }
    });
    if (!chips.length && bar) {
      // no answers to show yet: the bar itself reaches the system
      const to = pts.get("*");
      if (to) out.push({ id: "bar", d: curve({ x: bar.left + bar.width / 2, y: bar.bottom }, to) });
    }
    setWires(out);
    return chips.length;
  }, [flow, scene]);

  // the bar panel fades open and the camera may still be settling into the station's
  // frame (900 ms): measure now and a few times while they settle, then stop
  useLayoutEffect(() => {
    measure();
    const ids = [120, 300, 600, 1000].map((ms) => window.setTimeout(measure, ms));
    return () => ids.forEach((id) => window.clearTimeout(id));
  }, [measure]);

  // light one more while waiting; never the last (that one is the answer)
  useEffect(() => {
    if (!wires.length) return;
    const id = window.setInterval(() => setLit((n) => (n < wires.length - 1 ? n + 1 : n)), LIGHT_EVERY);
    return () => window.clearInterval(id);
  }, [wires.length]);

  // drawn over the opened sentence bar: outside the screen's own stacking context
  return createPortal(
    <motion.svg className="mdl-wires" aria-hidden="true" initial={{ opacity: 0 }} animate={{ opacity: present ? 1 : 0, transition: { duration: present ? 0.25 : 0.3 } }} exit={{ opacity: 0, transition: { duration: 0.3 } }}>
      {wires.map((w, i) => (
        <path key={w.id} d={w.d} className={i < lit ? "is-lit" : ""} />
      ))}
    </motion.svg>,
    document.body,
  );
}

function curve(a: { x: number; y: number }, b: { x: number; y: number }): string {
  const my = a.y + (b.y - a.y) * 0.55;
  return `M${a.x},${a.y} C${a.x},${my} ${b.x},${my - (b.y - a.y) * 0.2} ${b.x},${b.y}`;
}

/** the parts a sentence chip is about; "*" is the whole system */
function chipBodies(cardId: string | undefined, cards: Card[], scene: Scene | null): string[] {
  const all = scene?.bodies.map((b) => b.name) ?? [];
  if (!cardId) return [];
  if (cardId.startsWith("A3.matter:")) return [cardId.slice("A3.matter:".length)];
  if (cardId === "A2.parts") return all.length <= 6 ? all : ["*"];
  const goal = /^B[23]\.(?:quantity|limit):(.+)$/.exec(cardId)?.[1];
  if (goal) {
    const where = cards.find((c) => c.id === `B2.where:${goal}`)?.value;
    const list = Array.isArray(where) ? (where as string[]).filter((w) => all.includes(w)) : [];
    return list.length ? list : ["*"];
  }
  if (cardId === "B5.loads") {
    const loads = cards.find((c) => c.id === "B5.loads")?.value;
    const set = new Set<string>();
    if (Array.isArray(loads))
      for (const l of loads as { where?: string[] }[]) {
        const w = (l.where ?? []).filter((x) => all.includes(x));
        if (!w.length) set.add("*");
        w.forEach((x) => set.add(x));
      }
    return set.size ? [...set] : ["*"];
  }
  return ["*"];
}
