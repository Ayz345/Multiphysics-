import { AnimatePresence, motion } from "motion/react";
import { useFlow } from "../app/flow";
import { useSettings } from "../app/settings";
import { useMotionPresets } from "../design/motion";
import { STATIONS, type Flow, type Station } from "../api";
import { isThoughtCursor, thoughtCursor, thoughtPlace, type ThoughtCardPlace } from "../app/flow";
import { appText } from "../i18n/text";
import { useThoughtFlow } from "../screens/thought/store";
import { RailCount } from "../assistant";

/** the thought cards' rail: system, effects, question, model, answer */
const THOUGHT_RAIL = ["system", "effects", "question", "model", "answer"] as const;

/**
 * Left edge: five stations, and a line between them that fills like liquid.
 * Progress = the station of the card on screen + the share of that station's
 * cards already answered (flow.stations). Run and Answer are the app's own.
 * Not shown on Home: it arrives with the study.
 */
export function PathRail() {
  const flow = useFlow();
  const { t, tx, thoughtFlow } = useSettings();
  const m = useMotionPresets();
  const tf = useThoughtFlow();
  // the thought flow has one rail, five stations: the cards, then the answer; the run (and a saved
  // run opened from Home) stands on the answer, everything before it done
  const onCard = isThoughtCursor(flow.cursor);
  const passage = thoughtFlow && !onCard && (flow.place?.station === "run" || flow.place?.station === "answer");
  const thoughtRail = thoughtFlow;
  // app-side screens (Run, Answer, Explore, Record, This machine) name their own station
  const place = flow.place;
  const current: Station | null = flow.card?.station ?? place?.station ?? null;
  const ci = current ? STATIONS.indexOf(current) : -1;
  const within = !place && current && flow.flow ? stationShare(flow.flow, current) : 0;
  const fill = ci < 0 ? 0 : Math.min(STATIONS.length - 1, ci + within);
  // the thought cards: the card on screen is "here" (thought.flow says the rest: done, open, later)
  const here = !thoughtRail
    ? -1
    : passage
      ? THOUGHT_RAIL.length - 1
      : onCard
        ? THOUGHT_RAIL.indexOf(flow.cursor.slice("app/thought/".length) as (typeof THOUGHT_RAIL)[number])
        : THOUGHT_RAIL.indexOf((place?.station ?? "") as (typeof THOUGHT_RAIL)[number]);
  const pct = thoughtRail ? (Math.max(0, here) / (THOUGHT_RAIL.length - 1)) * 100 : (fill / (STATIONS.length - 1)) * 100;
  // a station is a way to its card (B5) for every card the study has reached, and the next one; not on
  // a saved run opened from Home (its study is not the open one)
  const own = thoughtRail && !!tf && flow.hasStudy && !place?.detached && (onCard || passage);
  const reached = THOUGHT_RAIL.map((id) => !!tf?.cards.find((c) => c.id === id)?.reached);
  const lastReached = Math.max(reached.lastIndexOf(true), here);
  const goes = (id: string, i: number): boolean => own && id !== "answer" && i !== here && (reached[i] || i <= lastReached + 1);
  const go = (id: ThoughtCardPlace, i: number) => flow.enterPlace(thoughtCursor(id), thoughtPlace(id), { back: here < 0 || i < here });
  const rows = thoughtRail
    ? THOUGHT_RAIL.map((id, i) => {
        const r = tf?.rail.find((x) => x.id === id);
        const state = i === here ? "current" : passage ? "done" : r ? (r.state === "done" ? "done" : "future") : i < here ? "done" : "future";
        return { id, label: tx(r?.label ?? appText(`rail.${id}`)), state, goes: goes(id, i) };
      })
    : STATIONS.map((st, i) => ({ id: st, label: t(`station.${st}`), state: ci < 0 ? "future" : i < ci ? "done" : i === ci ? "current" : "future", goes: false }));

  return (
    <AnimatePresence>
      {flow.hasStudy || place?.station ? (
        <motion.nav
          key="rail"
          className="rail glass glass-pill"
          aria-label={t("rail.label")}
          initial={m.reduce ? { opacity: 0 } : { opacity: 0, x: -12 }}
          animate={{ opacity: 1, x: 0, transition: m.reduce ? m.react : { duration: 0.6, delay: 0.25, ease: [0.22, 1, 0.36, 1] } }}
          exit={{ opacity: 0, transition: { duration: 0.2 } }}
        >
          <div className="rail-track" aria-hidden="true">
            <div className="rail-fill" style={{ height: `${pct}%` }}>
              <span className="rail-drop" style={{ opacity: pct > 0.5 ? 1 : 0 }} />
            </div>
          </div>
          <ol className="rail-stations">
            {rows.map(({ id, label, state, goes }, i) => (
              <li key={id} className={`rail-station is-${state}`} aria-current={state === "current" ? "step" : undefined}>
                {goes ? (
                  <button type="button" className="rail-go" data-rail={id} onClick={() => go(id as ThoughtCardPlace, i)}>
                    <span className="rail-dot" aria-hidden="true" />
                    <span className="rail-label">{label}</span>
                  </button>
                ) : (
                  <>
                    <span className="rail-dot" aria-hidden="true" />
                    <span className="rail-label">{label}</span>
                  </>
                )}
                {thoughtRail ? <RailCount station={id} /> : null}
              </li>
            ))}
          </ol>
        </motion.nav>
      ) : null}
    </AnimatePresence>
  );
}

function stationShare(flow: Flow, st: Station): number {
  const ids = flow.stations.find((s) => s.id === st)?.cards ?? [];
  if (!ids.length) return 0;
  const cards = flow.cards.filter((c) => ids.includes(c.id));
  return cards.filter((c) => c.answered).length / Math.max(1, cards.length);
}
