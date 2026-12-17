/**
 * B2, the goal: four small cards in one mounted card,
 * the ones that do not apply skipped (the service leaves them out):
 *
 *   B2.quantity  "What is your question about?"  search + three suggestions;
 *                the 12 field headings only behind "show all"
 *   B2.where     "Where?"  the stage comes forward; parts glow on hover and
 *                are picked by click (several); a keyboard list too; none =
 *                anywhere
 *   B2.form      "What do you want to see about it?"  four tiles, several on:
 *                one number, its course over time, its spread through the part,
 *                everything; each drawn as the form itself; the card says that
 *                the run keeps everything whatever is chosen
 *   B2.reduce    "Which value?"  drawings, not words; a face or a point is
 *                picked on the stage; only what catalog.reductions offers;
 *                asked only while "one number" is chosen
 *   B2.at        "When?"  any time (default) or one moment on a timeline
 */
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { stage } from "../../stage/Stage";
import { api, type AnswerForm, type AnswerFormOption, type Card, type SceneBody, type Txt } from "../../api";
import { appText } from "../../i18n/text";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { CardHeader, Checklist, DurationInput, ErrorState, LoadingState, NumberUnitInput, OptionList, OptionRow, SearchBox, SECONDS, readDuration, toggleByDigit, type DurationValue, type TimeUnit } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { useStageLayer } from "../../stage/layers";
import { parseNumberWithUnit } from "../../system/units";
import { en, type MessageKey } from "../../i18n";
import { FormDrawing, ReduceDrawing } from "./drawings";
import { focusCard, headingId, useFace, useFly, usePresent, useStagePick } from "./face";
import { FORMS, formWord, goalIdOf, goalLine, goals, parseReduce, quantityLabel } from "./goals";
import { useQuantities } from "./quantities";

const STEPS = ["quantity", "where", "form", "reduce", "at"] as const;
type Step = (typeof STEPS)[number];

export function B2Face({ card }: { card: Card }) {
  const flow = useFlow();
  const { t, tx, locale } = useSettings();
  useQuantities();
  const m = useMotionPresets();
  const step = card.id.split(":")[0].split(".")[1] as Step;
  const gid = card.goal ?? goalIdOf(card.id);
  // on the form step the tiles as they are switched, before Continue stores them: the steps and "So far" follow
  const [live, setLive] = useState<{ card: string; forms: AnswerForm[] } | null>(null);
  const liveForms = step === "form" && live?.card === card.id ? live.forms : null;
  const has = (s: Step) => s === "quantity" || !!(gid && flow.findCard(`B2.${s}:${gid}`));
  // "which value" and "when" are asked only with one number: they leave the steps as soon as one number is off, and come back with it
  const present = STEPS.filter((s) => ((s === "reduce" || s === "at") && liveForms ? liveForms.includes("number") && has("where") : has(s)));
  const all = goals(flow.flow);
  const goal = gid ? all.find((g) => g.id === gid) : null;
  const index = gid ? all.findIndex((g) => g.id === gid) + 1 : all.length + 1;
  const si = present.indexOf(step);
  const shape = goal && liveForms?.length ? { ...goal, forms: liveForms } : goal;
  const self = useRef<HTMLDivElement>(null);
  useCardPattern(self);

  return (
    <div className="q-b2" ref={self}>
      <div className="q-steps">
        <span className="q-steps-title">{t("question.b2.goal_n", { n: index })}</span>
        <ol className="steps">
          {present.map((s, i) => (
            <li key={s} className={`step ${i < si ? "is-done" : i === si ? "is-current" : ""}`} aria-current={i === si ? "step" : undefined}>
              <span className="step-bar" />
              <span className="step-label">{t(`question.b2.step.${s}` as MessageKey)}</span>
            </li>
          ))}
        </ol>
      </div>
      <div className="q-b2-slide">
        <AnimatePresence mode="popLayout" custom={flow.direction} initial={false}>
          <motion.div key={card.id} className="q-b2-step" custom={flow.direction} variants={m.card} initial="enter" animate="center" exit="exit">
            {step === "quantity" ? <QuantityStep card={card} /> : step === "where" ? <WhereStep card={card} /> : step === "form" ? <FormStep card={card} onForms={(forms) => setLive({ card: card.id, forms })} /> : step === "reduce" ? <ReduceStep card={card} /> : <AtStep card={card} />}
          </motion.div>
        </AnimatePresence>
      </div>
      {goal?.quantity && step !== "quantity" ? (
        <p className="q-b2-shape">
          <span className="q-b2-shape-k">{t("question.b2.taking_shape")}</span> {liveForms && !liveForms.length ? tx(appText("B2.form.refusal.empty")) : goalLine(shape ?? goal, t, locale)}
        </p>
      ) : null}
    </div>
  );
}

/**
 * The card pattern: the bottom row outside the card, aligned with its left edge
 * (56 px right of the station rail); the system in the middle of the room the card leaves,
 * 70 % of that room's height (setFraming). Both are given back when the face leaves.
 */
function useCardPattern(self: React.RefObject<HTMLElement>) {
  useLayoutEffect(() => {
    const root = document.documentElement;
    root.style.setProperty("--bottom-left", "calc(var(--rail-right) + 56px)");
    return () => {
      root.style.removeProperty("--bottom-left");
    };
  }, []);
  useEffect(() => {
    const card = self.current?.closest(".q-card") as HTMLElement | null;
    if (!card) return;
    let last = "";
    const frame = () => {
      const r = card.getBoundingClientRect();
      const bottom = document.querySelector(".bottom-row")?.getBoundingClientRect();
      // the room: from the card's right edge to the window's, between the sentence bar and the bottom row
      const room = { left: Math.round(r.right), top: 96, right: window.innerWidth - 24, bottom: Math.round(bottom ? bottom.top - 12 : window.innerHeight - 90) };
      const key = JSON.stringify(room);
      if (key === last) return;
      last = key;
      stage.setFraming({ room, fill: 0.7 });
    };
    frame();
    // once more after the card has risen into place
    const settle = window.setTimeout(frame, 450);
    const ro = new ResizeObserver(frame);
    ro.observe(card);
    window.addEventListener("resize", frame);
    return () => {
      window.clearTimeout(settle);
      ro.disconnect();
      window.removeEventListener("resize", frame);
      stage.setFraming(null);
    };
  }, [self]);
}

/* ================================================================ B2.1 which number */

interface Quantity {
  name: string;
  unit: string;
  help: Txt | null;
  kind: string;
  scope: string;
  bodies: string[];
}
interface QGroup {
  id: string;
  label: Txt;
  quantities: Quantity[];
}
interface QCatalog {
  groups: QGroup[];
  suggested: string[];
  suggestion_rule: Txt | null;
  not_reachable_here: Quantity[];
}

function QuantityStep({ card }: { card: Card }) {
  const flow = useFlow();
  const fly = useFly();
  const { t, tx, locale } = useSettings();
  const name = (id: string) => quantityLabel(id, locale);
  // a heading of the catalogue (g4catalog.FIELDS) by the app's own words for it, else the catalogue's
  const groupName = (g: QGroup) => (`question.field.${g.id}` in en ? t(`question.field.${g.id}` as MessageKey) : tx(g.label));
  const [cat, setCat] = useState<{ state: "loading" } | { state: "error"; message: string } | { state: "ready"; data: QCatalog }>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [q, setQ] = useState("");
  const [all, setAll] = useState(false);
  const [sel, setSel] = useState<string>((card.value as string) || (card.default as string) || "");
  const [refusal, setRefusal] = useState<string | null>(null);
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let dead = false;
    setCat({ state: "loading" });
    api.call<QCatalog>("catalog.goal_quantities").then(
      (data) => !dead && setCat({ state: "ready", data }),
      (e) => !dead && setCat({ state: "error", message: e instanceof Error ? e.message : String(e) }),
    );
    return () => {
      dead = true;
    };
  }, [attempt]);

  const data = cat.state === "ready" ? cat.data : null;
  const flat = useMemo(() => (data ? data.groups.flatMap((g) => g.quantities.map((x) => ({ ...x, group: g }))) : []), [data]);
  const suggested: string[] = data?.suggested ?? card.options?.suggested ?? [];
  const s = q.trim().toLowerCase();
  const shown: { group: QGroup | null; items: Quantity[] }[] = useMemo(() => {
    if (!data) return [];
    if (s) {
      // by its name in the person's language, its English name, its id, or its help sentence
      const hit = (x: Quantity) =>
        x.name.toLowerCase().includes(s.replace(/ /g, "_")) ||
        name(x.name).toLocaleLowerCase(locale).includes(s) ||
        quantityLabel(x.name, "en").toLowerCase().includes(s) ||
        (x.help ? tx(x.help).toLowerCase().includes(s) : false);
      return data.groups.map((g) => ({ group: g, items: g.quantities.filter(hit) })).filter((g) => g.items.length);
    }
    if (all) return data.groups.map((g) => ({ group: g, items: g.quantities }));
    const top = suggested.map((n) => flat.find((x) => x.name === n)).filter(Boolean) as Quantity[];
    const extra = sel && !suggested.includes(sel) ? flat.filter((x) => x.name === sel) : [];
    return [{ group: null, items: [...top, ...extra] }];
  }, [data, s, all, suggested, flat, sel, tx, locale]); // eslint-disable-line react-hooks/exhaustive-deps
  const visible = shown.flatMap((g) => g.items);

  // a search narrows the list: the first hit is what Enter takes, unless the selection is among the hits
  useEffect(() => {
    if (s && visible.length && !visible.some((x) => x.name === sel)) setSel(visible[0].name);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [s, visible.length]);

  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>(".is-selected")?.scrollIntoView({ block: "nearest" });
  }, [sel]);

  // a letter typed anywhere on the card goes into the search (digits still pick the suggestions)
  const present = usePresent();
  useEffect(() => {
    if (!present) return;
    const onKey = (e: globalThis.KeyboardEvent) => {
      const a = document.activeElement as HTMLElement | null;
      if (e.ctrlKey || e.altKey || e.metaKey || e.key.length !== 1 || !/\p{L}/u.test(e.key)) return;
      if (a?.matches("input, textarea") || a?.closest(".drawer, .bar-slot")) return;
      document.querySelector<HTMLInputElement>('.q-face[data-present="true"] .q-quantity .search-input')?.focus();
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [present]);

  const move = (d: number) => {
    if (!visible.length) return;
    const i = visible.findIndex((x) => x.name === sel);
    setSel(visible[Math.max(0, Math.min(visible.length - 1, i + d))].name);
  };
  const onKey = (e: KeyboardEvent) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      move(e.key === "ArrowDown" ? 1 : -1);
    }
  };

  const submit = async () => {
    if (!sel) return;
    fly(name(sel));
    const r = await flow.answer(card.id, sel);
    setRefusal(r ? tx(r) : null);
  };

  useFace({
    onContinue: () => void submit(),
    canContinue: !!sel && cat.state === "ready",
    hints: ["choose", "back"],
    onDigit: (n) => {
      const x = !s && !all ? visible[n - 1] : null;
      if (x) setSel(x.name);
    },
    onBack: () => void back(),
    detailKey: `${cat.state}`,
    detail: data ? <QuantityDetail data={data} /> : null,
  });

  /** leaving a new second goal before it has a number takes the "add another" back */
  const back = async () => {
    if (card.id === "B2.quantity:new" && goals(flow.flow).length) {
      try {
        await flow.geometry(() => api.answer("B2.more", "done"));
      } catch {
        /* the error is shown by the flow */
      }
      flow.goto("B2.more");
      return;
    }
    flow.back();
  };

  return (
    <>
      <CardHeader id={headingId(card.id)} prompt={tx(card.prompt)} why={tx(card.why)} size="s" />
      <div className="q-quantity" onKeyDown={onKey}>
        <SearchBox label={t("question.b2.search")} value={q} onValue={setQ} placeholder={t("question.b2.search")} />
        {cat.state === "loading" ? (
          <div className="q-state">
            <LoadingState label={t("question.b2.loading_quantities")} />
          </div>
        ) : cat.state === "error" ? (
          <div className="q-state">
            <ErrorState title={t("question.state.catalog_error")} detail={cat.message} retryLabel={t("state.retry")} onRetry={() => setAttempt((a) => a + 1)} />
          </div>
        ) : (
          <div ref={listRef} className={`q-qlist ${s || all ? "is-long" : ""}`} role="listbox" aria-label={tx(card.prompt)}>
            {shown.map((g) => (
              <div key={g.group?.id ?? "top"} role="group" aria-label={g.group ? groupName(g.group) : t("question.b2.suggested")}>
                {g.group ? <p className="q-qgroup">{groupName(g.group)}</p> : null}
                {g.items.map((x) => {
                  const i = visible.indexOf(x);
                  const digit = !s && !all && i < 9 ? i + 1 : null;
                  return (
                    <button
                      key={x.name}
                      type="button"
                      role="option"
                      aria-selected={x.name === sel}
                      className={`q-qrow ${x.name === sel ? "is-selected" : ""}`}
                      onClick={() => {
                        setSel(x.name);
                        focusCard();
                      }}
                      onDoubleClick={() => void submit()}
                    >
                      {digit ? (
                        <kbd className="option-key" aria-hidden="true">
                          {digit}
                        </kbd>
                      ) : null}
                      <span className="option-text">
                        <span className="option-label">{name(x.name)}</span>
                        {x.help && tx(x.help).toLocaleLowerCase(locale) !== name(x.name).toLocaleLowerCase(locale) ? <span className="option-hint">{tx(x.help)}</span> : null}
                      </span>
                      <span className="q-unit num">{x.unit === "K" ? "°C" : x.unit || t("question.b2.no_unit")}</span>
                    </button>
                  );
                })}
              </div>
            ))}
            {!visible.length ? <p className="state state-empty">{t("search.no_match", { q })}</p> : null}
          </div>
        )}
        {data && !s ? (
          <button type="button" className="btn btn-quiet q-showall" onClick={() => setAll((a) => !a)}>
            {all ? t("question.b2.show_fewer") : t("question.b2.show_all", { n: flat.length, groups: data.groups.length })}
          </button>
        ) : null}
        {refusal || card.refusal ? (
          <p className="refusal" role="alert">
            {refusal ?? tx(card.refusal)}
          </p>
        ) : null}
      </div>
    </>
  );
}

function QuantityDetail({ data }: { data: QCatalog }) {
  const { t, tx } = useSettings();
  const n = data.groups.reduce((a, g) => a + g.quantities.length, 0);
  return (
    <section className="facts-section q-detail">
      <p>{t("question.b2.detail.count", { n, groups: data.groups.length, out: data.not_reachable_here.length })}</p>
      {data.suggestion_rule ? <p className="q-detail-note">{tx(data.suggestion_rule)}</p> : null}
      {data.not_reachable_here.length ? (
        <>
          <h3 className="q-detail-title">{t("question.b2.detail.not_here")}</h3>
          <p className="num q-detail-code">{data.not_reachable_here.map((x) => x.name).join(", ")}</p>
        </>
      ) : null}
    </section>
  );
}

/* ================================================================ B2.2 where */

function WhereStep({ card }: { card: Card }) {
  const flow = useFlow();
  const fly = useFly();
  const { t, tx } = useSettings();
  const bodies: string[] = card.options?.bodies ?? [];
  const [v, setV] = useState<string[]>(Array.isArray(card.value) ? (card.value as string[]) : []);
  const [hover, setHover] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const L = useStageLayer(`q-where-${useId()}`);
  const items = bodies.map((b) => ({ id: b, label: b }));
  const toggle = (b: string) => setV((p) => (p.includes(b) ? p.filter((x) => x !== b) : [...p, b]));

  useEffect(() => {
    const st: Record<string, { glow?: number; emphasis?: number }> = {};
    for (const b of bodies) {
      const on = v.includes(b);
      st[b] = { glow: on ? 0.85 : hover === b ? 0.55 : 0, emphasis: v.length && !on && hover !== b ? 0.5 : 1 };
    }
    L.style(st);
    L.markers(v.map((b) => ({ body: b, kind: "label" as const, text: b })));
  }, [v, hover, bodies.join("|")]); // eslint-disable-line react-hooks/exhaustive-deps

  useStagePick(true, "body", (hit) => {
    if (hit?.body && bodies.includes(hit.body)) toggle(hit.body);
  });

  const submit = async () => {
    fly(v.length ? v.join(", ") : tx(card.options?.anywhere));
    const r = await flow.answer(card.id, v);
    setRefusal(r ? tx(r) : null);
  };

  useFace({
    onContinue: () => void submit(),
    hints: ["choose", "back"],
    onDigit: (n) => toggleByDigit(n, items, v, setV, true),
    stage: "forward",
  });

  return (
    <>
      <CardHeader id={headingId(card.id)} prompt={tx(card.prompt)} why={t("question.b2.where.hint")} size="s" />
      <div className="q-where" onMouseLeave={() => setHover(null)}>
        {!bodies.length ? (
          <p className="state state-empty">{t("question.b2.where.empty")}</p>
        ) : (
          <div
            onMouseOver={(e) => setHover(((e.target as HTMLElement).closest("[data-index]") as HTMLElement | null)?.innerText.split("\n")[0]?.trim() ?? null)}
            onFocus={(e) => setHover(((e.target as HTMLElement).closest("[data-index]") as HTMLElement | null)?.innerText.split("\n")[0]?.trim() ?? null)}
          >
            <Checklist
              label={tx(card.prompt)}
              items={items}
              value={v}
              onChange={(x) => {
                setV(x);
                focusCard();
              }}
              noneLabel={tx(card.options?.anywhere)}
            />
          </div>
        )}
        <p className="q-where-now" aria-live="polite">
          {v.length ? t("question.b2.where.picked", { list: v.join(", ") }) : tx(card.options?.anywhere)}
        </p>
        {refusal || card.refusal ? (
          <p className="refusal" role="alert">
            {refusal ?? tx(card.refusal)}
          </p>
        ) : null}
      </div>
    </>
  );
}

/* ================================================================ B2.form what to see */

/**
 * Four tiles, several on at once: digits 1-4 toggle, a click toggles, Enter
 * goes on. A form the service marks `available: false` is drawn off with its
 * `why_not` in place of its help. The card's why (the run keeps everything it
 * computes; this orders the answer) stays on the card: it is what the choice
 * means. As tiles are switched, the face's steps and its "So far" line follow
 * (B2Face): without "one number" the "which value" step leaves at once, before
 * Continue removes its card.
 */
function FormStep({ card, onForms }: { card: Card; onForms(forms: AnswerForm[]): void }) {
  const flow = useFlow();
  const fly = useFly();
  const { tx, locale } = useSettings();
  const options = ((Array.isArray(card.options) ? card.options : []) as AnswerFormOption[]).filter((o) => FORMS.includes(o.id));
  const usable = (o: AnswerFormOption) => o.available !== false;
  const initial = (): AnswerForm[] => {
    const v = Array.isArray(card.value) ? (card.value as string[]) : Array.isArray(card.default) ? (card.default as string[]) : ["number"];
    return options.filter((o) => usable(o) && v.includes(o.id)).map((o) => o.id);
  };
  const [on, setOn] = useState<AnswerForm[]>(initial);
  const [refusal, setRefusal] = useState<string | null>(null);
  // the part the goal speaks of glows on the stage (every part when it asks anywhere)
  const L = useStageLayer(`q-form-${useId()}`);
  const gid = card.goal ?? goalIdOf(card.id);
  const where = ((gid ? flow.findCard(`B2.where:${gid}`)?.value : null) as string[] | null) ?? [];
  const named = where.length ? where : (flow.scene?.bodies ?? []).map((b) => b.name);
  useEffect(() => {
    L.style(Object.fromEntries(named.map((n) => [n, { glow: 0.3 }])));
  }, [named.join("|")]); // eslint-disable-line react-hooks/exhaustive-deps
  // in the card's own order, whatever order they were switched on in
  const chosen = options.filter((o) => on.includes(o.id)).map((o) => o.id);
  const chosenKey = chosen.join(",");
  // the face's "So far" line follows (it keys what it is told by this card's id, so a leaving step cannot steer it)
  useEffect(() => {
    onForms(chosen);
  }, [chosenKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const toggle = (o: AnswerFormOption | undefined) => {
    if (!o || !usable(o)) return;
    setRefusal(null);
    setOn((p) => (p.includes(o.id) ? p.filter((x) => x !== o.id) : [...p, o.id]));
  };

  const submit = async () => {
    if (!chosen.length) {
      setRefusal(tx(appText("B2.form.refusal.empty")));
      return;
    }
    fly(chosen.map((f) => formWord(f, locale)).join(", "));
    const r = await flow.answer(card.id, chosen);
    setRefusal(r ? tx(r) : null);
  };

  useFace({
    onContinue: () => void submit(),
    canContinue: chosen.length > 0,
    hints: ["choose", "back"],
    onDigit: (n) => toggle(options[n - 1]),
    detailKey: `form|${chosen.join(",")}`,
    detail: <FormDetail card={card} chosen={chosen} />,
  });

  return (
    <>
      <CardHeader id={headingId(card.id)} prompt={tx(card.prompt)} why={tx(card.why)} size="s" />
      <div className="q-forms" role="group" aria-label={tx(card.prompt)}>
        {options.map((o, i) => {
          const isOn = on.includes(o.id);
          const off = !usable(o);
          return (
            <button
              key={o.id}
              type="button"
              role="checkbox"
              aria-checked={isOn}
              aria-disabled={off || undefined}
              aria-describedby={`q-form-help-${o.id}`}
              className={`q-ftile ${isOn ? "is-on" : ""} ${off ? "is-off" : ""}`}
              data-form={o.id}
              onClick={() => {
                toggle(o);
                focusCard();
              }}
            >
              <span className="q-ftile-top">
                <span className="q-ftile-drawing">
                  <FormDrawing form={o.id} />
                </span>
                <span className="q-ftile-marks" aria-hidden="true">
                  <span className="check-box">
                    <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.6">
                      <path d="M2 5.2 L4.2 7.4 L8 2.8" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  </span>
                  <kbd className="option-key">{i + 1}</kbd>
                </span>
              </span>
              <span className="q-ftile-label">{tx(o.label)}</span>
              <span id={`q-form-help-${o.id}`} className="q-ftile-help" title={off && o.why_not ? tx(o.why_not) : tx(o.help)}>
                {off && o.why_not ? tx(o.why_not) : tx(o.help)}
              </span>
            </button>
          );
        })}
      </div>
      {refusal || card.refusal ? (
        <p className="refusal" role="alert">
          {refusal ?? tx(card.refusal)}
        </p>
      ) : null}
    </>
  );
}

function FormDetail({ card, chosen }: { card: Card; chosen: AnswerForm[] }) {
  const { t, tx } = useSettings();
  const options = (Array.isArray(card.options) ? card.options : []) as AnswerFormOption[];
  return (
    <section className="facts-section q-detail">
      <h3 className="q-detail-title">{t("question.b2.form.detail")}</h3>
      <p className="q-detail-note">{tx(card.why)}</p>
      <ul className="q-detail-list">
        {options.map((o) => (
          <li key={o.id}>
            <p className="q-detail-k">
              <span className="num q-detail-code">{o.id}</span> {tx(o.label)}
            </p>
            <p className="q-detail-note">{o.available === false && o.why_not ? tx(o.why_not) : tx(o.help)}</p>
          </li>
        ))}
      </ul>
      <p className="q-detail-note">
        <span className="num q-detail-code">{card.writes}</span> = <span className="num q-detail-code">[{chosen.map((f) => `"${f}"`).join(", ")}]</span>
      </p>
    </section>
  );
}

/* ================================================================ B2.3 which value */

interface Offered {
  operator: string;
  written: string;
  describe: Txt | null;
  offered: boolean;
  refused: Txt | null;
  takes: string | null;
}

const TILE_OPS = ["own", "max", "min", "volume_mean", "surface_mean", "probe", "sum"];
const EXTRA_OPS = ["mean", "fraction_above", "volume_above"];

export function facesOf(b: SceneBody | null | undefined): string[] {
  if (!b) return [];
  const bore = (b.size?.inner_diameter ?? 0) > 0;
  if (b.shape === "box") return ["xmin", "xmax", "ymin", "ymax", "zmin", "zmax"];
  if (b.shape === "tube") return bore ? ["outer", "inner", "top", "bottom"] : ["outer", "top", "bottom"];
  if (b.shape === "sphere") return bore ? ["outer", "inner"] : ["outer"];
  return [];
}

function ReduceStep({ card }: { card: Card }) {
  const flow = useFlow();
  const fly = useFly();
  const { t, tx, locale, expert } = useSettings();
  const gid = card.goal ?? goalIdOf(card.id)!;
  const quantity: string = card.options?.quantity ?? "";
  const where = (flow.findCard(`B2.where:${gid}`)?.value as string[] | null) ?? [];
  const body = where.length === 1 ? where[0] : null;
  const sceneBodies = flow.scene?.bodies ?? [];
  const target = sceneBodies.find((b) => b.name === (body ?? where[0])) ?? (where.length ? null : sceneBodies[0]) ?? null;
  const [offered, setOffered] = useState<{ state: "loading" | "ready" | "error"; list: Offered[]; note: Txt | null; message?: string }>({ state: body ? "loading" : "ready", list: card.options?.offered ?? [], note: card.options?.note ?? null });
  const [attempt, setAttempt] = useState(0);
  const parsed = parseReduce(card.value as string);
  const [op, setOp] = useState<string>(parsed.op === "other" ? "own" : parsed.op);
  const [face, setFace] = useState<string>(parsed.op === "surface_mean" ? parsed.arg : "");
  const initialPoint = (): string[] => {
    if (parsed.op === "probe") {
      const n = parsed.arg.split(",").map((x) => Number(x.trim()) * 1000);
      if (n.length === 3 && n.every(Number.isFinite)) return n.map((x) => String(+x.toPrecision(6)));
    }
    const c = target?.centre_m ?? [0, 0, 0];
    return c.map((x) => String(+(x * 1000).toPrecision(6)));
  };
  const [point, setPoint] = useState<string[]>(initialPoint);
  const [refusal, setRefusal] = useState<string | null>(null);
  const L = useStageLayer(`q-reduce-${useId()}`);

  // what catalog.reductions offers for this quantity in this part
  useEffect(() => {
    if (!body || !quantity) return;
    let dead = false;
    setOffered((o) => ({ ...o, state: "loading" }));
    api.call<{ offered: Offered[]; note: Txt | null }>("catalog.reductions", { quantity, body }).then(
      (r) => !dead && setOffered({ state: "ready", list: r.offered ?? [], note: r.note ?? null }),
      (e) => !dead && setOffered((o) => ({ ...o, state: "error", message: e instanceof Error ? e.message : String(e) })),
    );
    return () => {
      dead = true;
    };
  }, [body, quantity, attempt]);

  const byOp = new Map(offered.list.map((o) => [o.operator, o]));
  const tiles = TILE_OPS.filter((o) => o === "own" || byOp.get(o)?.offered);
  const extras = EXTRA_OPS.filter((o) => byOp.get(o)?.offered);
  const usable = expert ? [...tiles, ...extras] : tiles;

  // the parts this goal reads stand out; a face or a point is picked on the stage
  useEffect(() => {
    const st: Record<string, { emphasis?: number; glow?: number }> = {};
    for (const b of sceneBodies) st[b.name] = where.length && !where.includes(b.name) ? { emphasis: 0.35 } : { glow: op === "surface_mean" || op === "probe" ? 0.25 : 0 };
    L.style(st);
    const pt = op === "probe" ? point.map((x) => Number(x) / 1000) : null;
    L.markers(pt && target && pt.every(Number.isFinite) ? [{ body: target.name, kind: "point", at: pt as [number, number, number], text: t("question.b2.reduce.here") }] : []);
  }, [op, point, where.join("|"), sceneBodies.length]); // eslint-disable-line react-hooks/exhaustive-deps

  useStagePick(op === "surface_mean", "face", (hit) => {
    if (hit?.face) setFace(hit.face);
  });
  useStagePick(op === "probe", "point", (hit) => {
    if (hit?.point) setPoint(hit.point.map((x) => String(+(x * 1000).toPrecision(5))));
  });

  const written = (): string | null => {
    if (op === "own") return "";
    if (op === "surface_mean") return face ? `surface_mean(${face})` : null;
    if (op === "probe") {
      const n = point.map((x) => parseNumberWithUnit(x, ["mm"]).value);
      if (n.some((x) => x === null)) return null;
      return `probe(${n.map((x) => +((x as number) / 1000).toPrecision(6)).join(", ")})`;
    }
    return byOp.get(op)?.written ?? op;
  };

  const choose = (o: string) => {
    setOp(o);
    setRefusal(null);
    focusCard();
  };

  const submit = async () => {
    const w = written();
    if (w === null) {
      setRefusal(op === "surface_mean" ? t("question.b2.reduce.need_face") : t("question.b2.reduce.need_point"));
      return;
    }
    fly(t(`question.reduce.${op}` as MessageKey));
    const r = await flow.answer(card.id, w);
    setRefusal(r ? tx(r) : null);
  };

  useFace({
    onContinue: () => void submit(),
    canContinue: offered.state !== "loading",
    hints: ["choose", "back"],
    onDigit: (n) => {
      const o = usable[n - 1];
      if (o) choose(o);
    },
    stage: op === "surface_mean" || op === "probe" ? "forward" : "witness",
    detailKey: `${offered.state}|${offered.list.length}`,
    detail: <ReduceDetail list={offered.list} note={offered.note} />,
  });

  const faces = facesOf(target);
  return (
    <>
      <CardHeader id={headingId(card.id)} prompt={tx(card.prompt)} why={tx(card.why)} size="s" />
      {offered.state === "loading" ? (
        <div className="q-state">
          <LoadingState label={t("question.b2.reduce.loading")} />
        </div>
      ) : offered.state === "error" ? (
        <div className="q-state">
          <ErrorState title={t("question.state.catalog_error")} detail={offered.message} retryLabel={t("state.retry")} onRetry={() => setAttempt((a) => a + 1)} />
        </div>
      ) : (
        <div className="q-reduce" role="radiogroup" aria-label={tx(card.prompt)}>
          {usable.map((o, i) => {
            const d = o === "own" ? (card.options?.own as Txt | undefined) : byOp.get(o)?.describe;
            return (
              <button key={o} type="button" role="radio" aria-checked={op === o} className={`q-rtile ${op === o ? "is-on" : ""}`} onClick={() => choose(o)} title={d ? tx(d) : undefined}>
                <kbd className="tile-key" aria-hidden="true">
                  {i + 1}
                </kbd>
                <ReduceDrawing op={o} />
                <span className="q-rtile-label">{t(`question.reduce.${o}` as MessageKey)}</span>
              </button>
            );
          })}
        </div>
      )}

      {op === "surface_mean" ? (
        <div className="q-pickpanel">
          <p className="q-pick-hint">{t("question.b2.reduce.face_hint")}</p>
          <div className="q-facechips" role="radiogroup" aria-label={t("question.b2.reduce.face")}>
            {faces.map((f) => (
              <button key={f} type="button" role="radio" aria-checked={face === f} className={`chip chip-preset ${face === f ? "is-active" : ""}`} onClick={() => setFace(f)}>
                {t(`question.face.${f}` as MessageKey)}
              </button>
            ))}
          </div>
        </div>
      ) : null}
      {op === "probe" ? (
        <div className="q-pickpanel">
          <p className="q-pick-hint">{t("question.b2.reduce.point_hint")}</p>
          <div className="q-point">
            {["x", "y", "z"].map((ax, i) => (
              <NumberUnitInput
                key={ax}
                id={`q-probe-${ax}`}
                label={ax}
                text={point[i] ?? ""}
                unit="mm"
                units={["mm"]}
                onText={(s) => setPoint((p) => p.map((x, j) => (j === i ? s : x)))}
              />
            ))}
          </div>
        </div>
      ) : null}

      {refusal || card.refusal ? (
        <p className="refusal" role="alert">
          {refusal ?? tx(card.refusal)}
        </p>
      ) : null}
      {op !== "own" && op !== "surface_mean" && op !== "probe" && byOp.get(op)?.describe ? <p className="q-reduce-says">{tx(byOp.get(op)!.describe)}</p> : null}
      {where.length > 1 ? <p className="q-reduce-says">{t("question.b2.reduce.each", { list: where.join(", "), locale })}</p> : null}
    </>
  );
}

function ReduceDetail({ list, note }: { list: Offered[]; note: Txt | null }) {
  const { t, tx } = useSettings();
  return (
    <section className="facts-section q-detail">
      <h3 className="q-detail-title">{t("question.b2.reduce.detail")}</h3>
      <ul className="q-detail-list">
        {list.map((o) => (
          <li key={o.operator}>
            <p className="q-detail-k">
              <span className="num q-detail-code">{o.written}</span> {o.describe ? tx(o.describe) : ""}
            </p>
            {!o.offered && o.refused ? <p className="q-detail-note">{tx(o.refused)}</p> : null}
            {EXTRA_OPS.includes(o.operator) && o.offered ? <p className="q-detail-note">{t("question.b2.reduce.expert_only")}</p> : null}
          </li>
        ))}
      </ul>
      {note ? <p className="q-detail-note">{tx(note)}</p> : null}
    </section>
  );
}

/* ================================================================ B2.4 when */

function AtStep({ card }: { card: Card }) {
  const flow = useFlow();
  const fly = useFly();
  const { t, tx, locale } = useSettings();
  const units = (card.options?.units ?? ["s", "min", "h", "day", "year"]) as TimeUnit[];
  const tEnd = ((flow.findCard("B4.duration")?.value as { seconds?: number } | null)?.seconds ?? 3600) || 3600;
  const v0 = typeof card.value === "number" ? card.value : null;
  const bestUnit = (s: number): TimeUnit => (["year", "day", "h", "min", "s"] as TimeUnit[]).find((u) => units.includes(u) && s >= SECONDS[u]) ?? "s";
  const [one, setOne] = useState(v0 !== null);
  const [d, setD] = useState<DurationValue>(() => {
    const s = v0 ?? tEnd / 2;
    const u = bestUnit(s);
    return { value: +(s / SECONDS[u]).toPrecision(6), unit: u };
  });
  const [refusal, setRefusal] = useState<string | null>(null);
  const seconds = d.value !== null ? d.value * SECONDS[d.unit] : null;

  const submit = async () => {
    if (one && d.value === null) return;
    fly(one ? readDuration(seconds ?? 0, t as never, locale) : tx(card.options?.any));
    const r = await flow.answer(card.id, one ? { value: d.value, unit: d.unit } : null);
    setRefusal(r ? tx(r) : null);
  };

  useFace({
    onContinue: () => void submit(),
    canContinue: !one || d.value !== null,
    hints: ["choose", "back"],
    onDigit: (n) => {
      if (n === 1) setOne(false);
      if (n === 2) setOne(true);
    },
  });

  return (
    <>
      <CardHeader id={headingId(card.id)} prompt={tx(card.prompt)} why={tx(card.why)} size="s" />
      <OptionList label={tx(card.prompt)}>
        <OptionRow
          index={1}
          label={tx(card.options?.any)}
          selected={!one}
          onSelect={() => {
            setOne(false);
            focusCard();
          }}
        />
        <OptionRow
          index={2}
          label={tx(card.options?.one)}
          selected={one}
          onSelect={() => {
            setOne(true);
            focusCard();
          }}
        />
      </OptionList>
      {one ? (
        <div className="q-at">
          <Timeline end={tEnd} at={seconds} onAt={(s) => setD({ value: +(s / SECONDS[d.unit]).toPrecision(4), unit: d.unit })} />
          <DurationInput id={`q-at-${card.id}`} label={t("question.b2.at.moment")} value={d} units={units} presets={[]} onChange={setD} />
          {seconds !== null && seconds > tEnd ? <p className="q-warn">{t("question.b2.at.after_end", { end: readDuration(tEnd, t as never, locale) })}</p> : null}
        </div>
      ) : null}
      {refusal || card.refusal ? (
        <p className="refusal" role="alert">
          {refusal ?? tx(card.refusal)}
        </p>
      ) : null}
    </>
  );
}

/** The run from 0 to its end, and the moment on it: drag, or arrow keys. */
function Timeline({ end, at, onAt }: { end: number; at: number | null; onAt(s: number): void }) {
  const { t, locale } = useSettings();
  const ref = useRef<HTMLDivElement>(null);
  const k = at === null ? 0.5 : Math.max(0, Math.min(1, at / end));
  const fromX = (x: number) => {
    const r = ref.current!.getBoundingClientRect();
    return Math.max(0, Math.min(1, (x - r.left) / r.width)) * end;
  };
  return (
    <div className="q-timeline">
      <div
        ref={ref}
        className="q-timeline-track"
        onPointerDown={(e) => {
          (e.target as Element).setPointerCapture(e.pointerId);
          onAt(fromX(e.clientX));
        }}
        onPointerMove={(e) => {
          if (e.buttons & 1) onAt(fromX(e.clientX));
        }}
      >
        <div className="q-timeline-run" />
        <div className="q-timeline-past" style={{ width: `${k * 100}%` }} />
        <div
          className="q-timeline-mark"
          role="slider"
          tabIndex={0}
          aria-label={t("question.b2.at.moment")}
          aria-valuemin={0}
          aria-valuemax={end}
          aria-valuenow={at ?? 0}
          aria-valuetext={readDuration(at ?? 0, t as never, locale)}
          style={{ left: `${k * 100}%` }}
          onKeyDown={(e) => {
            const step = end / (e.shiftKey ? 10 : 50);
            if (e.key === "ArrowRight") onAt(Math.min(end, (at ?? 0) + step));
            else if (e.key === "ArrowLeft") onAt(Math.max(0, (at ?? 0) - step));
            else return;
            e.preventDefault();
          }}
        />
      </div>
      <div className="q-timeline-ends num">
        <span>0</span>
        <span>{t("question.b2.at.end", { end: readDuration(end, t as never, locale) })}</span>
      </div>
    </div>
  );
}
