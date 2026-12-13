import { AnimatePresence, motion } from "motion/react";
import { useFlow } from "../app/flow";
import { transitionById } from "../app/answerTransitions";
import { useMotionPresets } from "../design/motion";

/**
 * Draws a package's answer transition (app/answerTransitions.ts) over the
 * screen while a matching flow.answer is slower than its showAfter. It leaves
 * the moment the answer returns: its length is the call's own.
 */
export function TransitionLayer() {
  const flow = useFlow();
  const m = useMotionPresets();
  const tr = flow.transition;
  const def = tr ? transitionById(tr.id) : null;
  const Comp = def?.component;
  return (
    <AnimatePresence>
      {tr && tr.shown && Comp ? (
        <motion.div key={`${tr.id}:${tr.startedAt}`} className="transition-layer" {...m.fade} data-transition={tr.id}>
          <Comp info={tr} />
        </motion.div>
      ) : null}
    </AnimatePresence>
  );
}
