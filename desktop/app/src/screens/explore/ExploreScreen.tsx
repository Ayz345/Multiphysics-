/**
 * E2 Explore: one time bar along the bottom that
 * everything follows; the stage in the centre with the run's bodies tinted by
 * a chosen quantity at the bar's time; the signals on the left; the chosen
 * traces on the right. Components appear by the kind of output present.
 */
import { useEffect, useMemo, useState } from "react";
import { useSettings } from "../../app/settings";
import { useDetail } from "../../app/shell";
import { isPlain, lastRule, seriesOf, useRun, type RunData } from "./data";
import { useClock } from "./clock";
import { fmtNum, fmtStamp, shown } from "./format";
import { useSay } from "./say";
import { Value } from "./Value";
import { RunStateCard, useExploreShell } from "./RunGate";
import { SignalList, type EventRow } from "./SignalList";
import { useRunStage } from "./stageTint";
import { useStageLayer } from "../../stage/layers";
import { TimeBar, type BarMark, type BarRegion } from "./TimeBar";
import { TracePanel } from "./TracePanel";
import { Contents } from "./Contents";

/**
 * `start: "contents"` (the Answer page's "Open all data"; for development also
 * the query's `&all`): land on the run's contents, nothing chosen yet.
 */
export function ExploreScreen({ folder, onBack, start }: { folder: string; onBack?: () => void; start?: "contents" | "answer" }) {
  const load = useRun(folder);
  useExploreShell(load.state === "ready" ? load.run.sentence : null, onBack, "e2");
  if (load.state !== "ready") return <RunStateCard load={load} folder={folder} />;
  const all = start === "contents" || (start === undefined && typeof location !== "undefined" && new URLSearchParams(location.search).has("all"));
  return <Explore run={load.run} contentsFirst={all} />;
}

function Explore({ run, contentsFirst }: { run: RunData; contentsFirst: boolean }) {
  const { t, tx, locale } = useSettings();
  // the clock starts where the answer is: the goal's worst moment (the end when the record names none)
  const g0 = run.open.goals[0];
  const b0 = g0?.bodies.find((b) => b.body === g0.value_body) ?? g0?.bodies[0];
  const clock = useClock(run.t0, run.t1, (g0?.reduce === "min" ? b0?.min_at_s : b0?.max_at_s) ?? run.t1);
  const say = useSay(run);
  const tf = say.tf;

  // what can tint a body: a quantity with a per-body signal and a unit
  const quantities = useMemo(() => {
    const qs: string[] = [];
    for (const s of run.signals) if (s.body && s.unit && s.kind === "scalar" && s.quantity && !qs.includes(s.quantity) && s.recorded !== false) qs.push(s.quantity);
    const goalQ = run.open.goals[0]?.quantity;
    if (goalQ && qs.includes(goalQ)) qs.splice(qs.indexOf(goalQ), 1), qs.unshift(goalQ);
    return qs;
  }, [run.signals, run.open.goals]);
  const [quantity, setQuantity] = useState<string | null>(quantities[0] ?? null);
  const qUnit = run.signals.find((s) => s.quantity === quantity && s.unit)?.unit ?? "";
  const qGoal = run.open.goals.find((g) => g.quantity === quantity && g.reduce);
  const { scene, error: sceneError } = useRunStage(run.folder, quantity, clock.t, say.quantity(quantity), qUnit, t("explore.unit.none"), qGoal?.reduce);

  // the goal's signals are chosen to begin with; with nothing chosen (or from "Open all data") the run's contents show
  const [chosen, setChosen] = useState<string[]>(() => {
    if (contentsFirst) return [];
    const g = run.open.goals[0];
    return g ? g.bodies.map((b) => b.signal).filter((n): n is string => !!n) : [];
  });
  const [contents, setContents] = useState(contentsFirst);
  const showContents = contents || chosen.length === 0;
  const toggle = (name: string) => setChosen((p) => (p.includes(name) ? p.filter((n) => n !== name) : [...p, name]));
  // while the contents cover the stage, the bodies and their legend step out of sight (colour only where it is data)
  const hide = useStageLayer("explore-contents");
  useEffect(() => {
    hide.style(showContents ? Object.fromEntries(run.signals.map((s) => [s.body ?? "", { hidden: true }]).concat((scene?.scene.bodies ?? []).map((b) => [b.name, { hidden: true }]))) : null);
    if (showContents) document.documentElement.dataset.exploreContents = "1";
    else delete document.documentElement.dataset.exploreContents;
    return () => {
      delete document.documentElement.dataset.exploreContents;
    };
  }, [showContents, hide, run.signals, scene]);
  const openOne = (name: string) => {
    setChosen((p) => (p.includes(name) ? p : [...p, name]));
    setContents(false);
  };
  const [overlay, setOverlay] = useState(true);

  const profiles = run.fields.filter((f) => f.on === "profile" && f.rank === "profile");
  const meshes = run.fields.filter((f) => f.on === "mesh");

  // waiting regions for the time bar: the chosen signals that waited
  const [waits, setWaits] = useState<Record<string, number>>({});
  useEffect(() => {
    let live = true;
    for (const n of chosen) {
      const s = run.signals.find((x) => x.name === n);
      if (!s?.waiting) continue;
      seriesOf(run.folder, n, 4).then((r) => live && r.waiting_until_s !== null && setWaits((p) => ({ ...p, [n]: r.waiting_until_s as number })));
    }
    return () => {
      live = false;
    };
  }, [chosen, run]);
  const regions: BarRegion[] = chosen.filter((n) => waits[n] !== undefined).map((n) => ({ from: run.t0, to: waits[n], label: t("explore.flag.waiting") }));

  const { marks, events } = useMemo(() => {
    const marks: BarMark[] = [];
    const events: EventRow[] = [];
    run.open.goals.forEach((g, gi) => {
      const c = g.crossing;
      if (c && "at_s" in c) {
        const j = g.limit.judged;
        const lim = j ? shown(j.value, j.unit, locale, "") : null;
        const label = t("explore.event.crossing", { body: c.body, limit: lim ? `${fmtNum(lim.v, locale, lim.digits)} ${lim.unit}` : "" });
        marks.push({ t: c.at_s, kind: "crossing", label });
        events.push({ key: `x${gi}`, t: c.at_s, label });
      } else if (c && "never" in c && c.never) events.push({ key: `n${gi}`, t: null, label: c.words ? tx(c.words) : t("explore.event.never") });
    });
    // held answers of the outputs a person reads (not of a reduction's parts)
    const goalSet = new Set(run.open.goals.flatMap((g) => g.bodies.map((b) => b.signal)));
    for (const s of run.signals)
      if (s.held_from_s !== null && s.held_from_s !== undefined && (isPlain(s) || goalSet.has(s.name))) {
        const label = t("explore.event.held", { name: say.words(s) });
        marks.push({ t: s.held_from_s, kind: "held", label });
        events.push({ key: `h${s.name}`, t: s.held_from_s, label });
      }
    if (run.open.cancelled) {
      marks.push({ t: run.t1, kind: "cancelled", label: tx(run.open.cancelled_words) });
      events.push({ key: "cancel", t: run.t1, label: tx(run.open.cancelled_words) });
    }
    run.open.trust.items.forEach((i, k) => {
      if (i.id === "message" && i.words) events.push({ key: `m${k}`, t: null, label: tx(i.words) });
    });
    return { marks, events };
  }, [run, t, tx, locale, say]);

  useEffect(() => {
    window.__explore = { ...(window.__explore ?? {}), time: clock.t, playing: clock.playing, contents: showContents };
  }, [clock.t, clock.playing, showContents]);

  useDetail(<RunFacts run={run} />, `explore:${run.folder}:${locale}`);

  const bodies = scene?.scene.bodies ?? [];

  return (
    <div className="ex-e2">
      {showContents ? (
        <Contents run={run} say={say} onOpen={openOne} onClose={chosen.length ? () => setContents(false) : undefined} />
      ) : (
      <>
      <aside className="ex-left glass" aria-label={t("explore.signals")}>
        <SignalList
          signals={run.signals}
          say={say}
          goalSignals={new Set(run.open.goals.flatMap((g) => g.bodies.map((b) => b.signal ?? "")))}
          profiles={profiles}
          meshes={meshes}
          events={events}
          chosen={new Set(chosen)}
          onToggle={toggle}
          onEvent={(x) => {
            clock.pause();
            clock.set(x);
          }}
        />
      </aside>

      <div className="ex-centre">
        {run.simulated ? <p className="ex-simulated">{t("explore.simulated")}</p> : null}
        {quantities.length ? (
          <label className="ex-tint text-scrim">
            <span className="ex-k">{t("explore.tint.label")}</span>
            <select className="ex-select" value={quantity ?? ""} onChange={(e) => setQuantity(e.target.value)} aria-label={t("explore.tint.label")}>
              {quantities.map((q) => (
                <option key={q} value={q} data-q={q}>
                  {say.quantity(q)}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <p className="ex-tint ex-quiet text-scrim">{t("explore.tint.none")}</p>
        )}
        <div className="ex-bodies text-scrim" aria-label={t("explore.bodies.at", { t: tf.full(clock.t) })}>
          {sceneError ? <p className="refusal">{sceneError}</p> : null}
          {bodies.map((b) => {
            const v = b.tint?.value ?? null;
            return (
              <div key={b.name} className="ex-body" data-body={b.name} data-tint-v={v === null ? "null" : String(v)} data-tint-t={String(b.tint?.t ?? "")}>
                <span className="ex-body-name">{b.name}</span>
                {b.tint && v !== null ? (
                  <Value v={v} unit={qUnit} prov={{ source: say.prov(b.tint.signal).source, detail: `${say.who(b.tint.signal)} · ${t("explore.prov.at", { t: tf.full(b.tint.t ?? clock.t) })}` }} />
                ) : (
                  <span className="ex-quiet">{b.tint?.why ? tx(b.tint.why) : t("explore.tint.no_signal", { q: say.quantity(quantity) })}</span>
                )}
              </div>
            );
          })}
        </div>
      </div>

      <aside className="ex-right glass" aria-label={t("explore.traces")}>
        <TracePanel run={run} clock={clock} chosen={chosen} overlay={overlay} onOverlay={setOverlay} say={say} onContents={() => setContents(true)} />
      </aside>
      </>
      )}

      <div className="ex-bottom glass">
        <TimeBar clock={clock} marks={marks} regions={regions} tf={tf} />
      </div>
    </div>
  );
}

/** The Detail drawer: what the run says about itself. */
export function RunFacts({ run }: { run: RunData }) {
  const { t, tx, locale } = useSettings();
  const tf = useSay(run).tf;
  const ss = run.provenance.solver_settings;
  const steps = run.open.trust.items.find((i) => i.id === "steps")?.value as Record<string, number> | undefined;
  return (
    <dl className="facts ex-drawer">
      <div className="fact">
        <dt>{t("explore.facts.folder")}</dt>
        <dd className="num fact-code">{run.folder}</dd>
      </div>
      <div className="fact">
        <dt>{t("explore.facts.saved")}</dt>
        <dd className="num">{fmtStamp(run.open.record.saved_at, locale)}</dd>
      </div>
      <div className="fact">
        <dt>{t("explore.facts.clock")}</dt>
        <dd className="num">
          {tf.full(run.t0)} – {tf.full(run.t1)} · {t("explore.facts.samples", { n: run.open.samples })}
        </dd>
      </div>
      {steps ? (
        <div className="fact">
          <dt>{t("explore.facts.steps")}</dt>
          <dd className="num">{t("explore.facts.steps_are", { steps: steps.steps, rejected: steps.rejected, wall: fmtNum(steps.wall_time_s, locale, 3) })}</dd>
        </div>
      ) : null}
      <div className="fact">
        <dt>{t("explore.facts.solver")}</dt>
        <dd className="num">
          {String(ss.integrator ?? "")} · dt {String(ss.dt ?? "")} s · rtol {String(ss.rtol ?? "")}
        </dd>
      </div>
      {run.open.trust.items
        .filter((i) => i.state)
        .map((i, k) => (
          <div key={k} className="fact">
            <dt>{tx(i.label)}</dt>
            <dd>{i.words ? tx(i.words) : ""}</dd>
          </div>
        ))}
      <div className="fact">
        <dt>{t("explore.facts.note")}</dt>
        <dd>{tx(run.open.trust.note)}</dd>
      </div>
      {lastRule ? (
        <div className="fact">
          <dt>{t("explore.facts.decimation")}</dt>
          <dd>{tx(lastRule)}</dd>
        </div>
      ) : null}
    </dl>
  );
}
