import { AnimatePresence, motion } from "motion/react";
import { useFlow } from "../app/flow";
import { useSettings } from "../app/settings";
import { useMotionPresets } from "../design/motion";

/** One quiet line at the bottom right when something happened that was not asked for (the service restarted). */
export function Notice() {
  const flow = useFlow();
  const { t } = useSettings();
  const m = useMotionPresets();
  return (
    <AnimatePresence>
      {flow.notice ? (
        <motion.div key="notice" className="notice glass" role="status" {...m.pop}>
          <span>{t("state.restarted")}</span>
          <button type="button" className="notice-close" aria-label="OK" onClick={flow.dismissNotice}>
            <kbd>OK</kbd>
          </button>
        </motion.div>
      ) : null}
    </AnimatePresence>
  );
}
