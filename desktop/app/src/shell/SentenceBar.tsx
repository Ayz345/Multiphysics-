import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef } from "react";
import { isThoughtCursor, useFlow } from "../app/flow";
import { useThoughtFlow } from "../screens/thought/store";
import { useSettings } from "../app/settings";
import { useShell } from "../app/shell";
import { useMotionPresets } from "../design/motion";
import { STATIONS, type SentenceChip } from "../api";
import { chipWords } from "../screens/question/goals";
import { quantityPhrase } from "../i18n/quantities";

/**
 * Top centre. The user's sentence, from A1 to the answer. Click: it opens and
 * shows every answer so far as a chip (flow.sentence); a chip takes you back
 * to that question. The menu also holds Save as… and where the draft is saved.
 */
export function SentenceBar() {
  const flow = useFlow();
  const shell = useShell();
  const { t, tx, txWith, locale, thoughtFlow } = useSettings();
  const tf = useThoughtFlow();
  const m = useMotionPresets();
  const textRef = useRef<HTMLSpanElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);

  const a1 = flow.flow?.cards.find((c) => c.id === "A1.sentence") ?? null;
  // a detached place (a saved run opened from Home or a dev link) shows its own sentence
  const frame = flow.place?.detached && flow.place.sentence ? { sentence: flow.place.sentence } : null;
  // the thought cards have no sentence card: the bar says the study's title, or "Untitled study"
  const onThought = thoughtFlow && isThoughtCursor(flow.cursor);
  const ask = frame ? frame.sentence : onThought ? (tf ? (typeof tf.title === "string" ? tf.title : tx(tf.title)) : (flow.flow?.title ?? "")) : a1?.answered ? ((a1.value as string | null) ?? "") : null;
  const visible = !!frame || (flow.hasStudy && ask !== null && flow.cursor !== "A1.sentence");
  // a screen outside the flow (a saved run) shows its own sentence; it does not open
  const open = shell.barOpen && visible && !frame;
  // the thought cards' study has no old cards to go back to: no chips, no "Change the question" (the
  // Question card is one click away on the rail, B5)
  const chips = frame || thoughtFlow ? [] : (flow.flow?.sentence ?? []).filter((c) => c.card !== "A1.sentence");
  const flying = !!shell.flight;

  useEffect(() => {
    shell.barTextEl.current = visible ? textRef.current : null;
  });

  useEffect(() => {
    if (!visible && shell.barOpen) shell.setBarOpen(false);
  }, [visible]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!open) {
      const a = document.activeElement as HTMLElement | null;
      if (a?.closest(".bar-head")) a.blur();
      return;
    }
    const onDown = (e: PointerEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) shell.setBarOpen(false);
    };
    window.addEventListener("pointerdown", onDown);
    return () => window.removeEventListener("pointerdown", onDown);
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  const sentence = ask || (frame || onThought ? "" : flow.flow?.title) || t("bar.untitled");
  // a goal chip names its quantity by the app's own name and its forms in the person's language (its parts, not its English text)
  // the question station's own chips (B1 kind, B3 limit, B4 duration, B7 level) in its words, not the study's raw value
  const chipText = (c: SentenceChip) =>
    c.parts
      ? txWith(c.label, { quantity: quantityPhrase(c.parts.quantity?.id, locale), forms: (c.parts.form_labels ?? []).map((x) => tx(x)).join(", ") })
      : (chipWords(c.card, flow.flow, t as never, tx, locale) ?? tx(c.label));
  const stationOf = (c: SentenceChip) => flow.findCard(c.card)?.station ?? "system";
  const byStation = STATIONS.map((st) => ({ st, chips: chips.filter((c) => stationOf(c) === st) })).filter((g) => g.chips.length);
  const save = flow.save;
  /** where this study is being saved, always said: drafts, the file itself, or a copy of a file */
  const saveLine = (): string => {
    if (save.state === "saving") return t("shell.save.saving");
    if (save.state === "failed") return t("shell.save.failed", { why: save.why });
    const tg = flow.target;
    if (tg.kind === "none") return t("shell.save.nowhere");
    const name = tg.copyOf ? (tg.copyOf.split(/[\\/]/).pop() ?? tg.copyOf) : "";
    if (!tg.path) return tg.copyOf ? t("shell.save.copy_unsaved", { name }) : t("shell.save.not_yet");
    if (tg.copyOf) return t("shell.save.copy", { name, path: shortPath(tg.path) });
    return t(tg.kind === "file" ? "shell.save.file" : "shell.save.draft", { path: shortPath(tg.path) });
  };

  return (
    <div className="bar-slot">
      <AnimatePresence>
        {visible ? (
          <motion.div
            ref={rootRef}
            key="bar"
            className={`sentence-bar glass glass-pill is-click ${open ? "is-open" : ""}`}
            layout
            transition={m.layout}
            initial={m.reduce || flying ? { opacity: 0 } : { opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            style={{ borderRadius: open ? 22 : 999 }}
          >
            <motion.button
              layout="position"
              type="button"
              className="bar-head"
              aria-expanded={frame ? undefined : open}
              aria-controls={frame ? undefined : "bar-panel"}
              aria-disabled={frame ? true : undefined}
              onClick={() => (frame ? undefined : shell.setBarOpen(!open))}
            >
              <span className="sr-only">{t("bar.label")}: </span>
              <span ref={textRef} className={`bar-text ${open ? "is-full" : ""}`} style={{ opacity: flying ? 0 : 1 }}>
                {sentence}
              </span>
              {chips.length ? (
                <span className="bar-count num" aria-hidden="true">
                  {chips.length}
                </span>
              ) : null}
              {frame ? null : (
                <svg className="bar-chev" width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.2" aria-hidden="true">
                  <path d={open ? "M2 6.5 L5 3.5 L8 6.5" : "M2 3.5 L5 6.5 L8 3.5"} strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              )}
            </motion.button>
            <AnimatePresence initial={false}>
              {open ? (
                <motion.div id="bar-panel" key="panel" className="bar-panel" initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { delay: m.reduce ? 0 : 0.08, duration: 0.18 } }} exit={{ opacity: 0, transition: { duration: 0.1 } }}>
                  {thoughtFlow ? null : <p className="bar-panel-title">{t("bar.answers")}</p>}
                  {byStation.length === 0 && !thoughtFlow ? <p className="bar-empty">{t("bar.empty")}</p> : null}
                  {byStation.map((g) => (
                    <div key={g.st} className="bar-group">
                      <span className="bar-station">{t(`station.${g.st}`)}</span>
                      <div className="bar-chips">
                        {g.chips.map((c, i) => (
                          <button
                            key={`${c.card}-${i}`}
                            type="button"
                            className="chip chip-answer"
                            onClick={() => {
                              shell.setBarOpen(false);
                              flow.goto(c.card, { fromBar: true });
                            }}
                          >
                            <span className="chip-label">{chipText(c)}</span>
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                  {thoughtFlow ? null : <p className="bar-hint">{t("bar.hint")}</p>}
                  <div className="bar-foot">
                    <p className="bar-save num" title={flow.target.path ?? undefined} data-save={flow.target.kind}>
                      {saveLine()}
                    </p>
                    <span className="bar-actions">
                      {thoughtFlow ? null : (
                        <button
                          type="button"
                          className="btn btn-quiet bar-edit"
                          onClick={() => {
                            shell.setBarOpen(false);
                            flow.goto("A1.sentence");
                          }}
                        >
                          {t("bar.edit")}
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn-quiet bar-edit"
                        onClick={() => {
                          shell.setBarOpen(false);
                          void flow.saveAs();
                        }}
                      >
                        {t("bar.save_as")}
                      </button>
                    </span>
                  </div>
                </motion.div>
              ) : null}
            </AnimatePresence>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  );
}

function shortPath(p: string): string {
  const parts = p.split(/[\\/]/);
  return parts.length > 3 ? `…${p.includes("\\") ? "\\" : "/"}${parts.slice(-3).join(p.includes("\\") ? "\\" : "/")}` : p;
}
