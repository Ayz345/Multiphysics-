/**
 * D2 Live. What is true while a run runs: its
 * state in plain words, the elapsed time, the run counter for many-run types,
 * the newest log line (faint; the whole log in the Detail drawer), the free
 * disk, and the system in the centre of the stage, in quiet mode. The core
 * returns its samples only at the end, so no trace grows here; it is drawn
 * once, on E1 (D -> E).
 *
 * The run is a detached worker: the state is read from its folder
 * (run.status) every second, so leaving, closing the window and coming back
 * all read the same thing. Stop asks once. Final states: done (-> E1),
 * failed (the core's words), fenced (calm: this machine lacks what it needs),
 * cancelled (nothing kept), interrupted (the worker is gone).
 */
import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, Refused, type Scene, type Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { useBottom, useDetail } from "../../app/shell";
import { requestRun } from "../model/handoff";
import { useAssistantWhere } from "../../assistant";
import { contractOf } from "../model/shapes";
import { Button, EmptyState, ErrorState, GlassCard, LoadingState } from "../../components";
import { useMotionPresets } from "../../design/motion";
import type { MessageKey } from "../../i18n";
import { stage } from "../../stage/Stage";
import { stageBodies } from "../../stage/SceneSync";
import type { ScreenProps } from "../types";
import { bytes, clock, isTxt, txts, when } from "./format";
import { backOut, ownStudy, toAnswer, toMachine } from "./nav";
import { runStore, useCurrentRun } from "./store";
import { isLive, type Disk, type LogLine, type Opened, type Status } from "./types";

const STATE_WORD: Record<string, MessageKey> = {
  starting: "run.state.starting",
  compiling: "run.state.compiling",
  running: "run.state.running",
  saving: "run.state.saving",
  done: "run.state.done",
  failed: "run.state.failed",
  cancelled: "run.state.cancelled",
  interrupted: "run.state.interrupted",
};


export function D2Live(_: ScreenProps) {
  const flow = useFlow();
  // the assistant stays in its place, lower right, through the run
  useAssistantWhere({ kind: "run" });
  const run = useCurrentRun();
  const { t, tx, locale, expert } = useSettings();
  const m = useMotionPresets();
  const folder = run.folder;
  const [status, setStatus] = useState<Status | null>(run.status);
  const [lines, setLines] = useState<LogLine[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [confirming, setConfirming] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [opening, setOpening] = useState<"idle" | "reading" | "failed">("idle");
  const [openError, setOpenError] = useState<string | null>(null);
  const [verbatim, setVerbatim] = useState(false);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const flowRef = useRef(flow);
  flowRef.current = flow;
  const detached = !!flow.place?.detached;
  const state = status?.state;
  const live = isLive(state);

  /* the result, then E1 (D -> E) */
  const openAnswer = useCallback(
    async (arrival: "live" | null) => {
      if (!folder) return;
      setOpening("reading");
      try {
        const opened = await api.call<Opened>("result.open", { folder });
        window.setTimeout(() => toAnswer(flowRef.current, opened, arrival), m.reduce || !arrival ? 0 : 650);
      } catch (e) {
        setOpening("failed");
        setOpenError(e instanceof Refused ? tx(e.text) : e instanceof Error ? e.message : String(e));
      }
    },
    [folder, m.reduce, tx],
  );

  /* status every second while it runs; the log alongside */
  useEffect(() => {
    if (!folder) return;
    let dead = false;
    let timer = 0;
    let next = 0;
    let first = true;
    const tick = async () => {
      try {
        const s = await api.call<Status>("run.status", { folder });
        if (dead) return;
        setError(null);
        setStatus(s);
        runStore.set({ status: s });
        const log = await api.call<{ lines: LogLine[]; next: number }>("run.log", { folder, after: next });
        if (dead) return;
        if (log.lines.length) setLines((p) => [...p, ...log.lines]);
        next = log.next;
        if (isLive(s.state)) timer = window.setTimeout(tick, 1000);
        else if (s.state === "done") void openAnswer(first ? null : "live");
        first = false;
      } catch (e) {
        if (dead) return;
        setError(e instanceof Refused ? tx(e.text) : e instanceof Error ? e.message : String(e));
        timer = window.setTimeout(tick, 3000);
      }
    };
    void tick();
    return () => {
      dead = true;
      window.clearTimeout(timer);
    };
  }, [folder]); // eslint-disable-line react-hooks/exhaustive-deps

  /* the clock: one tick a second, only while the run lives */
  useEffect(() => {
    if (!live) return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [live]);

  /* quiet mode while it runs: frozen blur, at most 5 redraws a second */
  useEffect(() => {
    stage.setQuiet(live);
  }, [live]);
  useEffect(() => () => stage.setQuiet(false), []);

  /*
   * C -> D: the system comes to the centre. The open study's, or, for a run
   * opened from Home (after a restart too), the system the run started from:
   * run.scene reads it off the run's own snapshot.
   */
  useEffect(() => {
    if (!detached) {
      if (stage.getMode() !== "parts") stage.setMode("parts");
      stage.preset("centre");
      return;
    }
    if (!folder) return;
    let dead = false;
    stage.setBodies([]);
    api.call<{ scene: { bodies: Scene["bodies"] } }>("run.scene", { folder }).then(
      (r) => {
        if (dead) return;
        stage.setBodies(stageBodies(r.scene.bodies, {}));
        if (stage.getMode() !== "parts") stage.setMode("parts");
        stage.preset("centre");
      },
      () => !dead && stage.setMode("void"),
    );
    return () => {
      dead = true;
    };
  }, [detached, folder]);

  /* "Leave it running": Home, without the system standing in its rows */
  const leave = () => {
    stage.setBodies([]);
    flow.goHome();
  };

  useEffect(() => {
    if (confirming) confirmRef.current?.focus();
  }, [confirming]);

  const stop = async () => {
    if (!folder) return;
    setConfirming(false);
    setStopping(true);
    try {
      const s = await api.call<Status>("run.cancel", { folder });
      setStatus(s);
    } catch (e) {
      setStopping(false);
      setError(e instanceof Refused ? tx(e.text) : e instanceof Error ? e.message : String(e));
    }
  };

  useBottom({
    showBack: !live,
    showContinue: false,
    hints: live ? [] : ["back"],
    onBack: () => {
      if (confirming) return setConfirming(false);
      if (!live) backOut(flow);
    },
  });

  const started = status?.started ? new Date(status.started).getTime() : null;
  const ended = status?.finished ? new Date(status.finished).getTime() : null;
  const elapsed = started === null ? null : (live ? now : (ended ?? new Date(status?.heartbeat ?? Date.now()).getTime())) - started;
  const disk = (status?.disk ?? null) as Disk | null;
  const many = (status?.runs_total ?? 1) > 1 || (status?.runs_done ?? 0) > 1;
  // the true count from the study type's own plan: exact, or only a bound (a search stops when it finds)
  const atMost = status?.runs_total_is === "at_most";
  const newest = lines.length ? lines[lines.length - 1] : null;
  const fenced = state === "failed" && !!status?.fenced;
  // the open study's own run can be started again (C4's contract, through the launch card); a run opened from Home has no study here
  const own = ownStudy(flow);
  const againContract = own ? contractOf(flow.flow) : null;
  const again = againContract && againContract.can_run.state === "ready" && againContract.can_run.ready !== false && flow.flow ? () => void requestRun({ flow: flow.flow!, contract: againContract }) : null;
  const word = !status ? t("run.state.reading") : stopping && live ? t("run.state.stopping") : fenced ? t("run.state.fenced") : t(STATE_WORD[state ?? "starting"] ?? "run.state.running");
  const over = !!status && !live;

  useDetail(<LiveDetail status={status} lines={lines} />, `d2-${lines.length}-${state}-${status?.runs_done ?? 0}`);

  if (!folder) {
    return (
      <div className="run run-d2">
        <div className="run-d2-left">
          <GlassCard width="narrow" className="run-card">
            <EmptyState text={t("run.d2.none")} />
          </GlassCard>
        </div>
      </div>
    );
  }

  const fade = (delay = 0) => ({ initial: { opacity: 0 }, animate: { opacity: 1, transition: m.reduce ? m.react : { duration: 0.5, delay } } });

  return (
    <div className="run run-d2">
      {/* Run -> Answer: the person's sentence travels from here into the Answer's heading (layoutId
          run-sentence, E1); the rest of this column steps out first, so the two never stand together */}
      <motion.div className="run-d2-left" {...fade(0.1)} exit={{ opacity: 0, transition: { duration: m.reduce ? 0.15 : 0.2 } }}>
        <div className="text-scrim">
          <motion.p className="run-title" title={status?.title} layoutId={m.reduce ? undefined : "run-sentence"} transition={m.station}>
            {status?.title || t("run.untitled")}
          </motion.p>
          <h1 className="question question-s run-state" aria-live="polite">
            {word}
          </h1>
          {live ? <p className="run-note">{t("run.d2.no_curve")} {t("run.d2.window")}</p> : null}
        </div>

        {!status && !error ? <LoadingState label={t("run.state.reading")} /> : null}
        {error ? (
          <GlassCard width="narrow" className="run-card run-end-card">
            <ErrorState title={t("run.d2.unreadable")} detail={error} retryLabel={t("state.retry")} />
          </GlassCard>
        ) : null}

        {over ? (
          <motion.div {...m.fade}>
            <GlassCard width="narrow" className={`run-card run-end-card ${fenced ? "run-fenced" : ""}`}>
              {state === "failed" && fenced ? (
                <>
                  <p className="run-end-t">{t("run.d2.fenced")}</p>
                  <p className="run-sub">{t("run.d2.fenced.why")}</p>
                  {expert ? (
                    <ul className="run-reasons run-verbatim">
                      {txts(status?.reasons).map((x, i) => (
                        <li key={i}>{tx(x)}</li>
                      ))}
                    </ul>
                  ) : null}
                </>
              ) : null}
              {state === "failed" && !fenced ? (
                <>
                  {/* the failure in plain words first; the core's own text (an engine's error, ids and all) a click away */}
                  <p className="run-end-t">{isTxt(status?.error_plain) ? tx(status?.error_plain as Txt) : t("run.d2.failed")}</p>
                  {expert || verbatim || !isTxt(status?.error_plain) ? (
                    <ul className="run-reasons run-verbatim">
                      {txts(status?.reasons).map((x, i) => (
                        <li key={i}>{tx(x)}</li>
                      ))}
                    </ul>
                  ) : (
                    <button type="button" className="run-link" onClick={() => setVerbatim(true)}>
                      {t("run.d2.failed.verbatim")}
                    </button>
                  )}
                </>
              ) : null}
              {state === "failed" ? (
                <>
                  {fenced ? (
                    <button type="button" className="run-link" onClick={() => toMachine(flow)}>
                      {t("run.d2.machine")}
                    </button>
                  ) : null}
                </>
              ) : null}
              {state === "cancelled" ? <p className="run-end-t">{t("run.d2.cancelled")}</p> : null}
              {state === "interrupted" ? (
                <>
                  <p className="run-end-t">{t("run.d2.interrupted")}</p>
                  {status?.state_written ? <p className="run-sub">{t("run.d2.last_written", { state: t(STATE_WORD[status.state_written] ?? "run.state.running").toLowerCase() })}</p> : null}
                  <p className="run-sub">{t("run.d2.nothing_saved")}</p>
                </>
              ) : null}
              {/* a run that ended without an answer is not a dead end: again, the study, or Home */}
              {state === "failed" || state === "cancelled" || state === "interrupted" ? (
                <div className="run-end-actions">
                  {again ? (
                    <Button variant="primary" onClick={again}>
                      {t("run.d2.again")}
                    </Button>
                  ) : null}
                  {own ? (
                    <Button variant="quiet" onClick={() => backOut(flow)}>
                      {t("run.d2.change")}
                    </Button>
                  ) : null}
                  <Button variant="quiet" onClick={() => flow.goHome()}>
                    {t("run.d2.home")}
                  </Button>
                </div>
              ) : null}
              {state === "done" ? (
                opening === "failed" ? (
                  <ErrorState title={t("run.d2.open_failed")} detail={openError ?? ""} retryLabel={t("state.retry")} onRetry={() => void openAnswer(null)} />
                ) : (
                  <p className="run-end-t">{t("run.d2.reading_answer")}</p>
                )
              ) : null}
            </GlassCard>
          </motion.div>
        ) : null}
      </motion.div>

      <motion.div className="run-d2-right" {...fade(0.3)} exit={{ opacity: 0, transition: { duration: m.reduce ? 0.15 : 0.2 } }}>
        <div className="text-scrim">
          <p className={`run-clock num ${live ? "" : "is-stopped"}`} aria-label={t("run.d2.elapsed")}>
            {elapsed === null ? "–:––" : clock(elapsed)}
          </p>
          <p className="run-k run-clock-k">{t("run.d2.elapsed")}</p>
          {many ? (
            <p className="run-counter num">
              {t(atMost ? "run.d2.counter.at_most" : "run.d2.counter", { done: status?.runs_done ?? 0, total: status?.runs_total ?? 1 })}
              {status?.last_run && live ? <span className="run-sub run-last">{status.last_run}</span> : null}
            </p>
          ) : null}
          {disk && disk.free_bytes !== null && disk.total_bytes ? (
            <div className="run-d2-disk">
              <div className="run-disk" aria-hidden="true">
                <span style={{ width: `${Math.round((1 - disk.free_bytes / disk.total_bytes) * 1000) / 10}%` }} />
              </div>
              <p className="run-sub num">{t("run.disk.free", { free: bytes(disk.free_bytes, locale), total: bytes(disk.total_bytes, locale), drive: disk.drive ?? "" })}</p>
            </div>
          ) : null}
        </div>
      </motion.div>

      <div className="run-d2-bottom">
        <p className="run-logline" title={newest?.text}>
          {live && newest ? newest.text : ""}
        </p>
        {live ? (
          <div className="run-actions">
            <AnimatePresence initial={false} mode="wait">
              {confirming ? (
                <motion.div key="confirm" className="run-confirm" role="group" aria-label={t("run.d2.stop.q")} {...m.fade}>
                  <p className="run-confirm-q">{t("run.d2.stop.q")}</p>
                  <div className="run-confirm-b">
                    <Button ref={confirmRef} onClick={() => void stop()}>
                      {t("run.d2.stop.yes")}
                    </Button>
                    <Button variant="quiet" onClick={() => setConfirming(false)}>
                      {t("run.d2.stop.no")}
                    </Button>
                  </div>
                </motion.div>
              ) : (
                <motion.div key="actions" className="run-actions-row" {...m.fade}>
                  <Button onClick={() => setConfirming(true)} disabled={stopping || !!status?.cancel_requested}>
                    {t("run.d2.stop")}
                  </Button>
                  <Button variant="quiet" onClick={leave}>
                    {t("run.d2.leave")}
                  </Button>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        ) : null}
      </div>
    </div>
  );
}

/** the Detail drawer: the whole log, and what status.json says */
function LiveDetail({ status, lines }: { status: Status | null; lines: LogLine[] }) {
  const { t, tx, locale } = useSettings();
  // what the run said of its end, in its own words (the screen says it plainly)
  const words = [...txts(status?.error), ...txts(status?.reasons), ...txts(status?.fenced_says), ...txts(status?.interrupted)];
  return (
    <section className="facts-section run-dsec">
      <p className="facts-title">{t("run.d2.log")}</p>
      {lines.length ? (
        <ol className="run-log num">
          {lines.map((l) => (
            <li key={l.line}>
              <span className="run-log-t">{when(l.time, locale)}</span>
              <span className="run-log-x">{l.text}</span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="facts-empty">{t("run.d2.log.empty")}</p>
      )}
      {words.length ? (
        <>
          <p className="facts-title run-gap">{t("run.d2.words")}</p>
          <ul className="run-lines-list">
            {words.map((w, i) => (
              <li key={i}>{tx(w)}</li>
            ))}
          </ul>
        </>
      ) : null}
      <p className="facts-title run-gap">{t("run.d2.status")}</p>
      <dl className="facts">
        {(
          [
            ["run.d2.f.folder", status?.folder],
            ["run.d2.f.pid", status?.pid],
            ["run.d2.f.started", status?.started],
            ["run.d2.f.heartbeat", status?.heartbeat],
            ["run.d2.f.finished", status?.finished],
            ["run.d2.f.type", status?.study_type],
            ["run.d2.f.fence", status?.fence === undefined ? undefined : String(status.fence)],
          ] as [MessageKey, unknown][]
        )
          .filter(([, v]) => v !== undefined && v !== null && v !== "")
          .map(([k, v]) => (
            <div key={k} className="fact">
              <dt>{t(k)}</dt>
              <dd className="num fact-code">{String(v)}</dd>
            </div>
          ))}
      </dl>
    </section>
  );
}
