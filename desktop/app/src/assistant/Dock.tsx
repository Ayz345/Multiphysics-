/**
 * The assistant's one place: the lower right of every screen of a study (the four cards, the run, the
 * answer), a glass panel that folds into one round button and back. Mounted
 * once by the shell; it shows only while a screen of the study has said where it stands
 * (useAssistantWhere), so Home never has it.
 *
 * Keys: Ctrl+K anywhere in a study opens and folds it (on the Model card it opens the check-up);
 * Escape in the panel folds it and gives focus back where it was. Ctrl+Enter sends, Enter in a
 * question applies. It never takes focus by itself: only an open asked for by the person moves focus
 * into it. While it is open the stage keeps the system in the room above it (stage.setKeepClear).
 */
import { motion } from "motion/react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { thoughtCursor, thoughtPlace, useFlow, type FlowApi } from "../app/flow";
import { useSettings } from "../app/settings";
import { useMotionPresets } from "../design/motion";
import { arriveOpen } from "../screens/thought/cards";
import { useThoughtFlow } from "../screens/thought/store";
import type { ThoughtFlow } from "../screens/thought/types";
import { stage } from "../stage/Stage";
import { Pill } from "../ui/thought";
import { assistantHandlers } from "./actions";
import { loadCheckup, useServiceSide } from "./connect";
import { configureTurn } from "./turn";
import { canSend, configureConversation, consent, forgetConversation, stopTurn } from "./conversation";
import { keyStatus } from "./host";
import type { MessageKey } from "../i18n";
import { flowFindings } from "./findings";
import { AssistantIcon } from "./marks";
import { dispatch, getAssistant, readPrefs, useAssistant, useClaim, writePrefs, type AssistantState, type Claim, type Finding } from "./state";
import { AskingView, CheckupView, ConsentView, DiscoverView, InviteView, MapView, ProposalView, SettingsView } from "./views";
import "./assistant.css";

/** an open asked for from elsewhere (the title bar's settings line): focus goes into the panel */
let focusAsked = false;

/** the title bar's "Assistant" line: the panel's settings view, focus in it */
export function openAssistantSettings() {
  focusAsked = true;
  dispatch({ type: "open", view: "settings" });
}

const FOCUSABLE = 'textarea:not([disabled]), input:not([disabled]), button:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function AssistantDock({ demo = false }: { demo?: boolean }) {
  const s = useAssistant();
  const claim = useClaim();
  const flow = useFlow();
  const tf = useThoughtFlow();
  const { t, tx } = useSettings();
  const m = useMotionPresets();
  const ready = useStudyLifecycle(!demo, claim, flow, tf);
  // the service side (not on the demo page): Undo, Confirm, the check-up's findings, the mock's turn
  useServiceSide(!demo && ready, s.study, tx, flow);
  // a turn's edits go through the cards: the scene and the save follow each one
  useEffect(() => configureTurn({ tx, afterEdit: () => void flow.afterEdit() }), [tx, flow]);
  useEffect(() => configureConversation({ tx, t: t as (k: string, v?: Record<string, string | number>) => string, afterEdit: () => void flow.afterEdit() }), [tx, t, flow]);
  // a new study: the conversation (held in memory only) starts over
  useEffect(() => {
    if (!demo) forgetConversation();
  }, [demo, s.study]);
  // whether a key is stored (the shell says; the key itself never comes back), read when the panel opens
  useEffect(() => {
    if (demo || !s.open) return;
    void keyStatus().then((k) => k !== getAssistant().keyStored && dispatch({ type: "seed", state: { keyStored: k } }));
  }, [demo, s.open, s.view]);
  // Send is on only when a turn can start: a path, a host, and on the Claude path a stored key
  const can = demo ? s.connected : canSend(s);
  useEffect(() => {
    if (!demo && can !== getAssistant().connected) dispatch({ type: "seed", state: { connected: can } });
  }, [demo, can]);
  // dev only: a scripted turn (?assistant-turn=storyB) plays once a new study's System card stands
  useEffect(() => {
    if (!import.meta.env.DEV || demo || !ready || !s.study) return;
    if (new URLSearchParams(location.search).get("assistant-turn") !== "storyB") return;
    if (claim?.where.kind !== "card" || claim.where.card !== "system") return;
    void import("./turnScript").then((m) => m.playStoryB());
  }, [ready, s.study]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!demo && ready && s.open && s.view === "checkup") void loadCheckup(tx);
  }, [demo, ready, s.open, s.view]); // eslint-disable-line react-hooks/exhaustive-deps
  // values waiting for confirmation: thought.flow's pending when the service says it, else the panel's own
  const toConfirm = tf?.pending ? tf.pending.confirm : s.toConfirm;
  const panel = useRef<HTMLElement>(null);
  const fab = useRef<HTMLButtonElement>(null);
  // focus moves into the panel only when the person asked for it; back where it was when they fold it
  const want = useRef<"in" | "back" | null>(null);
  const backTo = useRef<HTMLElement | null>(null);
  // focus was in the panel (a button that took itself away, a view that changed, keeps it there)
  const hadFocus = useRef(false);

  const remember = () => {
    const a = document.activeElement as HTMLElement | null;
    if (a && a !== document.body && !panel.current?.contains(a)) backTo.current = a;
  };
  const openByHand = useCallback((a: () => void) => {
    remember();
    want.current = "in";
    a();
  }, []);
  const foldByHand = useCallback(() => {
    const inside = !!panel.current?.contains(document.activeElement);
    if (inside) want.current = "back";
    dispatch({ type: "fold" });
  }, []);

  useLayoutEffect(() => {
    const w = want.current ?? (focusAsked && s.open ? "in" : null);
    want.current = null;
    focusAsked = false;
    const lost = !document.activeElement || document.activeElement === document.body;
    if (s.open && (w === "in" || (hadFocus.current && lost))) {
      const p = panel.current;
      const el = p?.querySelector<HTMLElement>(".ya-body [data-autofocus], .ya-body " + FOCUSABLE.split(", ").join(", .ya-body ")) ?? p?.querySelector<HTMLElement>(FOCUSABLE);
      el?.focus();
    } else if (w === "back" && !s.open) {
      const b = backTo.current;
      if (b && b.isConnected && b.offsetParent !== null) b.focus();
      else fab.current?.focus();
    }
    if (!s.open) hadFocus.current = false;
  }, [s.open, s.view]);

  /* ---------------- Ctrl+K anywhere in a study; the first touch of the card folds the first step */
  useEffect(() => {
    if (!claim || !ready) return;
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.key.toLowerCase() !== "k" || e.isComposing) return;
      e.preventDefault();
      const st = getAssistant();
      if (st.open) foldByHand();
      else openByHand(() => dispatch({ type: "toggle", where: claim.where }));
    };
    const touched = (e: Event) => {
      if (getAssistant().firstDone) return;
      const el = e.target as Element | null;
      if (el?.closest?.(".tc-card")) dispatch({ type: "card-touched" });
    };
    // Escape with focus nowhere (a finding just confirmed away) still folds an open panel, never goes Back
    const lostEscape = (e: globalThis.KeyboardEvent) => {
      if (e.key !== "Escape" || e.defaultPrevented || !getAssistant().open) return;
      const a = document.activeElement;
      if (a && a !== document.body) return;
      e.preventDefault();
      dispatch({ type: "fold" });
    };
    window.addEventListener("keydown", onKey);
    document.addEventListener("keydown", lostEscape, true);
    document.addEventListener("pointerdown", touched, true);
    document.addEventListener("keydown", touched, true);
    return () => {
      window.removeEventListener("keydown", onKey);
      document.removeEventListener("keydown", lostEscape, true);
      document.removeEventListener("pointerdown", touched, true);
      document.removeEventListener("keydown", touched, true);
    };
  }, [claim, ready, openByHand, foldByHand]);

  /* ---------------- leaving the System card ends the first step */
  const whereKey = claim ? (claim.where.kind === "card" ? `card:${claim.where.card}` : claim.where.kind) : "";
  useEffect(() => {
    if (claim && ready) dispatch({ type: "moved", where: claim.where });
  }, [whereKey, ready]); // eslint-disable-line react-hooks/exhaustive-deps

  /* ---------------- the Answer's scale plaque stands left of the open panel (assistant.css) */
  const onAnswer = !!claim && ready && s.open && claim.where.kind === "answer";
  useEffect(() => {
    const root = document.documentElement;
    if (onAnswer) root.dataset.yaOpen = "answer";
    else delete root.dataset.yaOpen;
    return () => {
      delete root.dataset.yaOpen;
    };
  }, [onAnswer]);

  /* ---------------- the stage's scale bar stands left of the dock (assistant.css, --ya-clear) */
  const shown = !!claim && ready && (s.open || s.path !== "off");
  useLayoutEffect(() => {
    const root = document.documentElement;
    if (!shown) {
      delete root.dataset.yaDock;
      root.style.removeProperty("--ya-clear");
      return;
    }
    const measure = () => {
      const el = document.querySelector(".ya-panel, .ya-fold .ya-hint, .ya-fold");
      const r = el?.getBoundingClientRect();
      if (!r || !r.width) return;
      root.style.setProperty("--ya-clear", `${Math.round(window.innerWidth - r.left + 16)}px`);
      root.dataset.yaDock = "";
    };
    measure();
    const raf = requestAnimationFrame(measure);
    window.addEventListener("resize", measure);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", measure);
      delete root.dataset.yaDock;
      root.style.removeProperty("--ya-clear");
    };
  }, [shown, s.open, s.view, s.toConfirm, claim?.where.kind, claim?.where.kind === "card" ? claim.where.card : ""]);

  /* ---------------- the one discovery opening is remembered on this machine */
  useEffect(() => {
    if (s.open && s.view === "discover") writePrefs({ discovered: true });
  }, [s.open, s.view]);

  /* ---------------- the stage keeps the system clear of the open panel */
  useKeepClear(panel, !!claim && ready && s.open, `${s.view}|${whereKey}`);

  /* ---------------- Go: that card, that row open at that section */
  const go = useCallback(
    (f: Finding) => {
      const own = assistantHandlers().go;
      if (own) return own(f);
      if (claim && claim.where.kind === "card" && claim.where.card === f.card) {
        if (f.row) claim.openRow?.(f.row, f.section ?? null);
        return;
      }
      if (f.row) arriveOpen(f.card, { row: f.row, section: f.section ?? null });
      flow.enterPlace(thoughtCursor(f.card), thoughtPlace(f.card));
    },
    [claim, flow],
  );

  if (!claim || !ready) return null;
  const where = claim.where;
  const onModel = where.kind === "card" && where.card === "model";
  const fade = { initial: { opacity: 0 }, animate: { opacity: 1, transition: m.reduce ? m.react : { duration: 0.16, ease: "linear" as const } } };

  if (s.open) {
    const findings = s.findingsFrom === "store" ? s.findings : flowFindings(tf, tx);
    const title = s.view === "applied" ? t("assistant.map.title") : s.view === "checkup" ? t("assistant.checkup.title") : t("assistant.name");
    const pathName = { api: t("assistant.pill.api"), local: t("assistant.pill.local"), none: t("assistant.pill.none"), off: t("assistant.pill.off") }[s.path];
    const onKeyDown = (e: KeyboardEvent<HTMLElement>) => {
      // Enter typed in the panel never reaches the shell's Continue (a field of the panel has its own)
      const el = e.target as HTMLElement;
      if (e.key === "Enter" && (el.tagName === "INPUT" || el.tagName === "TEXTAREA")) e.stopPropagation();
      if (e.key === "Escape" && !e.defaultPrevented) {
        // a menu open inside the panel closes first (it takes Escape itself)
        e.preventDefault();
        e.stopPropagation();
        foldByHand();
      }
    };
    return (
      <motion.aside ref={panel} key="panel" className="ya-panel glass"
        aria-label={t("assistant.name")}
        onKeyDown={onKeyDown}
        onFocus={() => (hadFocus.current = true)}
        onBlur={(e) => {
          // focus left for another place (not lost with a button that went away)
          if (e.relatedTarget && !panel.current?.contains(e.relatedTarget as Node)) hadFocus.current = false;
        }}
        {...fade}
      >
        <div className="ya-head">
          <AssistantIcon />
          <h2 className="ya-name">{title}</h2>
          <span className="ya-head-end">
            <Pill aria-pressed={s.view === "settings"} aria-label={t("assistant.pill.label", { path: pathName })} onClick={() => openByHand(() => dispatch({ type: "settings" }))}>
              {s.view === "settings" ? t("assistant.pill.settings") : pathName}
            </Pill>
            <button type="button" className="ya-fold-btn" aria-label={t("assistant.fold")} title={`${t("assistant.fold")} (Esc)`} onClick={foldByHand}>
              –
            </button>
          </span>
        </div>
        {s.phase !== "idle" ? (
          <div className="ya-running" role="status">
            <span>{t("assistant.turn.running")}</span>
            <button type="button" className="ya-link" onClick={() => void stopTurn()}>
              {t("assistant.turn.stop")}
            </button>
          </div>
        ) : null}
        {s.notice ? (
          <p className="ya-notice" role="status">
            {t(s.notice.key as MessageKey, s.notice.vars)}
          </p>
        ) : null}
        <PanelView s={s} findings={findings} onGo={go} onLater={foldByHand} />
      </motion.aside>
    );
  }

  if (s.path === "off") return null;
  const grown = onModel;
  return (
    <motion.div key={grown ? "grown" : "fold"} className="ya-fold" {...fade}>
      <span className="ya-hint" aria-hidden="true">
        {grown ? t("assistant.check.hint") : t("assistant.button")}
        <kbd>{t("assistant.key")}</kbd>
      </span>
      <button
        ref={fab}
        type="button"
        className={`ya-fab glass is-click ${grown ? "is-grown" : ""}`}
        aria-label={grown ? undefined : t("assistant.button")}
        aria-keyshortcuts="Control+K"
        onClick={() => openByHand(() => (grown ? dispatch({ type: "open", view: "checkup" }) : dispatch({ type: "toggle", where })))}
      >
        <AssistantIcon />
        {grown ? (
          <>
            {t("assistant.check")}{" "}
            {toConfirm ? <span className="ya-count">{t("assistant.check.count", { n: toConfirm })}</span> : null}
          </>
        ) : null}
      </button>
    </motion.div>
  );
}

function PanelView({ s, findings, onGo, onLater }: { s: AssistantState; findings: Finding[]; onGo: (f: Finding) => void; onLater: () => void }) {
  if (s.view === "discover") return <DiscoverView onLater={onLater} />;
  if (s.view === "consent") return <ConsentView onAnswer={consent} />;
  if (s.view === "settings") return <SettingsView s={s} />;
  if (s.view === "checkup") return <CheckupView s={s} findings={findings} onGo={onGo} />;
  if (s.view === "asking" && s.turn) return <AskingView s={s} onGo={onGo} />;
  if (s.view === "proposal" && s.proposal) return <ProposalView s={s} />;
  if (s.view === "applied" && s.turn) return <MapView s={s} />;
  return <InviteView s={s} />;
}

/**
 * A study arriving and leaving. A NEW study (thought.flow says opened_as "new") opens the first step on
 * its System card; any other starts folded. The flow the card reads may still be the last study's
 * when the screen first claims its place: the dock waits for the next read before it shows.
 */
function useStudyLifecycle(on: boolean, claim: Claim | null, flow: FlowApi, tf: ThoughtFlow | null): boolean {
  const [ready, setReady] = useState(!on);
  const since = useRef<ThoughtFlow | null | undefined>(undefined);
  const has = on && flow.hasStudy;
  useEffect(() => {
    if (!on) return;
    if (!has) {
      since.current = undefined;
      setReady(false);
      dispatch({ type: "left-study" });
      return;
    }
    if (since.current === undefined) since.current = tf;
  }, [on, has]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!on || !has || ready || !claim) return;
    // on the cards: the first read of this study; the run and the answer have no card to wait for
    const onCard = claim.where.kind === "card";
    if (onCard && (tf === null || tf === since.current)) return;
    dispatch({ type: "study", fresh: onCard && tf?.opened_as === "new", where: claim.where, discover: !readPrefs().discovered });
    setReady(true);
  }, [on, has, ready, claim, tf]);
  return on ? ready && has : true;
}

/** the room above the open panel, right of the card, under the sentence bar: the stage keeps to it */
function useKeepClear(panel: React.RefObject<HTMLElement>, on: boolean, key: string) {
  useEffect(() => {
    if (!on) return;
    const measure = () => {
      const p = panel.current?.getBoundingClientRect();
      if (!p) return;
      const card = ["main.screen .tc-card", ".tc-card", ".run-e1-col", ".run-d2-left"].map((q) => document.querySelector(q)?.getBoundingClientRect()).find((r) => r && r.width > 0);
      const bar = document.querySelector(".bar-slot")?.getBoundingClientRect();
      const w = window.innerWidth;
      const left = Math.min(card ? card.right + 24 : w * 0.45, p.left - 40);
      const top = Math.max(bar ? bar.bottom + 12 : 96, 72);
      // a tall panel on a short window leaves a low room: the system gets small, never under the panel
      const gap = p.top - top > 140 ? 24 : 10;
      stage.setKeepClear({ left: Math.round(left), top: Math.round(top), right: w - 24, bottom: Math.round(Math.max(top + 48, p.top - gap)) });
    };
    // after the panel's fade has laid it out
    const raf = requestAnimationFrame(measure);
    const ro = typeof ResizeObserver === "undefined" || !panel.current ? null : new ResizeObserver(measure);
    if (panel.current) ro?.observe(panel.current);
    window.addEventListener("resize", measure);
    return () => {
      cancelAnimationFrame(raf);
      ro?.disconnect();
      window.removeEventListener("resize", measure);
      stage.setKeepClear(null);
    };
  }, [on, key]); // eslint-disable-line react-hooks/exhaustive-deps
}

/**
 * One line in the title bar's settings ("Assistant · Claude · API"): the panel's settings view, so the
 * model path (and "off for this study") can be found without knowing Ctrl+K. Only inside a study.
 */
export function AssistantSettingsLine({ onDone }: { onDone: () => void }) {
  const s = useAssistant();
  const claim = useClaim();
  const { t } = useSettings();
  if (!claim) return null;
  const pathName = { api: t("assistant.pill.api"), local: t("assistant.pill.local"), none: t("assistant.pill.none"), off: t("assistant.pill.off") }[s.path];
  return (
    <button
      type="button"
      className="ya-settings-line"
      onClick={() => {
        onDone();
        openAssistantSettings();
      }}
    >
      <AssistantIcon />
      <span>{t("assistant.settings.line")}</span>
      <span>{pathName}</span>
    </button>
  );
}
