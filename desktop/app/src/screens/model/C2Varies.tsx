/**
 * C2: what varies (only when the study type needs it; compare too).
 * Targets come from the card (catalog.vary_targets) in the catalogue's plain
 * words, never as paths. A range is a two-ended slider with a step count and a
 * live "5 runs"; a distribution a small bell curve that reshapes as mean and
 * spread are typed (uniform: a flat bar); "moves together with" and the
 * correlation live in the Detail drawer; compare asks the A value and the B
 * value (the core runs A at the low bound, B at the high one); optimise states
 * its objective (always the first goal); converge takes levels coarse to fine.
 * The run count at the foot is what the study type's executor will actually
 * run (model.executor_runs; "at most N" where it only has a bound), asked
 * again as you type: a pause sends the entries to the study (the card stays
 * put), and leaving with Back puts the card's value back as it was.
 *
 * C2.samples (uncertainty, bound): the number of tries, on the same screen.
 */
import { motion } from "motion/react";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, type Card, type Json, type Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { useBottom, useDetail, useDigits } from "../../app/shell";
import { CardHeader, ErrorState, GlassCard, NumberUnitInput } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { parseNumberWithUnit } from "../../system/units";
import type { ScreenProps } from "../types";
import { backFrom } from "./nav";
import { RunCount, useExecutorRuns } from "./runs";
import { fmt, isTxt, type VaryCard, type VaryEntry, type VaryKind, type VaryTarget } from "./shapes";

type Runs = "one" | "many" | "iterative";
let typeRuns: Promise<Record<string, Runs>> | null = null;
/** each study type's run kind, from catalog.study_types (asked once) */
function studyTypeRuns(): Promise<Record<string, Runs>> {
  typeRuns ??= api
    .call<{ families: { types: { id: string; runs: Runs }[] }[] }>("catalog.study_types")
    .then((r) => Object.fromEntries(r.families.flatMap((f) => f.types.map((x) => [x.id, x.runs]))))
    .catch((e) => {
      typeRuns = null;
      throw e;
    });
  return typeRuns;
}

/** g4study.Vary.run_count and Study.run_count (l.1020, l.2781), as the core counts */
export function runCount(type: string | null, runs: Runs | undefined, entries: VaryEntry[], samples: number): number {
  if (!type || !runs || runs === "one") return 1;
  if (runs === "iterative") return Math.max(Math.floor(samples / 10), 5);
  if (type === "uncertainty" || type === "bound") return Math.max(Math.floor(samples), 1);
  if (!entries.length) return 1;
  return entries.reduce((p, e) => p * (e.kind === "range" ? Math.max(Math.floor(e.steps), 1) : e.kind === "list" ? Math.max(e.values.length, 1) : 1), 1);
}

function blank(target: string, kind: VaryKind): VaryEntry {
  return { target, kind, low: 0, high: 1, steps: 5, values: [], mean: 0, sd: 0, source: "", correlated_with: "", correlation: 0 };
}

function num(v: Json): number {
  return typeof v === "number" && Number.isFinite(v) ? v : 0;
}

/** a first proposal around the target's present value; the person moves it */
function propose(t: VaryTarget, kind: VaryKind, type: string | null): VaryEntry {
  const v = num(t.value);
  const int = Number.isInteger(v) && !t.unit && v !== 0;
  const r = (x: number) => (int ? Math.max(1, Math.round(x)) : +x.toPrecision(4));
  const lo = v === 0 ? 0 : r(v * 0.5);
  const hi = v === 0 ? 1 : r(v * 1.5);
  const e = blank(t.target, kind);
  if (type === "compare") return { ...e, kind: "range", low: r(v || 0), high: v === 0 ? 1 : r(v * 1.2), steps: 2 };
  if (kind === "range") return { ...e, low: lo, high: hi, steps: 5 };
  if (kind === "list") return { ...e, values: type === "converge" && int ? [r(v / 2), r(v), r(v * 2)] : [lo, r(v || 0.5), hi] };
  if (kind === "normal") return { ...e, mean: v, sd: v === 0 ? 0.1 : +Math.abs(v * 0.1).toPrecision(3) };
  if (kind === "uniform") return { ...e, low: v === 0 ? 0 : r(v * 0.9), high: v === 0 ? 1 : r(v * 1.1) };
  return { ...e, low: lo, high: hi };
}

function fromValue(v: Json): VaryEntry[] {
  return Array.isArray(v) ? (v as unknown as VaryEntry[]).map((e) => ({ ...blank(e.target, e.kind), ...e })) : [];
}

export function C2Screen({ card: given, flow: data }: ScreenProps) {
  const card = given!;
  return card.id === "C2.samples" ? <Samples card={card} /> : <Vary card={card as VaryCard} flowType={data?.study_type ?? null} />;
}

/* ================================================================ C2.vary */

function Vary({ card, flowType }: { card: VaryCard; flowType: string | null }) {
  const flow = useFlow();
  const { t, tx } = useSettings();
  const m = useMotionPresets();
  const cardRef = useRef<HTMLElement>(null);
  const bodyRef = useRef<HTMLDivElement>(null);
  const [entries, setEntries] = useState<VaryEntry[]>(() => fromValue(card.value));
  const [dirty, setDirty] = useState(false);
  const [sel, setSel] = useState(0);
  const [picking, setPicking] = useState(() => fromValue(card.value).length === 0);
  const [refusal, setRefusal] = useState<Txt | null>(null);
  const [runsBy, setRunsBy] = useState<Record<string, Runs> | null>(null);
  const [typesError, setTypesError] = useState<string | null>(null);

  useEffect(() => {
    let dead = false;
    studyTypeRuns().then(
      (r) => !dead && setRunsBy(r),
      (e) => !dead && setTypesError(e instanceof Error ? e.message : String(e)),
    );
    return () => {
      dead = true;
    };
  }, []);
  useEffect(() => {
    cardRef.current?.focus({ preventScroll: true });
  }, []);

  const targets = ((card.options?.targets ?? []) as VaryTarget[]).filter((x) => x.numeric);
  const kinds = ((card.options?.kinds ?? []) as { id: VaryKind; label: Txt }[]).filter((k) => ((card.options?.suggested ?? []) as string[]).includes(k.id));
  const type = flowType;
  const compare = type === "compare";
  const optimise = !!card.objective;
  const samplesCard = flow.findCard("C2.samples");
  const samples = typeof samplesCard?.value === "number" ? samplesCard.value : 100;
  const total = runCount(type, type ? runsBy?.[type] : undefined, entries, samples);
  // the entries as the study will hold them, sent after a pause so the executor's count follows the typing
  const original = useRef(card.value);
  const liveSent = useRef(false);
  const entriesKey = JSON.stringify(entries);
  useEffect(() => {
    if (!dirty || !entries.length || entriesKey === JSON.stringify(card.value)) return;
    const id = window.setTimeout(() => {
      liveSent.current = true;
      void flow.geometry(() => api.answer(card.id, entries as unknown as Json)).then(
        (r) => setRefusal(r.refused?.text ?? null),
        () => undefined,
      );
    }, 500);
    return () => window.clearTimeout(id);
  }, [entriesKey, dirty]); // eslint-disable-line react-hooks/exhaustive-deps
  const runs = useExecutorRuns(`${JSON.stringify(card.value)}|${samples}|${type}`);
  const leave = async () => {
    if (liveSent.current && JSON.stringify(card.value) !== JSON.stringify(original.current)) {
      try {
        await flow.geometry(() => api.answer(card.id, (original.current ?? []) as Json));
      } catch {
        /* the error is the flow's */
      }
    }
    backFrom(flow, card.id);
  };
  const byTarget = new Map(targets.map((x) => [x.target, x]));

  const change = (i: number, e: VaryEntry) => {
    setEntries((p) => p.map((x, j) => (j === i ? e : x)));
    setDirty(true);
  };
  const add = (tg: VaryTarget) => {
    const k = (kinds[0]?.id ?? "range") as VaryKind;
    setEntries((p) => [...p, propose(tg, k, type)]);
    setSel(entries.length);
    setPicking(false);
    setDirty(true);
    // the new entry opens at the top of the list, where its name is
    window.requestAnimationFrame(() => bodyRef.current?.scrollTo({ top: 0 }));
  };
  const remove = (i: number) => {
    setEntries((p) => p.filter((_, j) => j !== i));
    setSel(0);
    setDirty(true);
  };

  const submit = async () => {
    if (flow.busy) return;
    if (!dirty && card.answered) return flow.advance();
    if (!entries.length) return;
    const r = await flow.answer(card.id, entries as unknown as Json);
    setRefusal(r);
    if (!r) setDirty(false);
  };

  useBottom({
    showBack: true,
    showContinue: true,
    canContinue: !flow.busy && entries.length > 0,
    busy: flow.busy,
    hints: ["choose", "back"],
    onContinue: () => void submit(),
    onBack: () => (picking && entries.length ? setPicking(false) : void leave()),
  });

  const free = targets.filter((x) => !entries.some((e) => e.target === x.target));
  useDigits((n) => {
    if (picking) {
      const tg = free[n - 1];
      if (tg) add(tg);
    } else if (entries[n - 1]) setSel(n - 1);
  });

  // the Detail drawer: what moves together (uncertainty, bound), and every entry as the core reads it
  const corr = entries.some((e) => e.kind === "normal" || e.kind === "uniform");
  useDetail(
    <section className="facts-section mdl-dsec">
      {corr ? (
        <>
          <p className="facts-title">{t("model.c2.together")}</p>
          <p className="facts-empty">{t("model.c2.together.why")}</p>
          {entries.map((e, i) =>
            e.kind === "normal" || e.kind === "uniform" ? (
              <div key={e.target} className="mdl-corr">
                <p className="mdl-corr-name">{byTarget.get(e.target) ? tx(byTarget.get(e.target)!.words) : e.target}</p>
                <label className="mdl-corr-row">
                  <span>{t("model.c2.with")}</span>
                  <select value={e.correlated_with} onChange={(ev) => change(i, { ...e, correlated_with: ev.target.value, correlation: ev.target.value ? e.correlation || 0.5 : 0 })}>
                    <option value="">{t("model.c2.independent")}</option>
                    {entries
                      .filter((o) => o.target !== e.target)
                      .map((o) => (
                        <option key={o.target} value={o.target}>
                          {byTarget.get(o.target) ? tx(byTarget.get(o.target)!.words) : o.target}
                        </option>
                      ))}
                  </select>
                </label>
                {e.correlated_with ? (
                  <label className="mdl-corr-row">
                    <span>{t("model.c2.correlation")}</span>
                    <input
                      className="mdl-corr-n num"
                      inputMode="decimal"
                      defaultValue={String(e.correlation)}
                      onChange={(ev) => {
                        const v = Number(ev.target.value.replace(",", "."));
                        if (Number.isFinite(v) && v >= -1 && v <= 1) change(i, { ...e, correlation: v });
                      }}
                    />
                  </label>
                ) : null}
              </div>
            ) : null,
          )}
        </>
      ) : null}
      <p className="facts-title">{t("model.c2.as_written")}</p>
      <ul className="mdl-written num">
        {entries.map((e) => (
          <li key={e.target}>{describe(e)}</li>
        ))}
      </ul>
    </section>,
    JSON.stringify(entries) + String(corr),
  );

  const prompt = tx(card.prompt);
  return (
    <div className="mdl mdl-c2">
      <div className="mdl-col">
        <motion.div custom={flow.direction} variants={m.card} initial="enter" animate="center" exit="exit" key={card.id} className="mdl-slide">
          <GlassCard ref={cardRef} tabIndex={-1} className="mdl-card mdl-c2-card" aria-labelledby="c2-q">
            <CardHeader id="c2-q" prompt={prompt} why={tx(card.why)} size="s" />
            {optimise && card.objective && isTxt(card.objective.text) ? (
              <div className="mdl-objective">
                <p className="mdl-field-k">{t("model.c2.objective")}</p>
                <p className="mdl-field-text">{tx(card.objective.text)}</p>
              </div>
            ) : null}
            <div ref={bodyRef} className="mdl-body mdl-c2-body">
              {entries.length ? (
                <ul className="mdl-entries">
                  {entries.map((e, i) => (
                    <li key={e.target} className={i === sel && !picking ? "is-open" : ""}>
                      <button type="button" className="mdl-entry" aria-expanded={i === sel && !picking} onClick={() => (setSel(i), setPicking(false))}>
                        <kbd className="option-key" aria-hidden="true">
                          {i + 1}
                        </kbd>
                        <span className="mdl-entry-w">{byTarget.get(e.target) ? tx(byTarget.get(e.target)!.words) : e.target}</span>
                        <span className="mdl-entry-s num">{short(e, compare, byTarget.get(e.target)?.unit ?? "")}</span>
                      </button>
                      {i === sel && !picking ? (
                        <Editor entry={e} target={byTarget.get(e.target)} type={type} compare={compare} kinds={kinds} onChange={(x) => change(i, x)} onRemove={() => remove(i)} />
                      ) : null}
                    </li>
                  ))}
                </ul>
              ) : null}
              {picking || !entries.length ? (
                <Picker targets={free} onPick={add} />
              ) : free.length && !compare ? (
                <button type="button" className="mdl-more" onClick={() => setPicking(true)}>
                  {t("model.c2.add")}
                </button>
              ) : null}
            </div>
            {refusal ? (
              <p className="refusal" role="alert">
                {tx(refusal)}
              </p>
            ) : card.refusal && !entries.length ? (
              <p className="refusal">{tx(card.refusal)}</p>
            ) : null}
            {flow.error ? (
              <div className="mdl-gap">
                <ErrorState title={t("state.error.title")} detail={flow.error.message} retryLabel={t("state.retry")} onRetry={flow.error.retry} />
              </div>
            ) : null}
            <footer className="mdl-foot">
              <span className="mdl-runs num" aria-live="polite">
                <RunCount runs={runs} fallback={runsBy || !type ? total : typesError ? null : total} />
              </span>
              <span className="mdl-foot-note">{type === "uncertainty" ? t("model.c2.runs_samples", { n: samples }) : t("model.runs.executor")}</span>
            </footer>
          </GlassCard>
        </motion.div>
      </div>
    </div>
  );
}

function describe(e: VaryEntry): string {
  if (e.kind === "range") return `${e.target}: ${fmt(e.low)} to ${fmt(e.high)}, ${e.steps} steps`;
  if (e.kind === "list") return `${e.target}: ${e.values.map(fmt).join(", ")}`;
  const tied = e.correlated_with && e.correlation ? `, rank correlation ${e.correlation >= 0 ? "+" : ""}${fmt(e.correlation)} with ${e.correlated_with}` : "";
  if (e.kind === "normal") return `${e.target}: normal, mean ${fmt(e.mean)}, sd ${fmt(e.sd)}${tied}`;
  if (e.kind === "uniform") return `${e.target}: uniform ${fmt(e.low)} to ${fmt(e.high)}${tied}`;
  return `${e.target}: free parameter, ${fmt(e.low)} to ${fmt(e.high)}`;
}

function short(e: VaryEntry, compare: boolean, unit: string): string {
  const u = unit ? ` ${unit}` : "";
  if (compare) return `A ${fmt(e.low)} · B ${fmt(e.high)}${u}`;
  if (e.kind === "range") return `${fmt(e.low)} – ${fmt(e.high)}${u}`;
  if (e.kind === "list") return `${e.values.map(fmt).join(", ")}${u}`;
  if (e.kind === "normal") return `${fmt(e.mean)} ± ${fmt(e.sd)}${u}`;
  return `${fmt(e.low)} – ${fmt(e.high)}${u}`;
}

/* ---------------------------------------------------------------- choosing what varies */

function Picker({ targets, onPick }: { targets: VaryTarget[]; onPick(t: VaryTarget): void }) {
  const { t, tx } = useSettings();
  const [all, setAll] = useState(false);
  // what the person said (loads, the duration, stated values) first; a method's own settings folded away
  const plain = targets.filter((x) => !x.internal);
  const shown = all ? targets : (plain.length ? plain : targets).slice(0, 6);
  if (!targets.length) return <p className="state state-empty">{t("model.c2.nothing")}</p>;
  return (
    <div className="mdl-picker">
      <p className="mdl-field-k">{t("model.c2.pick")}</p>
      <div className="option-list" role="list">
        {shown.map((x, i) => (
          <button key={x.target} type="button" className="option-row mdl-target" onClick={() => onPick(x)}>
            <kbd className="option-key" aria-hidden="true">
              {i + 1}
            </kbd>
            <span className="option-text">
              <span className="option-label">{tx(x.words)}</span>
            </span>
            <span className="option-aside num">
              {fmt(num(x.value))} {x.unit}
            </span>
          </button>
        ))}
      </div>
      {!all && targets.length > shown.length ? (
        <button type="button" className="mdl-more" onClick={() => setAll(true)}>
          {t("model.c2.all_targets", { n: targets.length })}
        </button>
      ) : null}
    </div>
  );
}

/* ---------------------------------------------------------------- one entry */

function Editor({ entry: e, target, type, compare, kinds, onChange, onRemove }: { entry: VaryEntry; target?: VaryTarget; type: string | null; compare: boolean; kinds: { id: VaryKind; label: Txt }[]; onChange(e: VaryEntry): void; onRemove(): void }) {
  const { t, tx } = useSettings();
  const unit = target?.unit ?? "";
  const id = e.target.replace(/[^\w]/g, "_");
  return (
    <div className="mdl-editor">
      {!compare && kinds.length > 1 ? (
        <div className="segmented mdl-kinds" role="radiogroup" aria-label={t("model.c2.how")}>
          {kinds.map((k) => (
            <button
              key={k.id}
              type="button"
              role="radio"
              aria-checked={e.kind === k.id}
              className={`seg ${e.kind === k.id ? "is-on" : ""}`}
              onClick={() => target && e.kind !== k.id && onChange({ ...propose(target, k.id, type), correlated_with: e.correlated_with, correlation: e.correlation })}
            >
              {tx(k.label)}
            </button>
          ))}
        </div>
      ) : null}
      {compare ? (
        <div className="mdl-pair">
          <Num id={`${id}-a`} label={t("model.c2.a")} value={e.low} unit={unit} onValue={(v) => onChange({ ...e, kind: "range", low: v, steps: 2 })} />
          <Num id={`${id}-b`} label={t("model.c2.b")} value={e.high} unit={unit} onValue={(v) => onChange({ ...e, kind: "range", high: v, steps: 2 })} />
        </div>
      ) : e.kind === "range" ? (
        <>
          <TwoEnded low={e.low} high={e.high} around={num(target?.value ?? 0)} unit={unit} label={target ? tx(target.words) : e.target} onChange={(low, high) => onChange({ ...e, low, high })} />
          <div className="mdl-pair">
            <Num id={`${id}-lo`} label={t("model.c2.from")} value={e.low} unit={unit} onValue={(v) => onChange({ ...e, low: v })} />
            <Num id={`${id}-hi`} label={t("model.c2.to")} value={e.high} unit={unit} onValue={(v) => onChange({ ...e, high: v })} />
          </div>
          <Steps value={e.steps} onChange={(steps) => onChange({ ...e, steps })} />
        </>
      ) : e.kind === "list" ? (
        <Levels values={e.values} unit={unit} converge={type === "converge"} onChange={(values) => onChange({ ...e, values })} />
      ) : e.kind === "normal" ? (
        <>
          <Bell kind="normal" mean={e.mean} sd={e.sd} />
          <div className="mdl-pair">
            <Num id={`${id}-m`} label={t("model.c2.mean")} value={e.mean} unit={unit} onValue={(v) => onChange({ ...e, mean: v })} />
            <Num id={`${id}-sd`} label={t("model.c2.sd")} value={e.sd} unit={unit} onValue={(v) => onChange({ ...e, sd: Math.abs(v) })} />
          </div>
        </>
      ) : e.kind === "uniform" ? (
        <>
          <Bell kind="uniform" low={e.low} high={e.high} />
          <div className="mdl-pair">
            <Num id={`${id}-lo`} label={t("model.c2.from")} value={e.low} unit={unit} onValue={(v) => onChange({ ...e, low: v })} />
            <Num id={`${id}-hi`} label={t("model.c2.to")} value={e.high} unit={unit} onValue={(v) => onChange({ ...e, high: v })} />
          </div>
        </>
      ) : (
        <>
          <p className="mdl-quiet">{t("model.c2.free")}</p>
          <div className="mdl-pair">
            <Num id={`${id}-lo`} label={t("model.c2.from")} value={e.low} unit={unit} onValue={(v) => onChange({ ...e, low: v })} />
            <Num id={`${id}-hi`} label={t("model.c2.to")} value={e.high} unit={unit} onValue={(v) => onChange({ ...e, high: v })} />
          </div>
        </>
      )}
      <button type="button" className="btn btn-quiet mdl-remove" onClick={onRemove}>
        {t("model.c2.remove")}
      </button>
    </div>
  );
}

/** a number field that keeps what is typed and reports a number when it reads as one */
function Num({ id, label, value, unit, onValue }: { id: string; label: string; value: number; unit: string; onValue(v: number): void }) {
  const [text, setText] = useState(fmt(value));
  const last = useRef(value);
  useEffect(() => {
    if (value !== last.current) {
      last.current = value;
      setText(fmt(value));
    }
  }, [value]);
  return (
    <NumberUnitInput
      id={id}
      label={label}
      text={text}
      unit={unit}
      units={[]}
      onText={(s, p) => {
        setText(s);
        const v = p.value ?? parseNumberWithUnit(s, []).value;
        if (v !== null && Number.isFinite(v)) {
          last.current = v;
          onValue(v);
        }
      }}
    />
  );
}

/** Two thumbs on one track (two range inputs; arrow keys move each). */
function TwoEnded({ low, high, around, unit, label, onChange }: { low: number; high: number; around: number; unit: string; label: string; onChange(low: number, high: number): void }) {
  const { t } = useSettings();
  const [dom] = useState(() => {
    const a = Math.abs(around) || Math.max(Math.abs(low), Math.abs(high), 1);
    return { min: Math.min(around - a, low, 0 <= low ? 0 : low), max: Math.max(around + a, high) };
  });
  const min = Math.min(dom.min, low);
  const max = Math.max(dom.max, high);
  const step = (max - min) / 200 || 0.01;
  const pct = (x: number) => ((x - min) / (max - min || 1)) * 100;
  return (
    <div className="mdl-range">
      <div className="mdl-range-track" aria-hidden="true">
        <span className="mdl-range-fill" style={{ left: `${pct(Math.min(low, high))}%`, right: `${100 - pct(Math.max(low, high))}%` }} />
      </div>
      <input type="range" className="mdl-thumb" min={min} max={max} step={step} value={low} aria-label={`${label}: ${t("model.c2.from")}`} aria-valuetext={`${fmt(low)} ${unit}`} onChange={(ev) => onChange(Math.min(+(+ev.target.value).toPrecision(4), high), high)} />
      <input type="range" className="mdl-thumb" min={min} max={max} step={step} value={high} aria-label={`${label}: ${t("model.c2.to")}`} aria-valuetext={`${fmt(high)} ${unit}`} onChange={(ev) => onChange(low, Math.max(+(+ev.target.value).toPrecision(4), low))} />
      <div className="mdl-range-ends num" aria-hidden="true">
        <span>{fmt(min)}</span>
        <span>{fmt(max)}</span>
      </div>
    </div>
  );
}

function Steps({ value, onChange }: { value: number; onChange(n: number): void }) {
  const { t } = useSettings();
  const set = (n: number) => onChange(Math.max(1, Math.min(200, Math.round(n))));
  return (
    <div className="mdl-steps">
      <span className="nu-label">{t("model.c2.steps")}</span>
      <div className="mdl-stepper">
        <button type="button" className="btn btn-secondary mdl-step-b" aria-label={t("model.c2.fewer")} onClick={() => set(value - 1)}>
          −
        </button>
        <input className="mdl-step-n num" inputMode="numeric" aria-label={t("model.c2.steps")} value={String(value)} onChange={(ev) => Number.isFinite(+ev.target.value) && +ev.target.value > 0 && set(+ev.target.value)} />
        <button type="button" className="btn btn-secondary mdl-step-b" aria-label={t("model.c2.more_steps")} onClick={() => set(value + 1)}>
          +
        </button>
      </div>
      <span className="mdl-steps-runs num">{t(value === 1 ? "model.runs.one" : "model.runs.many", { n: value })}</span>
    </div>
  );
}

function Levels({ values, unit, converge, onChange }: { values: number[]; unit: string; converge: boolean; onChange(v: number[]): void }) {
  const { t } = useSettings();
  const [text, setText] = useState("");
  const addOne = () => {
    const v = parseNumberWithUnit(text, []).value;
    if (v === null || !Number.isFinite(v)) return;
    onChange([...values, v]);
    setText("");
  };
  return (
    <div className="mdl-levels">
      <p className="mdl-field-k">{converge ? t("model.c2.levels") : t("model.c2.values")}</p>
      <ol className="mdl-level-list">
        {values.map((v, i) => (
          <li key={`${i}-${v}`} className="chip">
            <span className="chip-label num">
              {fmt(v)} {unit}
            </span>
            <button type="button" className="mdl-x" aria-label={t("model.c2.drop", { v: fmt(v) })} onClick={() => onChange(values.filter((_, j) => j !== i))}>
              ×
            </button>
          </li>
        ))}
      </ol>
      <div className="mdl-level-add">
        <NumberUnitInput
          id="lvl-add"
          label={converge ? t("model.c2.add_level") : t("model.c2.add_value")}
          text={text}
          unit={unit}
          units={[]}
          onText={(s) => setText(s)}
          onKeyDown={(ev) => {
            if (ev.key === "Enter") {
              ev.preventDefault();
              addOne();
            }
          }}
        />
      </div>
    </div>
  );
}

/** a small bell that reshapes as mean and spread are typed; uniform: a flat bar */
function Bell(p: { kind: "normal"; mean: number; sd: number } | { kind: "uniform"; low: number; high: number }) {
  const W = 360;
  const H = 64;
  const path = useMemo(() => {
    if (p.kind === "uniform") return null;
    const sd = Math.max(Math.abs(p.sd), 1e-12);
    const pts: string[] = [];
    // the axis spans mean ± 4 sd of the reference spread, so a wider spread looks wider
    const ref = Math.max(Math.abs(p.mean) * 0.3, sd * 1.6, 1e-9);
    const lo = p.mean - 4 * ref;
    const hi = p.mean + 4 * ref;
    for (let i = 0; i <= 80; i++) {
      const x = lo + ((hi - lo) * i) / 80;
      const y = Math.exp(-0.5 * ((x - p.mean) / sd) ** 2);
      pts.push(`${((i / 80) * W).toFixed(1)},${(H - 4 - y * (H - 10)).toFixed(1)}`);
    }
    return { d: `M0,${H - 4} L${pts.join(" L")} L${W},${H - 4}`, lo, hi };
  }, [p]);
  if (p.kind === "uniform") {
    return (
      <svg className="mdl-bell" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${fmt(p.low)} – ${fmt(p.high)}`}>
        <line x1="0" x2={W} y1={H - 4} y2={H - 4} className="mdl-bell-axis" />
        <rect x={W * 0.15} y={H * 0.35} width={W * 0.7} height={H * 0.65 - 4} className="mdl-bell-area" />
        <text x={W * 0.15} y={H * 0.3} className="mdl-bell-t">
          {fmt(p.low)}
        </text>
        <text x={W * 0.85} y={H * 0.3} textAnchor="end" className="mdl-bell-t">
          {fmt(p.high)}
        </text>
      </svg>
    );
  }
  return (
    <svg className="mdl-bell" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${fmt(p.mean)} ± ${fmt(p.sd)}`}>
      <line x1="0" x2={W} y1={H - 4} y2={H - 4} className="mdl-bell-axis" />
      <path d={path!.d} className="mdl-bell-area" />
      <line x1={W / 2} x2={W / 2} y1={6} y2={H - 4} className="mdl-bell-mean" />
    </svg>
  );
}

/* ================================================================ C2.samples */

function Samples({ card }: { card: Card }) {
  const flow = useFlow();
  const { t, tx } = useSettings();
  const m = useMotionPresets();
  const [text, setText] = useState(typeof card.value === "number" ? String(card.value) : String(card.default ?? 100));
  const [refusal, setRefusal] = useState<Txt | null>(null);
  const n = parseNumberWithUnit(text, []).value;
  const ok = n !== null && Number.isInteger(n) && n >= 1;
  const submit = async () => {
    if (flow.busy || !ok) return;
    if (card.answered && n === card.value) return flow.advance();
    setRefusal(await flow.answer(card.id, n));
  };
  useBottom({ showBack: true, showContinue: true, canContinue: !flow.busy && ok, busy: flow.busy, hints: ["back"], onContinue: () => void submit(), onBack: () => backFrom(flow, card.id) });
  return (
    <div className="mdl mdl-c2">
      <div className="mdl-col">
        <motion.div custom={flow.direction} variants={m.card} initial="enter" animate="center" exit="exit" key={card.id} className="mdl-slide">
          <GlassCard className="mdl-card" aria-labelledby="c2s-q">
            <CardHeader id="c2s-q" prompt={tx(card.prompt)} why={tx(card.why)} size="m" />
            <div className="mdl-body">
              <div className="mdl-value">
                <NumberUnitInput id="c2-samples" label={t("model.c2.samples")} text={text} unit="" units={[]} onText={(s) => setText(s)} size="l" autoFocus error={!ok && text ? t("model.c2.samples_bad") : null} />
              </div>
            </div>
            {refusal ? (
              <p className="refusal" role="alert">
                {tx(refusal)}
              </p>
            ) : null}
            <footer className="mdl-foot">
              <span className="mdl-runs num" aria-live="polite">
                {ok ? t(n === 1 ? "model.runs.one" : "model.runs.many", { n: n! }) : "–"}
              </span>
              <span className="mdl-foot-note">{t("model.c2.runs_samples", { n: ok ? n! : 0 })}</span>
            </footer>
          </GlassCard>
        </motion.div>
      </div>
    </div>
  );
}
