import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef } from "react";
import { isThoughtCursor, useFlow } from "../app/flow";
import { useSettings } from "../app/settings";
import { useShell } from "../app/shell";
import { Switch } from "../components";
import { useMotionPresets } from "../design/motion";
import type { Card, Json } from "../api";

/** Right edge handle: opens the Detail drawer (numbers, sources, the Expert switch). */
export function DetailHandle() {
  const shell = useShell();
  const flow = useFlow();
  const { t, thoughtFlow } = useSettings();
  // the thought cards have no drawer: depth lives in their rows; the run, the answer,
  // Explore / Record / Compare and This machine keep theirs
  if (thoughtFlow && isThoughtCursor(flow.cursor)) return null;
  // not on Home: the handle arrives with the study (or with a saved run's screen)
  if (!flow.hasStudy && !flow.place) return null;
  return (
    <button
      type="button"
      className={`detail-handle glass ${shell.drawerOpen ? "is-open" : ""}`}
      hidden={shell.drawerOpen}
      aria-expanded={shell.drawerOpen}
      aria-controls="detail-drawer"
      onClick={() => shell.setDrawerOpen(!shell.drawerOpen)}
    >
      <span className="detail-grip" aria-hidden="true" />
      <span className="detail-handle-label">{t("detail.open")}</span>
    </button>
  );
}

export function DetailDrawer() {
  const shell = useShell();
  const s = useSettings();
  const flow = useFlow();
  const m = useMotionPresets();
  const ref = useRef<HTMLElement>(null);
  const lastFocus = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (shell.drawerOpen) {
      lastFocus.current = document.activeElement as HTMLElement | null;
      window.setTimeout(() => ref.current?.querySelector<HTMLElement>(".drawer-close")?.focus(), 30);
    } else if (lastFocus.current) {
      // Do not hand focus back to the handle: Enter must keep meaning "continue".
      lastFocus.current = null;
      const a = document.activeElement as HTMLElement | null;
      if (a && (a.closest(".drawer") || a.closest(".detail-handle"))) a.blur();
    }
  }, [shell.drawerOpen]);

  return (
    <AnimatePresence>
      {shell.drawerOpen ? (
        <motion.aside
          ref={ref}
          id="detail-drawer"
          key="drawer"
          className="drawer glass"
          role="dialog"
          aria-label={s.t("detail.title")}
          initial={m.reduce ? { opacity: 0 } : { opacity: 0, x: 40 }}
          animate={{ opacity: 1, x: 0, transition: m.reduce ? m.react : { type: "spring", stiffness: 340, damping: 36 } }}
          exit={m.reduce ? { opacity: 0, transition: m.react } : { opacity: 0, x: 28, transition: { duration: 0.18 } }}
        >
          <header className="drawer-head">
            <h2 className="drawer-title">{s.t("detail.title")}</h2>
            <button type="button" className="drawer-close" aria-label={s.t("detail.close")} onClick={() => shell.setDrawerOpen(false)}>
              <kbd>Esc</kbd>
            </button>
          </header>
          <div className="drawer-body">
            {flow.card ? <CardFacts card={flow.card} /> : null}
            {shell.detail}
          </div>
          {/* the Expert switch belongs to the old cards only; the thought flow has none */}
          {s.thoughtFlow ? null : (
            <footer className="drawer-foot">
              <Switch id="expert" checked={s.expert} onChange={(v) => s.set({ expert: v })} label={s.t("detail.expert")} hint={s.t("detail.expert.hint")} />
            </footer>
          )}
        </motion.aside>
      ) : null}
    </AnimatePresence>
  );
}

/** What every card can show: why we ask, the field it writes, its default. */
function CardFacts({ card }: { card: Card }) {
  const { t, tx } = useSettings();
  return (
    <dl className="facts">
      {card.why ? (
        <div className="fact">
          <dt>{t("detail.why")}</dt>
          <dd>{tx(card.why)}</dd>
        </div>
      ) : null}
      <div className="fact">
        <dt>{t("detail.writes")}</dt>
        <dd className="num fact-code">{card.writes ?? t("detail.none")}</dd>
      </div>
      <div className="fact">
        <dt>{t("detail.default")}</dt>
        <dd className="num fact-code">{showJson(card.default) || t("detail.none")}</dd>
      </div>
    </dl>
  );
}

function showJson(v: Json): string {
  if (v === null || v === undefined || v === "") return "";
  if (typeof v === "object") return JSON.stringify(v).replace(/"/g, "").replace(/,/g, ", ").replace(/:/g, ": ");
  return String(v);
}
