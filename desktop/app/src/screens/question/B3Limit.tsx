/**
 * B3 "Is there a limit beyond which this counts as bad?"
 * for one goal.
 *
 * The choices are the service's structured candidates (card.candidates): your
 * own limit, each catalogue criterion with its source, validity and whether it
 * is a placeholder, and the material's own limit per part (not chosen here: it
 * follows a criterion at the compile). For every possible choice the service
 * says which limit would actually judge the goal, so a pick that the core's
 * order (yours, then the material's, then the catalogue's) would outrank says
 * so before it is picked. The limit line carries the criteria and the
 * material's limits as marks, from the data. Temperatures are typed and shown
 * in °C, K one tap away; every quantity offers its display units; the study
 * keeps the catalogue unit (the Detail drawer shows the stored number).
 *
 * Every change is checked by the service as it is made (live answer), so the
 * account line and any refusal are the service's own.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import type { Card, Json, Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { CardHeader, LimitLine, NumberUnitInput, OptionList, OptionRow, UnitSwitch, formatValue, type LimitGhost, type Sense } from "../../components";
import { parseNumberWithUnit } from "../../system/units";
import { focusCard, headingId, useFace, useFly } from "./face";
import { goalLine, goals } from "./goals";
import { useLiveAnswer } from "./live";
import { unitsOf, useQuantities } from "./quantities";
import { bare, convert, preferredUnit, shown, toCatalogue, toDisplay, type DisplayUnit } from "./units";

interface Criterion {
  id: string;
  label: Txt;
  compare: string;
  value: number;
  unit: string;
  sense?: Sense;
  describe: Txt | null;
  applies_to: Txt | null;
  source: Txt | null;
  validity: Txt | null;
  placeholder: boolean;
  placeholder_says?: Txt | null;
  follows_material?: boolean;
}
interface MaterialLimit {
  body: string;
  criterion: string;
  property: string;
  recipe: string | null;
  value: number;
  unit: string;
  tier: string;
  source: Txt | null;
  sense: Sense;
  follows: boolean;
}
interface Judged {
  id?: string;
  value: number;
  unit: string;
  sense?: Sense;
  describe?: Txt | null;
  source?: Txt | null;
}
interface ChoiceOutcome {
  choice: string;
  source: string | null;
  judged: Judged | null;
  shown: { source: string; criterion: Judged }[];
  said: Txt | null;
  outranked?: boolean;
}
interface Candidates {
  precedence: string[];
  yours: Judged | null;
  material: MaterialLimit[];
  catalogue: Criterion[];
  choices: ChoiceOutcome[];
  bodies: string[];
  unit: string;
  display_units: DisplayUnit[];
}
interface Account {
  source: string | null;
  judged: Txt | null;
  judged_value: number | null;
  judged_unit: string | null;
  shown: { source: string; describe: Txt }[];
  account: Txt;
}
interface LimitValue {
  choice: string;
  limit: { sense: Sense; value: number } | null;
  against: string;
}

type Mode = "none" | "yours" | `c:${string}`;

function niceCeil(x: number): number {
  if (!(x > 0)) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(x)));
  const m = x / p;
  return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p;
}

export function B3Face({ card }: { card: Card }) {
  const flow = useFlow();
  const fly = useFly();
  const { t, tx, locale } = useSettings();
  useQuantities();
  const gid = card.goal ?? "";
  const goal = goals(flow.flow).find((g) => g.id === gid) ?? null;
  const opts = (Array.isArray(card.options) ? card.options : []) as { id: string; label: Txt; note?: Txt; selectable?: boolean; criteria?: Criterion[] }[];
  const hasNone = opts.some((o) => o.id === "none");
  const cands = ((card as Card & { candidates?: Candidates }).candidates ?? null) as Candidates | null;
  const criteria: Criterion[] = cands?.catalogue?.length ? cands.catalogue : (opts.find((o) => o.id === "catalogue")?.criteria ?? []);
  const materials = cands?.material ?? [];
  const catUnit = cands?.unit || goal?.unit || criteria[0]?.unit || "";
  const units: DisplayUnit[] = cands?.display_units?.length ? cands.display_units : unitsOf(goal?.quantity).length ? unitsOf(goal?.quantity) : bare(catUnit);
  const unitNames = units.map((u) => u.unit);
  const v = (card.value ?? { choice: "none", limit: null, against: "" }) as unknown as LimitValue;
  const account = (card.account ?? null) as Account | null;
  const outcome = (choice: string) => cands?.choices?.find((c) => c.choice === choice) ?? null;

  const initialMode: Mode = v.limit ? "yours" : v.against ? `c:${v.against}` : hasNone ? "none" : "yours";
  const [mode, setMode] = useState<Mode>(initialMode);
  const [sense, setSense] = useState<Sense>(v.limit?.sense ?? (criteria[0]?.compare === "min" ? "not_below" : "not_above"));
  // the unit the person typed the limit in, as the study keeps it (shown_unit / shown_value), else the one that reads best
  const kept = v as LimitValue & { shown_unit?: string | null; shown_value?: number | null; limit?: { shown_unit?: string | null; shown_value?: number | null } | null };
  const keptUnit = units.find((u) => u.unit === (kept.shown_unit ?? kept.limit?.shown_unit)) ?? null;
  const keptValue = kept.shown_value ?? kept.limit?.shown_value ?? null;
  const firstUnit = () => keptUnit ?? preferredUnit(units, v.limit?.value ?? null);
  const [du, setDu] = useState<DisplayUnit>(firstUnit);
  const [text, setText] = useState<string>(() => (v.limit ? String(+(keptUnit && typeof keptValue === "number" ? keptValue : toDisplay(v.limit.value, firstUnit())).toPrecision(8)) : ""));
  const live = useLiveAnswer(card.id);
  const [refusal, setRefusal] = useState<string | null>(null);
  const wrap = useRef<HTMLDivElement>(null);
  const ghostClick = useRef(false);

  const parsed = parseNumberWithUnit(text, unitNames);
  const typed = parsed.value; // in du (or in the unit typed with it)
  const typedUnit = units.find((u) => u.unit === parsed.unit) ?? du;
  const typedDisplay = typed === null ? null : typedUnit === du ? typed : convert(typed, typedUnit, du);
  const crit = mode.startsWith("c:") ? (criteria.find((c) => `c:${c.id}` === mode) ?? null) : null;
  const want = mode !== "none";

  /* ---------------- the marks on the line: the criteria and the material's limits, in the unit shown */
  const matMarks = useMemo(() => {
    const seen = new Map<number, MaterialLimit[]>();
    for (const m of materials) seen.set(m.value, [...(seen.get(m.value) ?? []), m]);
    return [...seen.entries()].map(([value, ms]) => ({ value, ms }));
  }, [materials]);
  const ghosts: (LimitGhost & { key: string })[] = [
    ...criteria.map((c) => ({ key: `c:${c.id}`, value: toDisplay(c.value, du), label: tx(c.label), title: (c as { name?: Txt }).name ? tx((c as { name?: Txt }).name!) : undefined, placeholder: c.placeholder })),
    ...matMarks.map((m) => ({ key: `m:${m.ms[0].criterion}`, value: toDisplay(m.value, du), label: t("question.b3.material.mark", { parts: m.ms.map((x) => x.body).join(", ") }), title: m.ms.map((x) => ((x as { name?: Txt }).name ? tx((x as { name?: Txt }).name!) : "")).filter(Boolean).join("; ") || undefined })),
  ];
  // what the line shows: your number, or what would judge the picked criterion
  const judgedOf = crit ? outcome(`catalogue:${crit.id}`)?.judged ?? null : null;
  const lineValue = mode === "yours" ? typedDisplay : judgedOf ? toDisplay(judgedOf.value, du) : crit ? toDisplay(crit.value, du) : null;
  const lineSense: Sense = mode === "yours" ? sense : (judgedOf?.sense ?? crit?.sense ?? (crit?.compare === "min" ? "not_below" : "not_above"));

  const [seed, setSeed] = useState<number>(() => Math.max(0, ...ghosts.map((g) => g.value), typedDisplay ?? 0));
  const bounds = useMemo(() => {
    const vals = [seed, ...ghosts.map((g) => g.value)];
    const top = Math.max(...vals);
    const low = Math.min(0, ...vals);
    return { min: low < 0 ? -niceCeil(-low * 1.3) : 0, max: top > 0 ? niceCeil(top * 1.3) : 100 };
  }, [seed, ghosts.map((g) => g.value).join("|"), du.unit]); // eslint-disable-line react-hooks/exhaustive-deps

  /* ---------------- answers: each sent with the unit it was typed in (the service converts) */
  const answerOf = (o: { mode?: Mode; sense?: Sense; value?: number | null; unit?: DisplayUnit } = {}): Json => {
    const md = o.mode ?? mode;
    if (md === "none") return { choice: "none" };
    if (md.startsWith("c:")) return { choice: "catalogue", against: md.slice(2) };
    const val = o.value !== undefined ? o.value : typedDisplay;
    if (val === null || val === undefined) return null;
    return { choice: "yours", sense: o.sense ?? sense, value: val, unit: (o.unit ?? du).unit };
  };
  const push = (o: Parameters<typeof answerOf>[0]) => {
    setRefusal(null);
    const a = answerOf(o);
    if (a !== null) live.push(a);
  };
  const choose = (md: Mode) => {
    setMode(md);
    if (md.startsWith("c:")) {
      const c = criteria.find((x) => `c:${x.id}` === md);
      if (c) setSense(c.sense ?? (c.compare === "min" ? "not_below" : "not_above"));
    }
    push({ mode: md });
  };
  const switchUnit = (u: DisplayUnit) => {
    if (typed !== null) setText(String(convert(typed, typedUnit, u)));
    setSeed((s) => convert(s, du, u));
    setDu(u);
  };
  const setFromLine = (x: number) => {
    setMode("yours");
    setText(String(+x.toPrecision(6)));
    push({ mode: "yours", value: x });
  };

  // "yes, my own limit": the number field takes the keys
  const firstMode = useRef(mode);
  useEffect(() => {
    if (mode === "yours" && firstMode.current !== "yours") document.getElementById(`q-limit-${gid}`)?.focus();
    firstMode.current = mode;
  }, [mode, gid]);

  // marks on the line are buttons: a criterion picks it; the material's limit picks the criterion it follows
  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const onClick = (e: MouseEvent) => {
      const g = (e.target as Element).closest(".limit-ghost");
      if (!g) return;
      const i = [...el.querySelectorAll(".limit-ghost")].indexOf(g);
      const gh = ghosts[i];
      if (gh) {
        ghostClick.current = true;
        choose(gh.key.startsWith("m:") ? (`c:${gh.key.slice(2)}` as Mode) : (gh.key as Mode));
        window.setTimeout(() => (ghostClick.current = false), 0);
      }
    };
    el.addEventListener("click", onClick, true);
    return () => el.removeEventListener("click", onClick, true);
  });

  const submit = async () => {
    live.cancel();
    const a = answerOf();
    if (a === null) {
      setRefusal(t("question.b3.need_value"));
      return;
    }
    fly(mode === "none" ? t("question.b3.no_limit_chip") : mode === "yours" ? `${t(sense === "not_above" ? "limit.not_above" : "limit.not_below")} ${formatValue(typedDisplay ?? 0, locale)} ${du.unit}` : crit ? tx(crit.label) : "");
    const r = await flow.answer(card.id, a);
    setRefusal(r ? tx(r) : null);
  };

  // digits: 1 no (when there is a "no"), then yours, then each criterion
  const order: Mode[] = [...(hasNone ? (["none"] as Mode[]) : []), "yours", ...criteria.map((c) => `c:${c.id}` as Mode)];
  useFace({
    onContinue: () => void submit(),
    hints: ["choose", "back"],
    onDigit: (n) => {
      const md = order[n - 1];
      if (md) {
        choose(md);
        if (md !== "yours") focusCard();
      }
    },
    detailKey: `${criteria.length}|${account?.account.text ?? ""}|${JSON.stringify(v)}|${du.unit}`,
    detail: <B3Detail criteria={criteria} materials={materials} account={account} value={v} catUnit={catUnit} du={du} />,
  });

  const shownRefusal = refusal ?? (live.refusal ? tx(live.refusal) : null) ?? (card.refusal && (want || !hasNone) && !(card.refusal.key === "B3.required" && lineValue === null) ? tx(card.refusal) : null);
  const sourceWord = (s: string | null) => (s === "material" ? t("question.b3.src.material") : s === "catalogue" ? t("question.b3.src.catalogue") : s === "yours" ? t("question.b3.src.yours") : t("question.b3.src.nothing"));
  const materialNote = opts.find((o) => o.id === "material")?.note;

  return (
    <div className="q-b3">
      {goal && !goal.complete ? <p className="q-kicker">{goalLine(goal, t, locale)}</p> : null}
      <CardHeader id={headingId(card.id)} prompt={tx(card.prompt)} why={tx(card.why)} size="s" />
      {!hasNone ? <p className="q-required">{t("question.b3.required")}</p> : null}
      <div className="q-b3-choices">
        <OptionList label={tx(card.prompt)}>
          {hasNone ? <OptionRow index={1} label={tx(opts.find((o) => o.id === "none")?.label)} selected={mode === "none"} onSelect={() => (choose("none"), focusCard())} /> : null}
          <OptionRow index={hasNone ? 2 : 1} label={tx(opts.find((o) => o.id === "yours")?.label)} selected={mode === "yours"} onSelect={() => setMode("yours")} />
          {criteria.map((c, i) => {
            const oc = outcome(`catalogue:${c.id}`);
            const over = !!oc?.outranked && oc.source !== "catalogue";
            return (
              <OptionRow
                key={c.id}
                index={(hasNone ? 3 : 2) + i}
                label={
                  <span className="q-crit">
                    <span>{tx(c.label)}</span>
                    <span className="q-crit-v num">{shown(c.value, du, locale)}</span>
                  </span>
                }
                hint={
                  <span className="q-crit-hint">
                    {c.placeholder ? (
                      <span className="q-crit-ph">
                        <span className="q-amber-dot" aria-hidden="true" />
                        {tx(c.placeholder_says ?? c.source)}
                      </span>
                    ) : c.source ? (
                      <span>{tx(c.source)}</span>
                    ) : null}
                    {over && oc?.judged ? (
                      <span className="q-crit-over">
                        {t("question.b3.outranked_before", { source: sourceWord(oc.source), value: shown(oc.judged.value, du, locale) })}
                      </span>
                    ) : null}
                  </span>
                }
                selected={mode === `c:${c.id}`}
                onSelect={() => (choose(`c:${c.id}`), focusCard())}
              />
            );
          })}
        </OptionList>
      </div>
      {materials.length && mode === "none" ? (
        <p className="q-b3-material" title={materialNote ? tx(materialNote) : undefined}>
          <span className="q-b3-material-k">{t("question.b3.material.own")}</span>
          {matMarks.map((m) => (
            <span key={m.value} className="q-b3-material-v">
              {t("question.b3.material.value", { parts: m.ms.map((x) => x.body).join(", "), value: shown(m.value, du, locale) })}
              <span className="q-b3-material-src"> · {tx(m.ms[0].source)}</span>
            </span>
          ))}
          <span className="q-b3-material-how">{t("question.b3.material.how")}</span>
        </p>
      ) : null}

      {want ? (
        <div className="q-line" ref={wrap}>
          {mode === "yours" ? (
            <div className="q-line-row">
              <div className="segmented" role="radiogroup" aria-label={t("question.b3.sense")}>
                {(["not_above", "not_below"] as Sense[]).map((s) => (
                  <button
                    key={s}
                    type="button"
                    role="radio"
                    aria-checked={s === sense}
                    className={`seg ${s === sense ? "is-on" : ""}`}
                    onClick={() => {
                      setSense(s);
                      if (typedDisplay !== null) push({ mode: "yours", sense: s });
                    }}
                  >
                    {t(s === "not_above" ? "limit.not_above" : "limit.not_below")}
                  </button>
                ))}
              </div>
              {units.length > 1 ? <UnitSwitch units={unitNames} value={du.unit} onChange={(u) => switchUnit(units.find((x) => x.unit === u)!)} label={t("question.units")} /> : null}
              <NumberUnitInput
                id={`q-limit-${gid}`}
                label={t("question.b3.value")}
                text={text}
                unit={du.unit}
                units={unitNames}
                autoFocus={!hasNone && mode === "yours"}
                error={null}
                onFocus={(e) => e.currentTarget.select()}
                onText={(s, p) => {
                  setText(s);
                  setMode("yours");
                  if (p.value !== null) {
                    const u = units.find((x) => x.unit === p.unit) ?? du;
                    const d = u === du ? p.value : convert(p.value, u, du);
                    setSeed(d);
                    push({ mode: "yours", value: d });
                  }
                }}
              />
            </div>
          ) : null}
          <div className={`q-line-track ${lineValue === null ? "q-line-empty" : ""}`}>
            <LimitLine
              label={tx(card.prompt)}
              min={bounds.min}
              max={bounds.max}
              value={lineValue}
              sense={lineSense}
              unit={du.unit}
              ghosts={ghosts}
              onChange={(x) => {
                if (!ghostClick.current) setFromLine(x);
              }}
            />
            {mode !== "yours" ? (
            <div className="q-line-foot">
              {units.length > 1 ? <UnitSwitch units={unitNames} value={du.unit} onChange={(u) => switchUnit(units.find((x) => x.unit === u)!)} label={t("question.units")} /> : <span />}
              {lineValue !== null && units.length > 1 ? (
                <p className="q-reads num">
                  {units
                    .filter((u) => u.unit !== du.unit)
                    .slice(0, 2)
                    .map((u) => shown(toCatalogue(lineValue, du), u, locale))
                    .join(" · ")}
                </p>
              ) : null}
            </div>
            ) : null}
          </div>
        </div>
      ) : null}

      {account ? (
        <p className="q-account" title={tx(account.account)}>
          <span className="q-account-text">
            <span className="q-account-k">{t("question.b3.account")}</span> {tx(account.account)}
          </span>
        </p>
      ) : null}
      {shownRefusal ? (
        <p className="refusal" role="alert">
          {shownRefusal}
        </p>
      ) : null}
    </div>
  );
}

function B3Detail({ criteria, materials, account, value, catUnit, du }: { criteria: Criterion[]; materials: MaterialLimit[]; account: Account | null; value: LimitValue; catUnit: string; du: DisplayUnit }) {
  const { t, tx, locale } = useSettings();
  return (
    <section className="facts-section q-detail">
      <dl className="facts">
        <div className="fact">
          <dt>{t("question.b3.detail.stored")}</dt>
          <dd className="num fact-code">
            {value.limit ? `${value.limit.sense} ${formatValue(value.limit.value, locale, 8)} ${catUnit}` : t("detail.none")}
            {value.against ? `  against ${value.against}` : ""}
          </dd>
        </div>
        {value.limit && du.unit !== catUnit ? (
          <div className="fact">
            <dt>{t("question.b3.detail.read_as")}</dt>
            <dd className="num">{shown(value.limit.value, du, locale)}</dd>
          </div>
        ) : null}
      </dl>
      <h3 className="q-detail-title">{t("question.b3.detail.criteria")}</h3>
      {!criteria.length ? <p className="q-detail-note">{t("question.b3.detail.no_criteria")}</p> : null}
      <ul className="q-detail-list">
        {criteria.map((c) => (
          <li key={c.id}>
            <p className="q-detail-k">
              {tx(c.label)} <span className="num q-detail-code">{c.id} · {formatValue(c.value, locale, 6)} {c.unit}</span>
            </p>
            {c.describe ? <p>{tx(c.describe)}</p> : null}
            {c.applies_to ? <p>{t("question.b3.detail.applies", { what: tx(c.applies_to) })}</p> : null}
            {c.source ? <p className={c.placeholder ? "q-detail-warn" : ""}>{t("question.b3.detail.source", { what: tx(c.source) })}</p> : null}
            {c.validity ? <p className="q-detail-note">{tx(c.validity)}</p> : null}
          </li>
        ))}
      </ul>
      {materials.length ? (
        <>
          <h3 className="q-detail-title">{t("question.b3.detail.material")}</h3>
          <ul className="q-detail-list">
            {materials.map((m) => (
              <li key={`${m.body}|${m.criterion}`}>
                <p className="q-detail-k">
                  {m.body} <span className="num q-detail-code">{m.property} · {formatValue(m.value, locale, 6)} {m.unit} · {m.tier}</span>
                </p>
                <p>{m.recipe ? `${m.recipe} · ` : ""}{tx(m.source)}</p>
              </li>
            ))}
          </ul>
        </>
      ) : null}
      {account?.shown.length ? (
        <>
          <h3 className="q-detail-title">{t("question.b3.detail.shown")}</h3>
          <ul className="q-detail-list">
            {account.shown.map((s, i) => (
              <li key={i}>
                <span className="num q-detail-code">{s.source}</span> {tx(s.describe)}
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </section>
  );
}
