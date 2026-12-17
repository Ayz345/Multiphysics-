/**
 * E1's one figure, by study type:
 *   transient / steady / event / lifetime  the goal's trace with the limit line
 *                                          (crossing marked or "never"; the
 *                                          extreme marked; waiting band, held dash)
 *   map              family of points (one input) / heat map (two inputs)
 *   sensitivity      tornado          screen    ranked bars
 *   uncertainty      histogram, with the core's own caution lines
 *   bound            corner table     compare   side by side
 *   design_point / optimise / calibrate   answer against the input
 *   converge         value against resolution, with the band
 *   regression       the core's difference lines
 * On arrival from a live run (D -> E) the trace draws once and the verdict
 * colour spreads from the limit line.
 */
import { motion } from "motion/react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type Txt } from "../../api";
import { useSettings } from "../../app/settings";
import { EmptyState, ErrorState, formatValue, HeatMap, Histogram, LineChart, LoadingState, Tornado, type ChartGeometry, type Region, type Series } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { moment, targetName } from "./format";
import { num, readableLabel, unitOf, verdictRow, pointWords } from "./sentence";
import { timeUnit, toShown } from "./units";
import type { MessageKey } from "../../i18n";
import type { Figure as Fig, GoalAnswer, Opened, SeriesOut, SignalInfo } from "./types";
import { qname } from "./names";

const HEIGHT = 188;

export function Figure({ opened, goal, arrival, signals, height, run = null, onRun }: { opened: Opened; goal: GoalAnswer; arrival: boolean; signals: SignalInfo[] | null; height?: number; run?: number | null; onRun?: (i: number) => void }) {
  const fig = opened.study_result?.figure ?? { kind: "single" as const };
  const { t } = useSettings();
  switch (fig.kind) {
    case "single":
      return <Trace opened={opened} goal={goal} arrival={arrival} signals={signals} height={height ?? HEIGHT} />;
    case "grid":
      return <Grid fig={fig} goal={goal} run={run} onRun={onRun} />;
    case "corners":
      return <Corners fig={fig} goal={goal} />;
    case "tornado":
      return <TornadoFig fig={fig} goal={goal} />;
    case "histogram":
      return <HistogramFig fig={fig} goal={goal} opened={opened} />;
    case "pairs":
      return <Pairs fig={fig} goal={goal} />;
    case "ranking":
      return <Ranking fig={fig} goal={goal} />;
    case "search":
      return <Search fig={fig} goal={goal} opened={opened} />;
    case "ladders":
      return <Ladders fig={fig} goal={goal} />;
    case "differences":
      return <Lines lines={fig.lines} />;
    default:
      return <EmptyState text={t("run.e1.no_figure")} />;
  }
}

/* ------------------------------------------------------------ the trace */

type SeriesState = { state: "loading" } | { state: "error"; message: string } | { state: "ready"; series: SeriesOut[] };

function Trace({ opened, goal, arrival, signals, height }: { opened: Opened; goal: GoalAnswer; arrival: boolean; signals: SignalInfo[] | null; height: number }) {
  const { t, tx, locale } = useSettings();
  const m = useMotionPresets();
  const names = useMemo(() => goal.bodies.map((b) => b.signal).filter((s): s is string => !!s), [goal]);
  const [data, setData] = useState<SeriesState>({ state: "loading" });
  const [geo, setGeo] = useState<ChartGeometry | null>(null);

  const load = useCallback(async () => {
    if (!names.length) return setData({ state: "ready", series: [] });
    setData({ state: "loading" });
    try {
      const r = await api.call<{ series: SeriesOut[] }>("result.series", { folder: opened.run_folder ?? opened.folder, signals: names, max_points: 600 });
      setData({ state: "ready", series: r.series });
    } catch (e) {
      setData({ state: "error", message: e instanceof Error ? e.message : String(e) });
    }
  }, [names, opened.run_folder, opened.folder]);
  useEffect(() => {
    void load();
  }, [load]);

  const judged = goal.limit.judged;
  const verdict = goal.passed === true ? "pass" : goal.passed === false ? "fail" : null;
  const du = useMemo(() => unitOf(goal), [goal]);
  const ready = data.state === "ready" ? data.series.filter((s) => !s.refused && s.t.length) : [];
  // time in the unit the run's length reads in (never seconds in the tens of thousands)
  const tu = useMemo(() => timeUnit(opened.t_end_s ?? ready[0]?.t[ready[0].t.length - 1] ?? 0), [data, opened.t_end_s]); // eslint-disable-line react-hooks/exhaustive-deps
  const X = (sec: number) => sec / tu.seconds;
  const limit = useMemo(() => (judged ? { value: toShown(judged.value, du), sense: judged.compare === "min" ? ("not_below" as const) : ("not_above" as const) } : null), [judged, du]);
  // the band before a signal's first answer: the x axis starts at 0 so it shows
  const series: Series[] = useMemo(
    () =>
      ready.map((s) => {
        const body = goal.bodies.find((b) => b.signal === s.name)?.body ?? s.name;
        const lead = s.waiting && s.t[0] > 0;
        const t = s.t.map((x) => x / tu.seconds);
        const v = s.v.map((x) => (x === null ? null : toShown(x, du)));
        return { label: body, t: lead ? [0, ...t] : t, v: lead ? [null, ...v] : v, heldFrom: s.held_from_s === null ? null : s.held_from_s / tu.seconds };
      }),
    [data, tu, du], // eslint-disable-line react-hooks/exhaustive-deps
  );
  // one shared x for every body (uPlot aligns on the first series' t): the core samples every signal on one clock
  const regions: Region[] = useMemo(() => ready.filter((s) => s.waiting && s.waiting_until_s).map((s) => ({ from: 0, to: (s.waiting_until_s as number) / tu.seconds, kind: "waiting" as const })), [data, tu]); // eslint-disable-line react-hooks/exhaustive-deps
  const label = (signals ?? []).find((x) => x.name === (goal.bodies.find((b) => b.body === goal.value_body) ?? goal.bodies[0])?.signal)?.label;
  const onGeometry = useCallback((g: ChartGeometry) => setGeo((p) => (p && p.left === g.left && p.top === g.top && p.width === g.width && p.height === g.height ? p : g)), []);

  const row = verdictRow(goal);
  const peakBody = goal.bodies.find((b) => b.body === goal.value_body) ?? goal.bodies[0];
  const extremeAt = judged?.compare === "min" ? peakBody?.min_at_s : peakBody?.max_at_s;
  const extremeV = judged?.compare === "min" ? peakBody?.min : peakBody?.max;
  const crossing = goal.crossing && !("refused" in goal.crossing) && !goal.crossing.never ? goal.crossing : null;
  const never = goal.crossing && !("refused" in goal.crossing) && goal.crossing.never ? goal.crossing : null;
  const withheld = (signals ?? []).filter((s) => s.withheld && goal.bodies.some((b) => b.signal === s.name || (s.kind === "withheld" && s.name.includes(goal.quantity))));
  const missing = goal.bodies.filter((b) => b.missing);
  const held = ready.find((s) => s.held_from_s !== null);
  const waiting = ready.find((s) => s.waiting);

  if (data.state === "loading") return <div className="run-fig run-fig-wait"><LoadingState label={t("run.e1.trace.loading")} /></div>;
  if (data.state === "error") return <div className="run-fig"><ErrorState title={t("run.e1.trace.error")} detail={data.message} retryLabel={t("state.retry")} onRetry={() => void load()} /></div>;
  if (!series.length) {
    return (
      <div className="run-fig run-fig-wait">
        {[...withheld.map((s) => s.withheld as Txt), ...missing.map((b) => b.missing as Txt)].map((x, i) => (
          <p key={i} className="run-withheld">{tx(x)}</p>
        ))}
        {!withheld.length && !missing.length ? <EmptyState text={t("run.e1.no_trace")} /> : null}
      </div>
    );
  }
  const reveal = arrival && !m.reduce;
  const colour = verdict === "pass" ? "var(--pass)" : "var(--fail)";
  return (
    <div className="run-fig">
      <motion.div
        className="run-trace"
        initial={reveal ? { clipPath: "inset(0 100% 0 0)" } : false}
        animate={{ clipPath: "inset(0 0% 0 0)", transition: { duration: 1.1, ease: [0.45, 0, 0.2, 1] } }}
      >
        <LineChart series={series} limit={limit} regions={regions} unit={du.unit} xLabel={t("run.e1.time_in", { unit: t(`run.t.${tu.unit}` as MessageKey) })} height={height} verdict={verdict} onGeometry={onGeometry} />
        {geo ? (
          <div className="run-marks" style={{ left: geo.left, top: geo.top, width: geo.width, height: geo.height }} aria-hidden="true">
            {limit && verdict && reveal ? (
              <span className="run-spread-clip">
                <motion.span
                  className="run-spread"
                  style={{ top: geo.y(limit.value), background: `linear-gradient(to bottom, transparent, ${colour} 50%, transparent)` }}
                  initial={{ scaleY: 0, opacity: 0 }}
                  animate={{ scaleY: [0, 1, 1.1], opacity: [0, 0.42, 0], transition: { duration: 1.6, delay: 0.95, ease: "easeOut" } }}
                />
              </span>
            ) : null}
            {crossing ? (
              <span className={`run-mark run-mark-cross ${geo.x(X(crossing.at_s)) > geo.width - 130 ? "is-left" : ""}`} style={{ left: geo.x(X(crossing.at_s)) }}>
                <span className="run-mark-label num">{t("run.e1.mark.cross", { time: moment(crossing.at_s, locale) })}</span>
              </span>
            ) : null}
            {extremeAt !== undefined && extremeV !== undefined ? (
              <span className="run-mark-dot" style={{ left: geo.x(X(extremeAt)), top: geo.y(toShown(extremeV, du)) }} title={`${num(extremeV, du, locale)} · ${moment(extremeAt, locale)}`} />
            ) : null}
          </div>
        ) : null}
      </motion.div>
      <p className="run-fig-legend">
        {series.length > 1 ? <span>{series.map((s) => s.label).join(" · ")}</span> : <span title={label ? tx(label) : undefined}>{goal.where.length ? t("run.e1.goal", { quantity: qname(goal.quantity), where: goal.where.join(", ") }) : qname(goal.quantity)}</span>}
        {never ? <span className="run-fig-flag">{t("run.e1.mark.never", { time: never.through_s === null ? "–" : moment(never.through_s, locale) })}</span> : null}
        {waiting ? <span className="run-fig-flag">{t("run.e1.flag.waiting", { n: waiting.waiting, time: moment(waiting.waiting_until_s ?? 0, locale) })}</span> : null}
        {held ? <span className="run-fig-flag">{t("run.e1.flag.held", { time: moment(held.held_from_s as number, locale) })}</span> : null}
        {row?.time_beyond_s ? <span className="run-fig-flag">{t("run.e1.beyond", { time: moment(row.time_beyond_s, locale) })}</span> : null}
        {/* how many samples the curve draws is a Detail matter, not the caption's */}
      </p>
      {withheld.length ? (
        <p className="run-withheld">
          {withheld.map((s) => tx(s.withheld as Txt)).join(" ")}
        </p>
      ) : null}
    </div>
  );
}

/* ------------------------------------------------------------ many-run figures */

function Grid({ fig, goal, run, onRun }: { fig: Extract<Fig, { kind: "grid" }>; goal: GoalAnswer; run: number | null; onRun?: (i: number) => void }) {
  const du = unitOf(goal);
  const { t, tx, locale } = useSettings();
  // the axis and the points in the words of what varied ("Heating power (W)"), not its id
  const info = fig.target_info?.[0];
  const xName = info?.label ? `${tx(info.label)}${info.unit ? ` (${info.unit})` : ""}` : readableLabel(targetName(fig.targets[0] ?? ""));
  const pts = fig.points;
  const series = useMemo<Series[]>(() => {
    if (fig.targets.length !== 1) return [];
    const ok = pts.filter((p) => p.values[goal.goal] !== null && p.values[goal.goal] !== undefined).sort((a, b) => a.assignments[fig.targets[0]] - b.assignments[fig.targets[0]]);
    return [{ label: goal.quantity, t: ok.map((p) => p.assignments[fig.targets[0]]), v: ok.map((p) => toShown(p.values[goal.goal] as number, du)) }];
  }, [fig, goal, pts]);
  if (fig.targets.length === 1) {
    return (
      <div className="run-fig">
        <LineChart series={series} unit={du.unit} xLabel={xName} height={HEIGHT} />
        {/* each run by what it had set; a click shows that run on the part (the headline's first) */}
        <ul className="run-points num">
          {pts.map((p, i) => (
            <li key={p.label}>
              <button type="button" className={`run-point ${run === i ? "is-shown" : ""}`} onClick={onRun ? () => onRun(i) : undefined} disabled={!onRun} aria-pressed={run === i}>
                <span>{pointWords(p, tx, locale)}</span>
                <span>{p.ok ? num(p.values[goal.goal], du, locale) : t("run.e1.run_failed")}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    );
  }
  if (fig.targets.length === 2) {
    const [a, b] = fig.targets;
    const xs = [...new Set(pts.map((p) => p.assignments[a]))].sort((p, q) => p - q);
    const ys = [...new Set(pts.map((p) => p.assignments[b]))].sort((p, q) => p - q);
    const z = ys.map((y) => xs.map((x) => pts.find((p) => p.assignments[a] === x && p.assignments[b] === y)?.values[goal.goal] ?? null));
    return (
      <div className="run-fig">
        <HeatMap z={z.map((r) => r.map((v) => (v === null ? null : toShown(v, du))))} xLabel={`${readableLabel(targetName(a))}: ${xs.map((x) => formatValue(x, locale, 4)).join(", ")}`} yLabel={readableLabel(targetName(b))} unit={du.unit} height={HEIGHT - 40} />
      </div>
    );
  }
  return <Table rows={pts.map((p) => [p.label, p.ok ? num(p.values[goal.goal], du, locale) : t("run.e1.run_failed")])} />;
}

function Corners({ fig, goal }: { fig: Extract<Fig, { kind: "corners" }>; goal: GoalAnswer }) {
  const du = unitOf(goal);
  const { t, locale } = useSettings();
  const worst = fig.worst?.[goal.goal];
  return (
    <div className="run-fig">
      <table className="run-table num">
        <thead>
          <tr>
            {fig.targets.map((x) => (
              <th key={x}>{readableLabel(targetName(x))}</th>
            ))}
            <th>{qname(goal.quantity)}</th>
          </tr>
        </thead>
        <tbody>
          {fig.points.map((p) => (
            <tr key={p.label} className={worst?.label === p.label ? "is-worst" : ""}>
              {fig.targets.map((x) => (
                <td key={x}>{formatValue(p.assignments[x], locale, 5)}</td>
              ))}
              <td>
                {p.ok ? num(p.values[goal.goal], du, locale) : t("run.e1.run_failed")}
                {worst?.label === p.label ? <span className="run-tag">{t("run.e1.worst")}</span> : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function TornadoFig({ fig, goal }: { fig: Extract<Fig, { kind: "tornado" }>; goal: GoalAnswer }) {
  const du = unitOf(goal);
  const { t } = useSettings();
  if (fig.goal !== goal.goal) return <EmptyState text={t("run.e1.first_goal_only")} />;
  const rows = fig.bars.filter((b) => b.low && b.high).map((b) => ({ label: readableLabel(b.name), low: toShown(b.low!.value, du), high: toShown(b.high!.value, du) }));
  if (!rows.length || fig.reference === null) return <EmptyState text={t("run.e1.no_figure")} />;
  return (
    <div className="run-fig run-fig-pad">
      <Tornado rows={rows} base={toShown(fig.reference, du)} unit={du.unit} />
    </div>
  );
}

function HistogramFig({ fig, goal, opened }: { fig: Extract<Fig, { kind: "histogram" }>; goal: GoalAnswer; opened: Opened }) {
  const du = unitOf(goal);
  const { t } = useSettings();
  const samples = (fig.samples[goal.goal] ?? []).filter((x): x is number => x !== null && Number.isFinite(x)).map((x) => toShown(x, du));
  // how many samples came back, and whether they say anything about the tails: one calm line
  const sm = opened.study_result?.sampling?.goals.find((x) => x.goal === goal.goal) ?? null;
  const threshold = opened.study_result?.sampling?.threshold?.tails ?? 100;
  const bad = sm ? (Array.isArray(sm.invalid) ? sm.invalid.length : Number(sm.invalid) || 0) + (sm.not_returned || 0) : 0;
  const caution = !sm
    ? null
    : sm.withheld
      ? t("run.e1.sampling.withheld", { valid: sm.valid, requested: sm.requested })
      : bad
        ? t("run.e1.sampling.missing", { valid: sm.valid, requested: sm.requested })
        : sm.few_for_tails
          ? t("run.e1.sampling.few", { valid: sm.valid, threshold })
          : t("run.e1.sampling.ok", { valid: sm.valid });
  return (
    <div className="run-fig">
      {samples.length >= 2 ? <Histogram samples={samples} bins={Math.max(4, Math.min(16, Math.round(Math.sqrt(samples.length) * 2)))} unit={du.unit} limit={goal.limit.judged ? toShown(goal.limit.judged.value, du) : null} height={HEIGHT - 20} /> : <EmptyState text={t("run.e1.too_few")} />}
      {caution ? <p className="run-caution">{caution}</p> : null}
    </div>
  );
}

function Pairs({ fig, goal }: { fig: Extract<Fig, { kind: "pairs" }>; goal: GoalAnswer }) {
  const du = unitOf(goal);
  const { locale } = useSettings();
  const p = fig.pairs.find((x) => x.goal === goal.goal);
  if (!p) return null;
  const vals = [p.A.value, p.B.value].filter((v): v is number => v !== null);
  const hi = Math.max(...vals.map(Math.abs), 1e-12);
  return (
    <div className="run-fig run-pairs">
      {[p.A, p.B].map((side, i) => (
        <div key={i} className="run-pair">
          <span className="run-pair-k">{side.label}</span>
          <span className="run-pair-bar" aria-hidden="true">
            <span style={{ width: `${side.value === null ? 0 : (Math.abs(side.value) / hi) * 100}%` }} className={i ? "is-b" : ""} />
          </span>
          <span className="run-pair-v num">{num(side.value, du, locale)}</span>
        </div>
      ))}
      <p className="run-pair-d num">
        {p.difference === null ? "–" : `${p.difference >= 0 ? "+" : "−"}${num(Math.abs(p.difference), du, locale, "delta")}`}
        {p.percent !== null ? <span className="run-sub"> · {`${p.percent >= 0 ? "+" : "−"}${formatValue(Math.abs(p.percent), locale, 3)} %`}</span> : null}
      </p>
    </div>
  );
}

function Ranking({ fig, goal }: { fig: Extract<Fig, { kind: "ranking" }>; goal: GoalAnswer }) {
  const du = unitOf(goal);
  const { t, locale } = useSettings();
  const span = Math.max(...fig.ranked.map((r) => Math.abs(r.change ?? 0)), 1e-12);
  return (
    <div className="run-fig run-rank">
      {fig.ranked.slice(0, 7).map((r) => (
        <div key={r.label} className="run-rank-row">
          <span className="run-rank-k">{r.label}</span>
          <span className="run-pair-bar" aria-hidden="true">
            <span style={{ width: `${r.change === null ? 0 : (Math.abs(r.change) / span) * 100}%` }} />
          </span>
          <span className="num run-rank-v">{r.ok ? (r.change === null ? "–" : `${r.change >= 0 ? "+" : "−"}${num(Math.abs(r.change), du, locale, "delta")}`) : t("run.e1.run_failed")}</span>
          {!r.ok && r.error ? <span className="run-rank-why">{r.error}</span> : null}
        </div>
      ))}
    </div>
  );
}

function Search({ fig, goal, opened }: { fig: Extract<Fig, { kind: "search" }>; goal: GoalAnswer; opened: Opened }) {
  const du = unitOf(goal);
  const { locale } = useSettings();
  const target = opened.study_result?.vary[0]?.target ?? Object.keys(fig.points[0]?.assignments ?? {})[0];
  const series = useMemo<Series[]>(() => {
    const ok = fig.points.filter((p) => p.ok && p.max !== null && target in p.assignments).sort((a, b) => a.assignments[target] - b.assignments[target]);
    return [{ label: goal.quantity, t: ok.map((p) => p.assignments[target]), v: ok.map((p) => toShown(p.max as number, du)) }];
  }, [fig, goal, target]);
  const limit = useMemo(() => (goal.limit.judged ? { value: toShown(goal.limit.judged.value, du), sense: goal.limit.judged.compare === "min" ? ("not_below" as const) : ("not_above" as const) } : null), [goal, du]);
  if (!target || series[0].t.length < 2) return <Table rows={fig.points.map((p) => [p.label, num(p.max, du, locale)])} />;
  return (
    <div className="run-fig">
      <LineChart series={series} limit={limit} unit={du.unit} xLabel={readableLabel(targetName(target))} height={HEIGHT} />
    </div>
  );
}

function Ladders({ fig, goal }: { fig: Extract<Fig, { kind: "ladders" }>; goal: GoalAnswer }) {
  const du = unitOf(goal);
  const { t, locale } = useSettings();
  const est = fig.estimates.find((e) => e.quantity === goal.quantity) ?? fig.estimates[0];
  const ladder = est?.ladders[0];
  const series = useMemo<Series[]>(() => (ladder ? [{ label: goal.quantity, t: ladder.levels, v: ladder.values.map((v) => (v === null ? null : toShown(v, du))) }] : []), [ladder, goal.quantity, du]);
  if (!est || !ladder) return <EmptyState text={t("run.e1.no_figure")} />;
  return (
    <div className="run-fig">
      <LineChart series={series} unit={du.unit} xLabel={readableLabel(targetName(ladder.target))} height={HEIGHT - 24} />
      <p className="run-fig-legend num">
        <span>{t("run.e1.extrapolated", { value: num(ladder.extrapolated, du, locale), band: num(ladder.band, du, locale, "delta") })}</span>
      </p>
    </div>
  );
}

function Lines({ lines }: { lines: (string | Txt)[] }) {
  const { tx } = useSettings();
  return (
    <div className="run-fig run-lines">
      {lines.map((l, i) => (
        <p key={i}>{typeof l === "string" ? l : tx(l)}</p>
      ))}
    </div>
  );
}

function Table({ rows }: { rows: string[][] }) {
  return (
    <div className="run-fig">
      <table className="run-table num">
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((c, k) => (
                <td key={k}>{c}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
