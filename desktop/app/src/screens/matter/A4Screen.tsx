/**
 * A4 Başlangıç durumu, on the real service (cards A4.start_temperature and
 * A4.fixed, answered with flow.answer; stored in K by the service).
 *
 * The camera pulls back to the whole system and, for the first time, the
 * stage is tinted by value: every part takes the start temperature's tone on
 * the one value scale, with its legend. One large number, 20 °C; typing K or
 * °C works. "Different for some parts" opens a value per part (and a click on
 * a part goes to its field). Once that is answered, the same card asks whether
 * any part is held at a fixed temperature from outside: parts are picked in
 * the list or on the stage, and a held part carries a lock.
 */
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Card } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { useBottom, useDetail, useDigits, type HintKind } from "../../app/shell";
import { CardHeader, Checklist, EmptyState, ErrorState, GlassCard, LoadingState, NumberUnitInput, UnitSwitch, toggleByDigit } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { stage } from "../../stage/Stage";
import { useStageLayer } from "../../stage/layers";
import { parseNumberWithUnit } from "../../system/units";
import type { ScreenProps } from "../types";
import "./matter.css";

type TUnit = "°C" | "K";
const UNITS: TUnit[] = ["°C", "K"];
const toK = (v: number, u: TUnit) => (u === "K" ? v : v + 273.15);
const fromK = (k: number, u: TUnit) => (u === "K" ? k : k - 273.15);
const show = (n: number) => String(+n.toFixed(2));

interface TempValue {
  value?: number;
  unit?: string;
  celsius?: number;
  per_body?: Record<string, { value: number; unit: string }>;
}

export function A4Screen({ card: given }: ScreenProps) {
  const card = given!;
  const flow = useFlow();
  const { t, tx, locale } = useSettings();
  const m = useMotionPresets();
  const L = useStageLayer("matter-a4");
  const tCard = flow.findCard("A4.start_temperature") as Card | null;
  const fCard = flow.findCard("A4.fixed") as Card | null;
  const onFixed = card.id === "A4.fixed";
  const parts: string[] = useMemo(() => (tCard?.options?.bodies as string[] | undefined) ?? flow.scene?.bodies.map((b) => b.name) ?? [], [tCard, flow.scene]);
  const cardRef = useRef<HTMLElement>(null);

  /* ---------------- the temperature, as typed */
  const stored = (tCard?.value ?? {}) as TempValue;
  const [unit, setUnit] = useState<TUnit>("°C");
  const [text, setText] = useState(() => (stored.per_body ? show(fromK(Object.values(stored.per_body)[0]?.value ?? 293.15, "°C")) : show(fromK(stored.value ?? 293.15, "°C"))));
  const [perPart, setPerPart] = useState(!!stored.per_body);
  const [partText, setPartText] = useState<Record<string, string>>(() =>
    Object.fromEntries(parts.map((p) => [p, stored.per_body?.[p] ? show(fromK(stored.per_body[p].value, "°C")) : show(fromK(stored.value ?? 293.15, "°C"))])),
  );
  const [refusal, setRefusal] = useState<{ field: string; text: string } | null>(null);
  const [fixed, setFixed] = useState<string[]>(() => (Array.isArray(fCard?.value) ? (fCard!.value as string[]) : []));

  const parse = (s: string): { k: number | null; unknown: string | null } => {
    const p = parseNumberWithUnit(s, UNITS);
    if (p.unknownUnit) return { k: null, unknown: p.unknownUnit };
    if (p.value === null) return { k: null, unknown: null };
    return { k: toK(p.value, (p.unit as TUnit | null) ?? unit), unknown: null };
  };
  const common = parse(text).k;
  const temps: Record<string, number | null> = useMemo(
    () => Object.fromEntries(parts.map((p) => [p, perPart ? parse(partText[p] ?? "").k : common])),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [parts, perPart, partText, common, unit],
  );

  /* ---------------- stage: the whole system, tinted by value, with its legend; locks on held parts */
  useEffect(() => {
    const id = window.setTimeout(() => stage.preset("frame"), 30);
    return () => {
      window.clearTimeout(id);
      stage.setValueScale(null);
    };
  }, []);
  const tintKey = JSON.stringify([temps, unit, locale]);
  useEffect(() => {
    const ks = Object.values(temps).filter((k): k is number => k !== null && Number.isFinite(k));
    if (!ks.length) {
      stage.setValueScale(null);
      L.style(null);
      return;
    }
    const lo = Math.min(...ks.map((k) => fromK(k, unit)));
    const hi = Math.max(...ks.map((k) => fromK(k, unit)));
    // one value: every part takes the middle tone; several: the scale spans them, on round ends
    const step = hi - lo > 200 ? 50 : hi - lo > 40 ? 10 : 5;
    const min = hi > lo ? Math.floor((lo - (hi - lo) * 0.08) / step) * step : lo - 50;
    const max = hi > lo ? Math.ceil((hi + (hi - lo) * 0.08) / step) * step : hi + 50;
    stage.setValueScale({ min: +min.toFixed(2), max: +max.toFixed(2), unit, label: t("matter.a4.legend") });
    L.style(Object.fromEntries(parts.map((p) => [p, { value: temps[p] === null ? null : fromK(temps[p]!, unit) }])));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tintKey]);
  const lockKey = JSON.stringify([fixed, onFixed, tintKey]);
  useEffect(() => {
    L.markers(
      fixed.map((b) => {
        const k = temps[b];
        return { body: b, kind: "lock" as const, text: k === null || k === undefined ? undefined : `${show(fromK(k, unit))} ${unit}` };
      }),
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lockKey]);

  // a click on a part: its own field (per part), or held / not held (the second question)
  const latest = useRef({ onFixed, perPart });
  latest.current = { onFixed, perPart };
  useEffect(() => {
    L.pick("body", (hit) => {
      if (!hit) return;
      if (latest.current.onFixed) setFixed((f) => (f.includes(hit.body) ? f.filter((x) => x !== hit.body) : [...f, hit.body]));
      else if (latest.current.perPart) {
        const el = document.getElementById(`a4-t-${cssId(hit.body)}`) as HTMLInputElement | null;
        el?.focus();
        el?.select();
      }
    });
  }, [L]);

  useEffect(() => {
    setRefusal(null);
    if (onFixed) {
      cardRef.current?.focus({ preventScroll: true });
      stage.preset("frame");
    }
  }, [onFixed]);
  // the part whose field has focus glows (the camera stays on the whole system)
  const [glowing, setGlowing] = useState<string | null>(null);
  const G = useStageLayer("matter-a4-focus");
  useEffect(() => {
    G.style(glowing ? { [glowing]: { glow: 0.8 } } : null);
  }, [G, glowing]);

  /* ---------------- answering */
  const unitWire = (u: TUnit) => (u === "°C" ? "C" : "K");
  const answerTemperature = async () => {
    if (flow.busy) return;
    setRefusal(null);
    let value: unknown;
    if (perPart) {
      const per: Record<string, { value: number | string; unit: string }> = {};
      for (const p of parts) {
        const raw = partText[p] ?? "";
        const q = parseNumberWithUnit(raw, UNITS);
        if (q.unknownUnit) return setRefusal({ field: p, text: t("unit.unknown", { u: q.unknownUnit, list: UNITS.join(", ") }) });
        if (q.value === null) return setRefusal({ field: p, text: t("matter.a4.need_number") });
        per[p] = { value: q.value, unit: unitWire((q.unit as TUnit | null) ?? unit) };
      }
      value = { per_body: per };
    } else {
      const q = parseNumberWithUnit(text.trim() || "20 °C", UNITS);
      if (q.unknownUnit) return setRefusal({ field: "common", text: t("unit.unknown", { u: q.unknownUnit, list: UNITS.join(", ") }) });
      if (q.value === null) return setRefusal({ field: "common", text: t("matter.a4.need_number") });
      value = { value: q.value, unit: unitWire((q.unit as TUnit | null) ?? unit) };
    }
    const r = await flow.answer("A4.start_temperature", value as never);
    if (r) setRefusal({ field: perPart ? "parts" : "common", text: tx(r) });
  };
  const answerFixed = async () => {
    if (flow.busy) return;
    const r = await flow.answer("A4.fixed", fixed);
    if (r) setRefusal({ field: "fixed", text: tx(r) });
  };

  const switchUnit = (u: TUnit) => {
    if (u === unit) return;
    const conv = (s: string) => {
      const p = parseNumberWithUnit(s, UNITS);
      if (p.value === null) return s;
      return show(fromK(toK(p.value, (p.unit as TUnit | null) ?? unit), u));
    };
    setText((s) => conv(s));
    setPartText((pt) => Object.fromEntries(Object.entries(pt).map(([k, v]) => [k, conv(v)])));
    setUnit(u);
  };
  /** a unit typed into the big field becomes the card's unit when the field is left */
  const commitTyped = () => {
    const p = parseNumberWithUnit(text, UNITS);
    if (p.unit && p.value !== null) {
      const u = p.unit as TUnit;
      setPartText((pt) => Object.fromEntries(Object.entries(pt).map(([k, v]) => {
        const q = parseNumberWithUnit(v, UNITS);
        return [k, q.value === null ? v : show(fromK(toK(q.value, (q.unit as TUnit | null) ?? unit), u))];
      })));
      setText(show(p.value));
      setUnit(u);
    }
  };

  const openPerPart = () => {
    setPartText(Object.fromEntries(parts.map((p) => [p, text])));
    setPerPart(true);
    window.setTimeout(() => document.getElementById(`a4-t-${cssId(parts[0] ?? "")}`)?.focus(), 60);
  };

  /* ---------------- keys and the bottom row */
  const items = parts.map((p) => ({ id: p, label: p }));
  useDigits((n) => {
    if (onFixed) toggleByDigit(n, items, fixed, setFixed, true);
  });
  const hints: HintKind[] = onFixed ? ["choose", "continue", "back"] : ["continue", "back"];
  useBottom({
    showBack: true,
    showContinue: true,
    canContinue: !flow.busy,
    busy: flow.busy,
    hints,
    onContinue: () => void (onFixed ? answerFixed() : answerTemperature()),
    onBack: () => {
      if (!onFixed && perPart && !stored.per_body) {
        setPerPart(false);
        return;
      }
      flow.back();
    },
  });
  useDetail(<TemperatureDetail />, "matter:a4");

  /* ---------------- render */
  const answeredLine = (() => {
    if (!tCard) return "";
    const v = tCard.value as TempValue;
    if (v.per_body) {
      const ks = Object.values(v.per_body).map((x) => x.value);
      return t("matter.a4.answered.range", { lo: show(fromK(Math.min(...ks), unit)), hi: show(fromK(Math.max(...ks), unit)), u: unit });
    }
    return t("matter.a4.answered", { v: show(fromK(v.value ?? 293.15, unit)), u: unit });
  })();

  return (
    <div className="mt">
      <motion.div
        className="mt-wrap"
        initial={m.reduce ? { opacity: 0 } : { opacity: 0, y: 28 }}
        animate={{ opacity: 1, y: 0, transition: m.reduce ? m.react : { type: "spring", stiffness: 260, damping: 32, delay: 0.1 } }}
        exit={m.reduce ? { opacity: 0, transition: m.react } : { opacity: 0, y: -44, scale: 0.94, transition: { duration: 0.3, ease: [0.4, 0, 1, 1] } }}
      >
        <GlassCard ref={cardRef} tabIndex={-1} width="narrow" className="mt-card a4-card" aria-labelledby={onFixed ? "a4-q2" : "a4-q"}>
          <span className="mt-scrim" aria-hidden="true" />
          <div className="mt-slide">
            {!parts.length ? (
              <EmptyState text={t("matter.no_parts")} />
            ) : (
              <AnimatePresence mode="popLayout" initial={false} custom={flow.direction}>
                {!onFixed ? (
                  <motion.div key="t" className="mt-step" custom={flow.direction} variants={m.card} initial="enter" animate="center" exit="exit">
                    <CardHeader id="a4-q" prompt={tx(tCard?.prompt ?? card.prompt)} why={tx(tCard?.why ?? card.why)} size="s" />
                    {!perPart ? (
                      <div className="a4-big">
                        <NumberUnitInput
                          id="a4-common"
                          label={t("matter.a4.every_part")}
                          text={text}
                          unit={unit}
                          units={UNITS}
                          size="l"
                          autoFocus
                          error={refusal?.field === "common" ? refusal.text : null}
                          onText={(s) => {
                            setText(s);
                            setRefusal(null);
                          }}
                          onFocus={(e) => e.currentTarget.select()}
                          onBlur={commitTyped}
                        />
                        <div className="a4-under">
                          <UnitSwitch units={UNITS} value={unit} onChange={(u) => switchUnit(u as TUnit)} label={t("matter.a4.unit")} />
                          <button type="button" className="mt-link" onClick={openPerPart} disabled={parts.length < 2}>
                            {tx(tCard?.options?.per_body) || t("matter.a4.per_part")}
                          </button>
                        </div>
                        {common !== null ? <p className="a4-stored num">{t("matter.a4.stored", { k: show(common) })}</p> : null}
                      </div>
                    ) : (
                      <div className="a4-parts">
                        <div className="a4-under">
                          <UnitSwitch units={UNITS} value={unit} onChange={(u) => switchUnit(u as TUnit)} label={t("matter.a4.unit")} />
                          <button
                            type="button"
                            className="mt-link"
                            onClick={() => {
                              setPerPart(false);
                              setRefusal(null);
                            }}
                          >
                            {t("matter.a4.same")}
                          </button>
                        </div>
                        <div className="a4-list">
                          {parts.map((p, i) => (
                            <div key={p} className={`a4-row ${refusal?.field === p ? "has-error" : ""}`}>
                              <label htmlFor={`a4-t-${cssId(p)}`} className="a4-row-name">
                                {p}
                              </label>
                              <div className="nu-box">
                                <input
                                  id={`a4-t-${cssId(p)}`}
                                  className="nu-input num"
                                  inputMode="decimal"
                                  value={partText[p] ?? ""}
                                  autoComplete="off"
                                  onFocus={(e) => {
                                    e.currentTarget.select();
                                    setGlowing(p);
                                  }}
                                  onBlur={() => setGlowing((g) => (g === p ? null : g))}
                                  onChange={(e) => {
                                    const v = e.target.value;
                                    setPartText((pt) => ({ ...pt, [p]: v }));
                                    setRefusal(null);
                                  }}
                                  onKeyDown={(e) => {
                                    if (e.key === "Enter" && i < parts.length - 1) {
                                      e.preventDefault();
                                      document.getElementById(`a4-t-${cssId(parts[i + 1])}`)?.focus();
                                    }
                                  }}
                                />
                                <span className="nu-unit">{parseNumberWithUnit(partText[p] ?? "", UNITS).unit ?? unit}</span>
                              </div>
                              {refusal?.field === p ? (
                                <p className="refusal" role="alert">
                                  {refusal.text}
                                </p>
                              ) : null}
                            </div>
                          ))}
                        </div>
                        {refusal?.field === "parts" ? (
                          <p className="refusal" role="alert">
                            {refusal.text}
                          </p>
                        ) : null}
                      </div>
                    )}
                  </motion.div>
                ) : (
                  <motion.div key="f" className="mt-step" custom={flow.direction} variants={m.card} initial="enter" animate="center" exit="exit">
                    <button type="button" className="a4-done" onClick={() => flow.goto("A4.start_temperature")} title={t("matter.a4.change")}>
                      <span className="a4-done-k">{tx(tCard?.prompt)}</span>
                      <span className="a4-done-v num">{answeredLine}</span>
                      <span className="a4-done-edit">{t("matter.a4.change")}</span>
                    </button>
                    <CardHeader id="a4-q2" prompt={tx(card.prompt)} why={tx(card.why)} size="s" />
                    <p className="a4-pick-hint">{t("matter.a4.fixed.hint")}</p>
                    <div className="a4-fixed">
                      <Checklist label={tx(card.prompt)} items={items} value={fixed} onChange={setFixed} noneLabel={t("matter.a4.fixed.none")} />
                    </div>
                    {refusal?.field === "fixed" ? (
                      <p className="refusal" role="alert">
                        {refusal.text}
                      </p>
                    ) : null}
                  </motion.div>
                )}
              </AnimatePresence>
            )}
          </div>
          {flow.busy && !flow.error ? (
            <div className="mt-busy">
              <LoadingState label={t("matter.a4.saving")} />
            </div>
          ) : null}
          {flow.error ? (
            <div className="mt-state">
              <ErrorState title={t("state.error.title")} detail={flow.error.message} retryLabel={t("state.retry")} onRetry={flow.error.retry} />
            </div>
          ) : null}
        </GlassCard>
      </motion.div>
    </div>
  );
}

function cssId(s: string) {
  return s.replace(/[^\w-]+/g, "_");
}

/** Details: what the service stores for each part (K), and which are held */
function TemperatureDetail() {
  const flow = useFlow();
  const { t } = useSettings();
  const bodies = flow.scene?.bodies ?? [];
  return (
    <section className="facts-section mt-detail">
      <h3 className="mt-detail-h">{t("matter.a4.detail.title")}</h3>
      <ul className="mt-props-list">
        {bodies.map((b) => (
          <li key={b.name} className="mt-p">
            <div className="mt-p-head">
              <span className="mt-p-label">{b.name}</span>
              <span className="mt-p-value num">
                {b.temperature_K !== undefined ? +b.temperature_K.toFixed(3) : "–"}
                <span className="mt-unit"> K</span>
              </span>
            </div>
            {b.fixed_temperature ? <div className="mt-p-src"><span className="mt-tier">{t("matter.a4.detail.held")}</span></div> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}
