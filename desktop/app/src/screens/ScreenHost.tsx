import { AnimatePresence, LayoutGroup, motion } from "motion/react";
import { useEffect, useRef, useState, type ComponentType } from "react";
import { HOME, OPEN_CHOICE, useFlow } from "../app/flow";
import { useSettings } from "../app/settings";
import { useBottom } from "../app/shell";
import { ErrorState, GlassCard, LoadingState } from "../components";
import { screenFor } from "./registry";
import type { ScreenProps } from "./types";

/** how long a leaving screen may play its exit before it is taken out regardless */
const LEAVE_MAX_MS = 700;

interface Entry {
  uid: number;
  key: string;
  cursor: string;
  Comp: ComponentType<ScreenProps>;
  /** false once another screen took the stage: it plays its exit with the props it last had */
  alive: boolean;
  props: ScreenProps;
}

/**
 * Mounts the screen for the cursor.
 *
 * Each screen has its OWN AnimatePresence. One shared AnimatePresence keeps
 * every leaving child until all of them have finished their exits, so a screen
 * whose content changes while it leaves held every earlier screen (even Home)
 * mounted underneath, and stale cards showed through. Here at most one screen
 * leaves at a time: when a third arrives, the oldest leaving one is taken out at
 * once, and a leaving screen is taken out after LEAVE_MAX_MS even if an exit
 * inside it never completes. A leaving screen keeps the props it had (its card
 * may be gone from the flow), and does not take the pointer.
 *
 * All screens stay inside one LayoutGroup, so shared elements (layoutId) still
 * morph across screens, e.g. the Home button into the A1 caret.
 *
 * App-side screens (flow.place: Run, Answer, Explore, Record, Side by side,
 * This machine) are screens like any card; the dev links (?run=, ?explore=,
 * ?record=, ?compare=) enter them as places (screens/run/doors.tsx).
 */
export function ScreenHost() {
  const flow = useFlow();
  const cursor = flow.cursor;
  const boot = cursor !== HOME && cursor !== OPEN_CHOICE && !flow.card && !flow.place;
  const def = boot ? { key: "boot", component: BootState } : screenFor(cursor, flow.card);
  const props: ScreenProps = { card: flow.card, flow: flow.flow };

  const seq = useRef(0);
  const [entries, setEntries] = useState<Entry[]>(() => [{ uid: ++seq.current, key: def.key, cursor, Comp: def.component, alive: true, props }]);
  const live = entries.find((e) => e.alive);

  // a new screen takes the stage: the current one starts leaving, an older leaving one goes now
  if (!live || live.key !== def.key) {
    const next: Entry[] = [];
    if (live) next.push({ ...live, alive: false });
    next.push({ uid: ++seq.current, key: def.key, cursor, Comp: def.component, alive: true, props });
    setEntries(next);
  } else if (live.props.card !== props.card || live.props.flow !== props.flow || live.cursor !== cursor) {
    // keep the live entry's props current, so the frozen copy is the last one it showed
    setEntries((es) => es.map((e) => (e.alive ? { ...e, props, cursor } : e)));
  }

  const remove = (uid: number) => setEntries((es) => es.filter((e) => e.uid !== uid || e.alive));
  // the safety net: no leaving screen outlives LEAVE_MAX_MS
  const leavingUid = entries.find((e) => !e.alive)?.uid;
  useEffect(() => {
    if (leavingUid === undefined) return;
    const id = window.setTimeout(() => remove(leavingUid), LEAVE_MAX_MS);
    return () => window.clearTimeout(id);
  }, [leavingUid]);

  return (
    <LayoutGroup>
      {entries.map((e) => {
        const Comp = e.Comp;
        return (
          <AnimatePresence key={e.uid} custom={flow.direction} onExitComplete={() => remove(e.uid)}>
            {e.alive ? (
              <motion.main
                key={e.key}
                className={`screen screen-${e.key}`}
                data-screen={e.key}
                data-card={e.cursor}
                exit={{ opacity: 1, pointerEvents: "none", transition: { duration: 0.4 } }}
              >
                <Comp {...e.props} />
              </motion.main>
            ) : null}
          </AnimatePresence>
        );
      })}
    </LayoutGroup>
  );
}

/** A study is being read (or failed to be): loading or error, centred. */
function BootState(_: ScreenProps) {
  const flow = useFlow();
  const { t } = useSettings();
  useBottom({ showBack: true, showContinue: false, hints: ["back"], onBack: () => flow.goHome(), onContinue: () => flow.error?.retry() });
  return (
    <div className="screen-boot-inner">
      <GlassCard width="narrow" className="boot-card">
        {flow.error ? (
          <ErrorState title={t("state.error.title")} body={t("state.error.body")} detail={flow.error.message} retryLabel={t("state.retry")} onRetry={flow.error.retry} />
        ) : (
          <LoadingState label={t("state.loading")} />
        )}
      </GlassCard>
    </div>
  );
}
