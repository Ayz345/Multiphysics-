/**
 * E1 Answer: the point of the whole app. The person's
 * sentence on top, large; under it the answer at the same size, one sentence
 * built from the service's numbers, with the verdict as one word in one
 * colour. Which limit judged it, in the service's words. One figure by study
 * type. One line of trust. The system on the right, tinted by the goal's
 * quantity at the moment of the extreme (result.scene), the body of the
 * extreme marked. Several goals: the first is the headline, the others are
 * rows that become the headline when chosen. Three quiet links.
 */
import { motion } from "motion/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, Refused, type Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { useBottom, useDetail, useDigits, useShell, useShellFrame } from "../../app/shell";
import { EmptyState, ErrorState, formatValue, GlassCard, LoadingState, Readout } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { stage } from "../../stage/Stage";
import { stageBodies } from "../../stage/SceneSync";
import { useStageLayer, type BodyStyle } from "../../stage/layers";
import type { MessageKey } from "../../i18n";
import type { ScreenProps } from "../types";
import { Figure } from "./Figure";
import { AllDataCard, ThroughPart } from "./FormCards";
import { allDataOf, formsOf, leadOf, viewsOf, type FieldInfo, type Form } from "./answerForms";
import { clock, moment } from "./format";
import { requestRecord } from "./handoff";
import { useAssistantWhere } from "../../assistant";
import { backOut, toBeyond } from "./nav";
import { answerOf, num, plain, pointWords, unitOf, verdictRow, type Part } from "./sentence";
import { catalogue, displayUnit, shown, toShown, type DisplayUnit } from "./units";
import { runStore, useCurrentRun } from "./store";
import { TrustList, TrustStrip } from "./Trust";
import type { GoalAnswer, Opened, SignalInfo, TintedScene } from "./types";
import { qname, useQuantityNames } from "./names";
import { profileOf, type TintBody } from "../start/homeData";

type Load = { state: "loading" } | { state: "error"; message: string } | { state: "ready"; opened: Opened };

export function E1Answer(_: ScreenProps) {
  const flow = useFlow();
  // the assistant stays in its place, lower right, on the answer
  useAssistantWhere({ kind: "answer" });
  const run = useCurrentRun();
  const shell = useShell();
  const { t, tx, locale } = useSettings();
  const m = useMotionPresets();
  const folder = run.folder;
  const [load, setLoad] = useState<Load>(run.opened ? { state: "ready", opened: run.opened } : { state: "loading" });
  const [index, setIndex] = useState(0);
  const [signals, setSignals] = useState<SignalInfo[] | null>(null);
  const [arrival] = useState(run.arrival === "live");
  const [studySentence, setStudySentence] = useState<string | null>(null);
  const [fields, setFields] = useState<FieldInfo[] | null>(null);
  const [calls, setCalls] = useState<number | null>(null);
  const [sceneTime, setSceneTime] = useState<number | null>(null);
  const [sceneRun, setSceneRun] = useState<number | null>(null);
  const detached = !!flow.place?.detached;

  const read = useCallback(async () => {
    if (!folder) return;
    setLoad({ state: "loading" });
    try {
      const opened = await api.call<Opened>("result.open", { folder });
      runStore.set({ opened });
      setLoad({ state: "ready", opened });
    } catch (e) {
      setLoad({ state: "error", message: e instanceof Refused ? tx(e.text) : e instanceof Error ? e.message : String(e) });
    }
  }, [folder, tx]);

  useEffect(() => {
    if (load.state === "loading") void read();
    // the arrival plays once
    runStore.set({ arrival: null });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!folder) return;
    let dead = false;
    api.call<{ signals: SignalInfo[] }>("result.signals", { folder }).then(
      (r) => !dead && setSignals(r.signals),
      () => !dead && setSignals([]),
    );
    return () => {
      dead = true;
    };
  }, [folder]);

  // what the run kept: its fields (profiles, mesh fields) and its engine calls, for the forms and All data
  useEffect(() => {
    if (!folder) return;
    let dead = false;
    api.call<{ fields: FieldInfo[] }>("result.fields", { folder }).then(
      (r) => !dead && setFields(r.fields),
      () => !dead && setFields([]),
    );
    api.call<{ calls: unknown[] }>("result.engine_calls", { folder }).then(
      (r) => !dead && setCalls(r.calls.length),
      () => !dead && setCalls(0),
    );
    return () => {
      dead = true;
    };
  }, [folder]);

  // a run reopened from Home (after a restart too): its sentence from the run's own study snapshot
  useEffect(() => {
    if (!folder || !detached || run.ask) return;
    let dead = false;
    api.call<{ sentence: { card: string; label: { text: string } }[] }>("run.study", { folder }).then(
      (r) => !dead && setStudySentence(r.sentence.find((c) => c.card === "A1.sentence")?.label.text ?? null),
      () => undefined,
    );
    return () => {
      dead = true;
    };
  }, [folder, detached, run.ask]);

  const opened = load.state === "ready" ? load.opened : null;
  const goals = opened?.goals ?? [];
  const goal: GoalAnswer | null = goals[index] ?? goals[0] ?? null;
  useQuantityNames(goals.map((g) => g.quantity));

  useDigits((n) => {
    if (n <= goals.length) setIndex(n - 1);
  });
  useBottom({ showBack: true, showContinue: false, hints: goals.length > 1 ? ["choose", "back"] : ["back"], onBack: () => backOut(flow) });
  // the bottom row aligned with the column (the card pattern)
  useEffect(() => {
    const root = document.documentElement;
    root.style.setProperty("--bottom-left", "calc(var(--rail-right) + 56px)");
    return () => {
      root.style.removeProperty("--bottom-left");
    };
  }, []);

  /* the system on the right, tinted at the moment of the extreme */
  const [shownRun, setShownRun] = useState<number | null>(null);
  const tintedAt = useTint(folder, opened, goal, detached, shell.drawerOpen, sceneTime, sceneRun, setShownRun);

  /* the sentence the person typed first */
  const a1 = flow.flow?.cards.find((c) => c.id === "A1.sentence");
  const ask = (!detached && typeof a1?.value === "string" && a1.value) || run.ask || studySentence || goals[0]?.ask || opened?.title || "";
  // a saved run opened from Home: the bar says its own sentence
  useShellFrame(detached && ask ? { sentence: ask, station: "answer" } : null);

  const answer = useMemo(() => (opened && goal ? answerOf(opened, goal, index, t, locale, tx) : null), [opened, goal, index, t, locale, tx]);
  const status = run.status;
  const ran = status?.started && status?.finished ? new Date(status.finished).getTime() - new Date(status.started).getTime() : null;

  useDetail(opened && goal ? <AnswerDetail opened={opened} goal={goal} /> : null, `e1-${opened?.folder}-${index}-${locale}`);

  if (!folder) {
    return (
      <div className="run run-e1">
        <div className="run-e1-col">
          <EmptyState text={t("run.e1.none")} />
        </div>
      </div>
    );
  }
  if (load.state !== "ready") {
    return (
      <div className="run run-e1">
        <div className="run-e1-col run-e1-wait">
          <GlassCard width="narrow" className="run-card">
            {load.state === "loading" ? <LoadingState label={t("run.e1.loading")} /> : <ErrorState title={t("run.e1.error")} detail={load.message} retryLabel={t("state.retry")} onRetry={() => void read()} />}
          </GlassCard>
        </div>
      </div>
    );
  }
  if (!goal || !answer) {
    return (
      <div className="run run-e1">
        <div className="run-e1-col run-e1-wait">
          <GlassCard width="narrow" className="run-card">
            <EmptyState text={t("run.e1.no_goal")} />
          </GlassCard>
        </div>
      </div>
    );
  }

  const said = answer.core ? tx(answer.core) : plain(answer.parts, locale);
  const long = ask.length + said.length > 120;
  const du = unitOf(goal);
  const judged = goal.limit.judged;
  // the limit in the unit the person typed it in (B3 keeps it as goal.limit.shown_unit)
  const ldu = limitUnit(goal, du);
  const verdictWord = answer.verdict ? t(answer.verdict === "pass" ? "run.e1.verdict.pass" : "run.e1.verdict.fail") : null;
  const delay = arrival && !m.reduce ? 1.0 : 0;
  const sigma = noiseOf(opened!, goal);

  // the form the person asked the answer in: the first leads, the others follow in the order asked
  const forms = formsOf(goal);
  const views = viewsOf(goal, fields, (q, where) => t("run.e1.through.why_not", { quantity: q, where }));
  const allData = allDataOf(opened!, signals, fields, calls);
  const lead = leadOf(opened!, formsOf(goals[0]));
  const shownForms = forms.filter((f) => f !== "everything");
  const first: Form = shownForms[0] ?? "number";
  // "one number" already draws its trace: "over time" after it would be the same curve twice
  const rest = shownForms.slice(1).filter((f) => f !== "number" && !(f === "over_time" && first === "number"));
  const runFolder = opened!.run_folder ?? folder;

  const sentence = (size: "head" | "caption") => (
    <motion.p
      className={`run-answer text-scrim ${size === "caption" ? "is-caption" : ""}`}
      aria-live="polite"
      data-goal={goal.goal}
      data-value={answer.value === null ? "" : String(answer.value)}
      initial={{ opacity: 0, y: m.reduce ? 0 : 6 }}
      animate={{ opacity: 1, y: 0, transition: { duration: m.reduce ? 0.15 : 0.5, delay } }}
    >
      {verdictWord ? <span className={`run-verdict is-${answer.verdict}`}>{verdictWord} </span> : null}
      {answer.core ? tx(answer.core) : <Parts parts={answer.parts} />}
    </motion.p>
  );

  // what the answer stands on: the one line that changes how to read it leads (no heat leaving, nothing
  // heating it), the rest are in the drawer
  const stands = goal.assumptions ?? [];
  // (a heated part that loses no heat, or nothing heating it; a dose rate that is zero is not worth the line)
  // a value that never moved is first explained by nothing heating it; a rising one by no heat leaving
  const order = goal.flat ? [/\.heat_source$/, /\.htc$|^assumption\.insulated$/] : [/\.htc$|^assumption\.insulated$/, /\.heat_source$/];
  const lead1 = order.map((re) => stands.find((x) => re.test(x.key ?? ""))).find(Boolean) ?? null;
  const standsLine = lead1 ? (
    <motion.p className="run-stands" initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { duration: m.reduce ? 0.15 : 0.4, delay: delay + 0.2 } }}>
      {tx(lead1)}
      {stands.length > 1 ? (
        <>
          {" "}
          <button type="button" className="run-link run-stands-more" onClick={() => shell.setDrawerOpen(true)}>
            {t("run.e1.stands.more", { n: stands.length - 1 })}
          </button>
        </>
      ) : null}
    </motion.p>
  ) : null;

  const meta = (
    <motion.div className="run-meta" initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { duration: m.reduce ? 0.15 : 0.4, delay: delay + 0.15 } }}>
      {answer.value !== null ? (
        <span className="run-meta-v">
          <Readout value={toShown(answer.value, du)} unit={du.unit} sigma={sigma === null ? null : sigma / du.scale} digits={4} size="s" provenance={{ source: t("run.e1.from"), detail: goal.line ? tx(goal.line) : `${catalogue(answer.value, du, locale, 12)} · ${tx(goal.describe)}` }} />
          {/* the catalogue's figure (kelvin) is the readout's tooltip and the drawer's, not the line's */}
        </span>
      ) : null}
      {judged ? (
        <span className="run-judged">
          <span className="run-k-inline">{judgedBy(goal, t, tx)}</span>{" "}
          {t(judged.compare === "min" ? "run.e1.limit.min" : "run.e1.limit.max", { value: shown(judged.value, ldu, locale) })}
          {judged.source && goal.limit.source !== "yours" ? <span className="run-sub"> ({tx(judged.source)})</span> : null}
        </span>
      ) : goal.limit.said ? (
        <span className="run-judged">{tx(goal.limit.said)}</span>
      ) : (
        <span className="run-judged is-none">{t(opened!.study_result?.figure.kind && opened!.study_result.figure.kind !== "single" ? "run.e1.no_limit.many" : "run.e1.no_limit")}</span>
      )}
    </motion.div>
  );

  // what closes the leading card: the trust strip, and the other goals
  const footer = (
    <>
      <TrustStrip trust={opened!.trust} onOpen={() => shell.setDrawerOpen(true)} />
      {goals.length > 1 ? (
        <ul className="run-goals" aria-label={t("run.e1.goals")}>
          {goals.map((g, i) =>
            i === index ? null : (
              <li key={g.goal}>
                <button type="button" className="run-goal" onClick={() => setIndex(i)}>
                  <kbd className="option-key">{i + 1}</kbd>
                  <span className="run-goal-d" title={tx(g.line ?? g.describe)}>
                    {goalWords(g, t)}
                  </span>
                  <GoalValue g={g} />
                </button>
              </li>
            ),
          )}
        </ul>
      ) : null}
    </>
  );

  // the moments the run kept, for the thin slider under the scale plaque
  const tEnd = opened!.t_end_s;
  const travels = typeof tEnd === "number" && tEnd > 0 && opened!.samples > 1 && !(opened!.study_result?.figure && opened!.study_result.figure.kind === "grid");

  const enter = { initial: { opacity: 0, y: m.reduce ? 0 : 8 }, animate: { opacity: 1, y: 0, transition: m.reduce ? m.react : { duration: 0.45, delay: arrival ? 0.05 : 0.1, ease: [0.22, 1, 0.36, 1] as const } } };

  const curveCard = (big: boolean, withFooter: boolean) => (
    <GlassCard width="auto" pad="none" className={`run-figure-card ${big ? "is-lead" : ""}`} aria-label={t("run.e1.figure")}>
      {big && verdictWord ? <span className={`run-verdict-on-chart is-${answer.verdict}`}>{verdictWord.replace(/\.$/, "")}</span> : null}
      {opened!.cancelled && opened!.cancelled_words ? <p className="run-withheld">{tx(opened!.cancelled_words)}</p> : null}
      <Figure opened={opened!} goal={goal} arrival={arrival} signals={signals} height={big ? 270 : undefined} run={shownRun} onRun={setSceneRun} />
      {withFooter ? footer : null}
    </GlassCard>
  );

  return (
    <div className={`run run-e1 ${long ? "is-long" : ""} ${first !== "number" || lead === "all_data" ? "is-form" : ""}`} data-lead={lead} data-forms={forms.join(",")}>
      {/* leaving (to All the data, Record, Back) the column steps out at once rather than standing for the exit */}
      <motion.div className="run-e1-col" exit={{ opacity: 0, transition: { duration: m.reduce ? 0.15 : 0.18 } }}>
        <motion.p className="run-ask text-scrim" layoutId={m.reduce ? undefined : "run-sentence"} transition={m.station} initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { duration: m.reduce ? 0.15 : 0.5 } }}>
          {ask}
        </motion.p>
        {goals.length > 1 ? (
          <p className="run-goal-of text-scrim">
            {t("run.e1.goal_of", { n: index + 1, of: goals.length })} · {goalWords(goal, t)}
          </p>
        ) : null}

        {lead === "all_data" ? (
          <motion.div {...enter} className="run-stack">
            <AllDataCard all={allData} folder={runFolder} detached={detached} lead />
          </motion.div>
        ) : null}

        {first === "number" ? (
          <>
            {sentence(lead === "all_data" ? "caption" : "head")}
            {meta}
            {standsLine}
            <motion.div {...enter} className="run-stack">
              {curveCard(false, true)}
            </motion.div>
          </>
        ) : first === "over_time" ? (
          <motion.div {...enter} className="run-stack">
            {curveCard(lead !== "all_data", false)}
            <div className="run-caption">
              {sentence("caption")}
              {meta}
              {standsLine}
            </div>
            <GlassCard width="auto" pad="none" className="run-figure-card run-footer-card">
              {footer}
            </GlassCard>
          </motion.div>
        ) : (
          <motion.div {...enter} className="run-stack">
            <ThroughPart opened={opened!} goal={goal} views={views} onTime={setSceneTime} lead={lead !== "all_data"} />
            <div className="run-caption">
              {sentence("caption")}
              {meta}
              {standsLine}
            </div>
            <GlassCard width="auto" pad="none" className="run-figure-card run-footer-card">
              {footer}
            </GlassCard>
          </motion.div>
        )}

        {/* the other forms asked for, in the order asked, one card each */}
        {rest.map((f) => (
          <motion.div key={f} {...enter} className="run-stack">
            {f === "over_time" ? curveCard(false, false) : <ThroughPart opened={opened!} goal={goal} views={views} onTime={setSceneTime} lead={false} />}
          </motion.div>
        ))}

        {lead !== "all_data" ? (
          <motion.div {...enter} className="run-stack">
            <AllDataCard all={allData} folder={runFolder} detached={detached} lead={false} />
          </motion.div>
        ) : null}

        <Links folder={runFolder} detached={detached} ran={ran === null ? null : clock(ran)} />
      </motion.div>
      {travels ? <TimeSlider end={tEnd as number} at={sceneTime ?? tintedAt} onAt={setSceneTime} /> : null}
    </div>
  );
}

/**
 * A thin slider under the scale plaque: the run's clock from 0 to its end; the
 * system takes its colours at the moment chosen (result.scene at that time), the plaque says
 * which moment. Drawn into the plaque's own slot; arrow keys move it.
 */
function TimeSlider({ end, at, onAt }: { end: number; at: number | null; onAt: (t: number | null) => void }) {
  const { t, locale } = useSettings();
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  const STEPS = 200;
  const [i, setI] = useState(() => Math.round(((at ?? end) / end) * STEPS));
  useEffect(() => {
    setSlot(document.querySelector<HTMLElement>(".stage-legend [data-extra]"));
  }, []);
  // the moment the stage shows moves the thumb (the extreme's, until the person moves it)
  useEffect(() => {
    if (at !== null) setI(Math.round((at / end) * STEPS));
  }, [at, end]);
  const id = useRef<number>(0);
  const move = (k: number) => {
    setI(k);
    window.clearTimeout(id.current);
    id.current = window.setTimeout(() => onAt((k / STEPS) * end), 140);
  };
  useEffect(() => () => window.clearTimeout(id.current), []);
  if (!slot) return null;
  return createPortal(
    <label className="run-time">
      <span className="sr-only">{t("run.e1.time")}</span>
      <input type="range" min={0} max={STEPS} step={1} value={i} onChange={(e) => move(Number(e.target.value))} aria-valuetext={moment((i / STEPS) * end, locale)} />
      <span className="run-time-v num">{moment((i / STEPS) * end, locale)}</span>
    </label>,
    slot,
  );
}

/** the answer's words and numbers: each number in the unit shown, the catalogue's figure small beside a value */
function Parts({ parts }: { parts: Part[] }) {
  const { locale } = useSettings();
  return (
    <>
      {parts.map((p, i) =>
        typeof p === "string" ? (
          <span key={i}>{p}</span>
        ) : (
          <span key={i} className="run-n" title={catalogue(p.v, p.du, locale, 12)}>
            {shown(p.v, p.du, locale, p.kind)}
          </span>
        ),
      )}
    </>
  );
}

/** "Judged by your limit:" in the app's words for the sources it knows; the service's words otherwise */
function judgedBy(g: GoalAnswer, t: (k: MessageKey) => string, tx: (x: Txt | null) => string): string {
  const src = g.limit.source;
  if (src === "yours" || src === "material" || src === "catalogue") return t(`run.e1.judged.${src}` as MessageKey);
  return `${t("run.e1.judged")} ${g.limit.source_words ? tx(g.limit.source_words) : (src ?? "")}:`;
}

/** the unit a limit was typed in (result.open goal.limit.shown_unit), where it is one the answer can show */
function limitUnit(g: GoalAnswer, du: DisplayUnit): DisplayUnit {
  const typed = g.limit.shown_unit;
  if (!typed || typed === du.unit) return du;
  if (typed === du.catalogue) return { unit: du.catalogue, scale: 1, offset: 0, catalogue: du.catalogue };
  const prefixed = displayUnit(du.catalogue, null);
  return prefixed.unit === typed ? prefixed : du;
}

/** a goal in plain words: "temperature in Body 2"; over several parts, the part its number is from (S13) */
function goalWords(g: GoalAnswer, t: (k: "run.e1.goal" | "run.e1.goal.from", v: Record<string, string>) => string): string {
  const q = qname(g.quantity);
  if (g.where.length > 1 && g.value_body) return t("run.e1.goal.from", { quantity: q, part: g.value_body, where: g.where.join(", ") });
  return g.where.length ? t("run.e1.goal", { quantity: q, where: g.where.join(", ") }) : q;
}

/** a goal row's value and verdict, compactly */
function GoalValue({ g }: { g: GoalAnswer }) {
  const { t, tx, locale } = useSettings();
  if (g.value === null) {
    const missing = g.bodies.find((b) => b.missing)?.missing;
    return <span className="run-goal-v run-sub">{missing ? tx(missing) : "–"}</span>;
  }
  return (
    <span className="run-goal-v num">
      <span title={catalogue(g.value, unitOf(g), locale, 12)}>{num(g.value, unitOf(g), locale)}</span>
      {g.passed === true || g.passed === false ? <span className={`run-verdict-s is-${g.passed ? "pass" : "fail"}`}>{t(g.passed ? "run.e1.verdict.pass" : "run.e1.verdict.fail").replace(/\.$/, "")}</span> : null}
    </span>
  );
}

/** Monte Carlo noise for the goal's quantity where the engine reported one (else no sigma) */
function noiseOf(o: Opened, g: GoalAnswer): number | null {
  const item = o.trust.items.find((i) => i.id === "noise");
  const list = (Array.isArray(item?.value) ? item!.value : []) as { quantity?: string; body?: string | null; sd?: number }[];
  const hit = list.find((n) => n.quantity === g.quantity && (!n.body || n.body === g.value_body));
  return typeof hit?.sd === "number" ? hit.sd : null;
}

/* ------------------------------------------------------------ the system, tinted */

/**
 * The Answer's system: tinted by its result and lit, in the middle of the room the
 * left column leaves (setFraming), above the scale plaque at the lower right.
 */
function frameAnswer() {
  const col = document.querySelector(".run-e1-col")?.getBoundingClientRect();
  if (!col) return stage.preset("system-right");
  const legend = document.querySelector(".stage-legend")?.getBoundingClientRect();
  const bottom = legend && legend.height > 0 ? legend.top - 16 : window.innerHeight - 170;
  stage.setFraming({ room: { left: Math.round(col.right) + 24, top: 96, right: window.innerWidth - 24, bottom: Math.round(bottom) }, fill: 0.7 });
}

function useTint(folder: string | null, opened: Opened | null, goal: GoalAnswer | null, detached: boolean, dim: boolean, time: number | null, run: number | null = null, onShown?: (i: number | null) => void): number | null {
  const L = useStageLayer("run-e1");
  const { t, tx, locale } = useSettings();
  const [tinted, setTinted] = useState<TintedScene | null>(null);
  const framed = useRef(false);
  // framed again when the window or the scale plaque changes size (its slider arrives after the first answer)
  useEffect(() => {
    if (!framed.current) return;
    let last = "";
    const again = () => {
      const l = document.querySelector(".stage-legend")?.getBoundingClientRect();
      const key = `${window.innerWidth}x${window.innerHeight}|${l ? Math.round(l.top) : 0}`;
      if (key === last) return;
      last = key;
      frameAnswer();
    };
    const legend = document.querySelector(".stage-legend");
    const ro = legend ? new ResizeObserver(again) : null;
    if (legend) ro!.observe(legend);
    window.addEventListener("resize", again);
    return () => {
      ro?.disconnect();
      window.removeEventListener("resize", again);
    };
  }, [tinted !== null]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!folder || !opened || !goal) return;
    let dead = false;
    const body = goal.bodies.find((b) => b.body === goal.value_body) ?? goal.bodies[0];
    const min = goal.limit.judged?.compare === "min";
    // the moment of the extreme; a scrubber through the part sets its own moment
    const at = time ?? (min ? body?.min_at_s : body?.max_at_s);
    api.call<TintedScene>("result.scene", { folder: opened.run_folder ?? folder, quantity: goal.quantity, ...(at !== undefined && run === null ? { time: at } : {}), ...(run !== null ? { run } : {}) }).then(
      (r) => {
        if (dead) return;
        if (stage.getMode() !== "parts") stage.setMode("parts");
        stage.setBodies(stageBodies(r.scene.bodies, {}));
        setTinted(r);
        const du = unitOf(goal);
        // a many-run study's runs share one scale (range_all), so a picked run's colour compares with the others
        const rg = r.run && r.range_all && r.range_all.min !== null && r.range_all.max !== null ? r.range_all : r.range;
        // the plaque says what the colour is and at which moment
        const label = typeof r.t === "number" ? t("run.e1.scale.at", { quantity: qname(goal.quantity), t: moment(r.t, locale) }) : qname(goal.quantity);
        if (rg.min !== null && rg.max !== null) stage.setValueScale({ min: toShown(rg.min, du), max: toShown(rg.max, du), unit: du.unit, label });
        const v = min ? body?.min : body?.max;
        // the place of the extreme where the service gives one (a point, with its ties), else the body
        const ex = body?.extreme ?? r.scene.bodies.find((b) => b.name === body?.body)?.tint?.extreme ?? null;
        // at the extreme's moment: the extreme; at a moment the scrubber chose: the value there, then
        const there = time !== null ? r.scene.bodies.find((b) => b.name === body?.body)?.tint?.value ?? null : null;
        const words =
          time !== null
            ? there === null
              ? moment(time, locale)
              : `${num(there, du, locale)} · ${moment(time, locale)}`
            : v === undefined
              ? ""
              : `${t(min ? "run.e1.lowest" : "run.e1.highest")} ${num(v, du, locale)} · ${moment(at ?? 0, locale)}`;
        const ties = ex && typeof ex.ties === "number" && ex.ties > 1 ? ` · ${t("run.e1.ties", { n: ex.ties })}` : "";
        // a many-run study: the part is one run's, named by what it had set (the headline's unless another was picked)
        const fig = opened.study_result?.figure;
        const pt = r.run && fig && fig.kind === "grid" ? fig.points[r.run.index] : null;
        onShown?.(r.run ? r.run.index : null);
        if (pt) {
          const here = r.scene.bodies.find((b) => b.name === body?.body)?.tint?.value ?? null;
          L.markers(body ? [{ body: body.body, kind: "label", text: `${pointWords(pt, tx, locale)}${here === null ? "" : ` · ${num(here, unitOf(goal), locale)}`}` }] : null);
          if (!framed.current) frameAnswer();
          framed.current = true;
          return;
        }
        L.markers(
          body && v !== undefined
            ? ex && Array.isArray(ex.at_m) && ex.at_m.length === 3
              ? [{ body: body.body, kind: "point", at: ex.at_m as [number, number, number], text: words + ties }]
              : [{ body: body.body, kind: "label", text: words }]
            : null,
        );
        // the system on the right, a witness to the answer: in the room the column leaves (framed once)
        if (!framed.current) frameAnswer();
        framed.current = true;
      },
      () => undefined,
    );
    return () => {
      dead = true;
    };
  }, [folder, opened, goal, detached, time, run]); // eslint-disable-line react-hooks/exhaustive-deps

  // each body takes its value's colour; with the Detail drawer open the system steps back behind its glass
  useEffect(() => {
    if (!tinted) return;
    const styles: Record<string, BodyStyle> = {};
    // (the colour leaves too: a saturated body behind the drawer's glass would cost its text its contrast)
    const du = goal ? unitOf(goal) : null;
    for (const b of tinted.scene.bodies) {
      // where the part has a profile of this quantity, its colour runs along it (in the unit shown)
      const pf = du ? profileOf(b as TintBody) : null;
      const profile = pf && du ? { values: pf.values.map((v) => (v === null ? null : toShown(v, du))), widths: pf.widths, along: pf.along, from: pf.from, fromEnd: pf.from_end ?? null } : null;
      styles[b.name] = dim ? { value: null, emphasis: 0.25 } : b.tint && b.tint.value !== null && du ? { value: toShown(b.tint.value, du), profile } : { emphasis: 0.35 };
    }
    L.style(styles);
  }, [tinted, dim]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(
    () => () => {
      stage.setValueScale(null);
      stage.setFraming(null);
    },
    [],
  );
  return tinted && typeof tinted.t === "number" ? tinted.t : null;
}

/* ------------------------------------------------------------ links: Explore, Record, the report */

function Links({ folder, detached, ran }: { folder: string; detached: boolean; ran: string | null }) {
  const { t } = useSettings();
  const flow = useFlow();
  return (
    <div className="run-links">
      <div className="run-links-row">
        <button type="button" className="run-link" onClick={() => requestRecord({ folder, detached })}>
          {t("run.e1.record")}
        </button>
        <button type="button" className="run-link" onClick={() => toBeyond(flow, "compare", folder)}>
          {t("run.e1.compare")}
        </button>
        {ran ? <span className="run-sub num run-ran">{t("run.e1.ran", { time: ran })}</span> : null}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------ the Detail drawer */

function AnswerDetail({ opened, goal }: { opened: Opened; goal: GoalAnswer }) {
  const { t, tx, locale } = useSettings();
  const du = unitOf(goal);
  // full precision here: the catalogue's own figure, and the unit shown beside it
  const full = (v: number) => `${catalogue(v, du, locale, 12)}${du.unit !== du.catalogue ? ` (${shown(v, du, locale, "value", 8)})` : ""}`;
  const row = verdictRow(goal);
  const sr = opened.study_result;
  return (
    <>
      {goal.assumptions?.length ? (
        <section className="facts-section run-dsec">
          <p className="facts-title">{t("run.e1.d.stands")}</p>
          <ul className="run-lines-list">
            {goal.assumptions.map((x, i) => (
              <li key={i}>{tx(x)}</li>
            ))}
          </ul>
        </section>
      ) : null}
      <TrustList trust={opened.trust} />
      <section className="facts-section run-dsec">
        <p className="facts-title">{t("run.e1.d.goal")}</p>
        <dl className="facts">
          <Fact k={t("run.e1.d.goal_is")} v={tx(goal.line ?? goal.describe)} />
          {goal.limit.judged ? <Fact k={t("run.e1.d.judged")} v={`${judgedBy(goal, t, tx).replace(/:$/, "")} — ${tx(goal.limit.judged.describe)}`} /> : null}
          {goal.limit.judged?.source ? <Fact k={t("run.e1.d.limit_source")} v={tx(goal.limit.judged.source)} /> : null}
          {goal.limit.shown.map((s, i) => (
            <Fact key={i} k={t("run.e1.d.shown")} v={`${s.source}: ${tx(s.describe)}`} />
          ))}
          {goal.limit.said ? <Fact k={t("run.e1.d.said")} v={tx(goal.limit.said)} /> : null}
          {row?.verdict ? <Fact k={t("run.e1.d.verdict")} v={tx(row.verdict.words)} /> : null}
          {goal.crossing && "refused" in goal.crossing ? <Fact k={t("run.e1.d.crossing")} v={tx(goal.crossing.refused)} /> : null}
          {goal.crossing && !("refused" in goal.crossing) ? <Fact k={t("run.e1.d.crossing")} v={goal.crossing.never ? (goal.crossing.words ? tx(goal.crossing.words) : t("run.e1.d.never")) : `${moment(goal.crossing.at_s, locale)} (${formatValue(goal.crossing.at_s, locale, 8)} s), ${goal.crossing.body}`} /> : null}
        </dl>
      </section>
      {goal.bodies.map((b) => (
        <section key={b.body} className="facts-section run-dsec">
          <p className="facts-title">{b.body}</p>
          {b.missing ? <p className="facts-empty">{tx(b.missing)}</p> : null}
          <dl className="facts">
            {b.signal ? <Fact k={t("run.e1.d.signal")} v={b.signal} mono /> : null}
            {b.final !== undefined ? <Fact k={t("run.e1.d.final")} v={full(b.final)} mono /> : null}
            {b.max !== undefined ? <Fact k={t("run.e1.d.max")} v={`${full(b.max)} · ${moment(b.max_at_s ?? 0, locale)}`} mono /> : null}
            {b.min !== undefined ? <Fact k={t("run.e1.d.min")} v={`${full(b.min)} · ${moment(b.min_at_s ?? 0, locale)}`} mono /> : null}
            {b.time_beyond_s !== undefined && b.time_beyond_s !== null ? <Fact k={t("run.e1.d.beyond")} v={moment(b.time_beyond_s, locale)} mono /> : null}
            {b.extreme ? <Fact k={t("run.e1.d.extreme")} v={[b.extreme.at_m ? `(${b.extreme.at_m.map((x) => formatValue(x, locale, 4)).join(", ")}) m` : b.extreme.along !== undefined && b.extreme.along !== null ? `${formatValue(b.extreme.along, locale, 3)} ${t("run.e1.d.along")}` : "", b.extreme.ties && b.extreme.ties > 1 ? t("run.e1.ties", { n: b.extreme.ties }) : ""].filter(Boolean).join(" · ")} mono /> : null}
            {b.waiting_samples ? <Fact k={t("run.e1.d.waiting")} v={String(b.waiting_samples)} mono /> : null}
            {b.held_from_s !== undefined && b.held_from_s !== null ? <Fact k={t("run.e1.d.held")} v={moment(b.held_from_s, locale)} mono /> : null}
          </dl>
          {b.account?.length ? (
            <ul className="run-account">
              {b.account.map((a, i) => (
                <li key={i}>
                  <span className="run-account-w">{tx(a.what)}</span> {tx(a.said)}
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      ))}
      {sr ? (
        <section className="facts-section run-dsec">
          <p className="facts-title">{t("run.e1.d.study")}</p>
          <ul className="run-lines-list">
            {sr.summary.map((s, i) => (
              <li key={i}>{tx(s)}</li>
            ))}
          </ul>
        </section>
      ) : null}
      {opened.said.length ? (
        <section className="facts-section run-dsec">
          <p className="facts-title">{t("run.e1.d.reading")}</p>
          <ul className="run-lines-list">
            {opened.said.map((s, i) => (
              <li key={i}>{tx(s)}</li>
            ))}
          </ul>
        </section>
      ) : null}
      {Object.entries(opened.account ?? {}).some(([, v]) => v.length) ? (
        <section className="facts-section run-dsec">
          <p className="facts-title">{t("run.e1.d.compile")}</p>
          <ul className="run-lines-list">
            {Object.values(opened.account)
              .flat()
              .map((s: Txt, i) => (
                <li key={i}>{tx(s)}</li>
              ))}
          </ul>
        </section>
      ) : null}
      <section className="facts-section run-dsec">
        <p className="facts-title">{t("run.e1.d.record")}</p>
        <dl className="facts">
          <Fact k={t("run.e1.d.folder")} v={opened.folder} mono />
          <Fact k={t("run.e1.d.saved_at")} v={opened.record.saved_at} mono />
          <Fact k={t("run.e1.d.digest")} v={opened.record.study_digest} mono />
          <Fact k={t("run.e1.d.samples")} v={`${opened.samples}${opened.t_end_s !== null ? ` · ${moment(opened.t_end_s, locale)}` : ""}`} mono />
        </dl>
        <p className="facts-empty">{tx(opened.live_series)}</p>
      </section>
    </>
  );
}

function Fact({ k, v, mono }: { k: string; v: string; mono?: boolean }) {
  return (
    <div className="fact">
      <dt>{k}</dt>
      <dd className={mono ? "num fact-code" : undefined}>{v}</dd>
    </div>
  );
}
