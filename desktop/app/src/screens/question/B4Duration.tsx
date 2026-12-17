/**
 * B4 "How long shall we watch it?" (-> schedule.t_end). One number
 * and its unit, the same time read back underneath ("1 262 400 000 s = 40
 * years"), preset chips. The service leaves the card out for a type without a
 * clock. The Detail drawer holds the step (schedule.set, with what the core
 * defaults it to and the core's own refusal under the field), the record
 * interval with the service's note that the core records every step, and in
 * Expert the integrator and its tolerances.
 */
import { useState, type KeyboardEvent } from "react";
import { api, Refused, type Card, type Flow, type Json, type Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { CardHeader, DurationInput, NumberUnitInput, readDuration, SECONDS, type DurationValue, type TimeUnit } from "../../components";
import { preferredUnit, shown, toDisplay, type DisplayUnit } from "./units";
import { headingId, useFace, useFly } from "./face";

export function B4Face({ card }: { card: Card }) {
  const flow = useFlow();
  const fly = useFly();
  const { t, tx, locale } = useSettings();
  const units = (card.options?.units ?? ["s", "min", "h", "day", "year"]) as TimeUnit[];
  const v = (card.value ?? card.default ?? {}) as { value?: number; unit?: TimeUnit };
  // the unit the person typed it in (shown_unit), as the study keeps it
  const [d, setD] = useState<DurationValue>({ value: v.value ?? 1, unit: ((v as { shown_unit?: string }).shown_unit as TimeUnit) ?? (v.unit as TimeUnit) ?? "h" });
  const [refusal, setRefusal] = useState<string | null>(null);
  const seconds = d.value !== null ? d.value * SECONDS[d.unit] : null;

  const submit = async () => {
    if (d.value === null) return;
    fly(readDuration(seconds ?? 0, t as never, locale));
    const r = await flow.answer(card.id, { value: d.value, unit: d.unit });
    setRefusal(r ? tx(r) : null);
  };

  useFace({
    onContinue: () => void submit(),
    canContinue: d.value !== null,
    hints: ["back"],
    detailKey: `b4|${JSON.stringify((card as Card & { detail?: Json }).detail ?? null)}`,
    detail: <B4Detail card={card} />,
  });

  return (
    <div className="q-b4">
      <CardHeader id={headingId(card.id)} prompt={tx(card.prompt)} why={tx(card.why)} size="s" />
      <DurationInput
        id="q-duration"
        label={t("question.b4.label")}
        value={d}
        units={units}
        autoFocus
        error={refusal ?? (card.refusal ? tx(card.refusal) : null)}
        onChange={(x) => {
          setRefusal(null);
          setD(x);
        }}
      />
    </div>
  );
}


/** B4.duration's `detail`: what the study holds for the clock, and what the core does without it */
interface ClockItem {
  value: number | string | null;
  default: number | string | null;
  unit?: string;
  display_units?: DisplayUnit[];
  choices?: string[];
  read_by: string | null;
  note?: Txt | null;
}
type ClockDetail = Partial<Record<"dt" | "output_every" | "integrator" | "rtol" | "atol", ClockItem>>;

/**
 * The step, the record interval and (Expert) the integrator and its
 * tolerances, set through schedule.set: the core's own solver check judges
 * each, and its refusal stands under the field it is about.
 */
function B4Detail({ card }: { card: Card }) {
  const flow = useFlow();
  const { t, tx, locale, expert } = useSettings();
  const d = ((card as Card & { detail?: ClockDetail }).detail ?? {}) as ClockDetail;
  const dtUnits = d.dt?.display_units ?? [{ unit: "s", scale: 1, offset: 0, catalogue_unit: "s" }];
  const dtValue = typeof d.dt?.value === "number" ? d.dt.value : null;
  const [du, setDu] = useState<DisplayUnit>(() => preferredUnit(dtUnits, dtValue));
  const [dtText, setDtText] = useState(dtValue === null ? "" : String(+toDisplay(dtValue, preferredUnit(dtUnits, dtValue)).toPrecision(8)));
  const [rtol, setRtol] = useState(d.rtol?.value === null || d.rtol?.value === undefined ? "" : String(d.rtol.value));
  const [atol, setAtol] = useState(d.atol?.value === null || d.atol?.value === undefined ? "" : String(d.atol.value));
  const [refused, setRefused] = useState<{ field: string; text: string } | null>(null);
  const [kept, setKept] = useState<string | null>(null);

  const send = async (field: string, params: Record<string, Json>) => {
    setRefused(null);
    setKept(null);
    try {
      await flow.geometry(() => api.call<{ detail: ClockDetail; flow: Flow }>("schedule.set", params));
      setKept(field);
    } catch (e) {
      if (e instanceof Refused) setRefused({ field, text: tx(e.text) });
    }
  };
  const num = (s: string): Json => {
    const v = Number(s.replace(",", ".").trim());
    return s.trim() && Number.isFinite(v) ? v : s.trim();
  };
  const onEnter = (f: () => void) => (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.preventDefault();
      e.stopPropagation();
      f();
    }
  };
  const keepDt = () => void send("dt", { dt: { value: num(dtText), unit: du.unit } });
  const fmtDefault = (it: ClockItem | undefined, unit = "") =>
    it?.default === null || it?.default === undefined ? t("detail.none") : `${typeof it.default === "number" ? short(it.default) : it.default}${unit ? ` ${unit}` : ""}`;
  const err = (f: string) => (refused?.field === f ? refused.text : null);
  const outUnits = d.output_every?.display_units ?? dtUnits;

  return (
    <section className="facts-section q-detail q-b4-detail">
      <h3 className="q-detail-title">{t("question.b4.detail.title")}</h3>

      <div className="q-b4-field">
        <div className="q-b4-row">
          <NumberUnitInput
            id="q-b4-dt"
            label={t("question.b4.detail.dt")}
            text={dtText}
            unit={du.unit}
            units={dtUnits.map((u) => u.unit)}
            error={err("dt")}
            hint={kept === "dt" ? t("question.b4.detail.kept") : t("question.b4.detail.default", { v: fmtDefault(d.dt, "s") })}
            onText={(s, p) => {
              setDtText(s);
              setKept(null);
              const u = dtUnits.find((x) => x.unit === p.unit);
              if (u && u.unit !== du.unit) {
                setDu(u);
                setDtText(String(p.value ?? ""));
              }
            }}
            onKeyDown={onEnter(keepDt)}
          />
          <button type="button" className="btn btn-quiet q-b4-keep" onClick={keepDt}>
            {t("question.b4.detail.keep")}
          </button>
        <div className="segmented q-b4-units" role="radiogroup" aria-label={t("question.units")}>
          {dtUnits.slice(0, 3).map((u) => (
            <button
              key={u.unit}
              type="button"
              role="radio"
              aria-checked={u.unit === du.unit}
              className={`seg ${u.unit === du.unit ? "is-on" : ""}`}
              onClick={() => {
                const v = Number(dtText.replace(",", "."));
                if (dtText.trim() && Number.isFinite(v)) setDtText(String(+((v * du.scale) / u.scale).toPrecision(8)));
                setDu(u);
              }}
            >
              {u.unit}
            </button>
          ))}
        </div>
        </div>
      </div>

      <dl className="facts">
        <div className="fact">
          <dt>{t("question.b4.detail.record")}</dt>
          <dd className="num">{typeof d.output_every?.value === "number" ? shown(d.output_every.value, preferredUnit(outUnits, d.output_every.value), locale) : t("detail.none")}</dd>
        </div>
      </dl>
      {d.output_every?.note ? <p className="q-detail-note">{tx(d.output_every.note)}</p> : null}

      {expert ? (
        <>
          <div className="q-b4-field">
            <span className="nu-label">{t("question.b4.detail.integrator")}</span>
            <div className="segmented" role="radiogroup" aria-label={t("question.b4.detail.integrator")}>
              {(d.integrator?.choices ?? ["ros2", "rk45", "rk4"]).map((c) => (
                <button key={c} type="button" role="radio" aria-checked={d.integrator?.value === c} className={`seg num ${d.integrator?.value === c ? "is-on" : ""}`} onClick={() => void send("integrator", { integrator: c })}>
                  {c}
                </button>
              ))}
            </div>
            <p className={err("integrator") ? "refusal" : "nu-hint"} role={err("integrator") ? "alert" : undefined}>
              {err("integrator") ?? (kept === "integrator" ? t("question.b4.detail.kept") : t("question.b4.detail.default", { v: fmtDefault(d.integrator) }))}
            </p>
          </div>
          {(["rtol", "atol"] as const).map((k) => {
            const it = d[k];
            const text = k === "rtol" ? rtol : atol;
            const set = k === "rtol" ? setRtol : setAtol;
            const keep = () => void send(k, { [k]: num(text) });
            const isSet = it?.value !== null && it?.value !== undefined;
            return (
              <div key={k} className="q-b4-field">
                <div className="q-b4-row">
                  <NumberUnitInput
                    id={`q-b4-${k}`}
                    label={t(k === "rtol" ? "question.b4.detail.rtol" : "question.b4.detail.atol")}
                    text={text}
                    unit=""
                    units={[]}
                    error={err(k)}
                    hint={kept === k ? t("question.b4.detail.kept") : isSet ? t("question.b4.detail.default", { v: fmtDefault(it) }) : t("question.b4.detail.unset", { v: fmtDefault(it) })}
                    onText={(s) => {
                      set(s);
                      setKept(null);
                    }}
                    onKeyDown={onEnter(keep)}
                  />
                  <button type="button" className="btn btn-quiet q-b4-keep" onClick={keep}>
                    {t("question.b4.detail.keep")}
                  </button>
                </div>
                {isSet ? (
                  <button
                    type="button"
                    className="btn btn-quiet q-b4-clear"
                    onClick={() => {
                      set("");
                      void send(k, { clear: [k] });
                    }}
                  >
                    {t("question.b4.detail.clear")}
                  </button>
                ) : null}
              </div>
            );
          })}
        </>
      ) : (
        <p className="q-detail-note">{t("question.b4.detail.expert")}</p>
      )}
    </section>
  );
}

function short(v: number): string {
  return Math.abs(v) < 1e-3 && v !== 0 ? v.toExponential(0) : String(+v.toPrecision(6));
}
