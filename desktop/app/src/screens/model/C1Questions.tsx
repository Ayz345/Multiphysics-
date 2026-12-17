/**
 * C1: the solver's questions. One mounted
 * screen for every C1 card; the cards slide inside it.
 *
 *   C1.open:choice:*  the catalogue's question; "Nothing - leave it at zero" first,
 *                     looking like the good answer it is; each method with its tier
 *                     and cost; a method not built yet is faint and says why; "state a
 *                     value" with its unit and the service's note
 *   C1.open:state:*   a number with its unit
 *   C1.open:field:*   cannot be answered here: what would answer it, three ways out
 *   C1.form:<g>@<b>   said, not asked: a goal wants the spread through a part where the
 *                     model gives one number for it; calm, never an error; its ways out
 *                     (change the method, add an engine, don't ask for the spread)
 *   C1.zeros          one list of what was taken without asking ("stays zero" /
 *                     "assumed: ..."); a line opens into its full question;
 *                     "Fine, leave it so" writes nothing
 *
 * The part the question is about glows on the stage. The counter counts the
 * solver's question cards; it goes down when an answer removes later ones.
 *
 * "Asked because" names the goal by its readable line, never by its id (from the
 * card's `why_items`, each a line of its own, where the service sends them); the
 * catalogue's question keeps its raw quantity ids (the core's sentence), with
 * the quantity's plain label beside it as a faint gloss. The field question's
 * "change the method" opens the methods that would publish the field
 * (model.set_method); "add an engine" stays out of reach, said honestly.
 */
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, Refused, type Card, type Flow, type Json, type Txt } from "../../api";
import { useFlow, type FlowApi } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { costWord, levelWord } from "../../i18n/levels";
import { useBottom, useDetail, useDigits, type HintKind } from "../../app/shell";
import { CardHeader, ErrorState, GlassCard, NumberUnitInput, OptionList, OptionRow } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { useStageLayer } from "../../stage/layers";
import { parseNumberWithUnit } from "../../system/units";
import type { ScreenProps } from "../types";
import { backFrom } from "./nav";
import { formsOf, formWord, goalLine, goals, type T } from "../question/goals";
import { labelOf, useQuantities } from "../question/quantities";
import { FormDrawing } from "../question/drawings";
import { quantityPhrase } from "../../i18n/quantities";
import type { AnswerForm, Locale } from "../../api";
import { bodiesOf, holeKind, isTxt, openCards, summaryOf, txts, type FieldCard, type OpenOption, type ZeroLine } from "./shapes";
import { MethodChooser, providesTable, type MethodPick } from "./C3Expert";

/** at most this many rows on a card; the rest opens on request */
const MAX_ROWS = 7;

interface Draft {
  id: string;
  /** choice: the option id; state: unused */
  pick: string | null;
  /** the typed number (state, or choice "value") */
  text: string;
  dirty: boolean;
}

function startDraft(card: Card): Draft {
  const v = card.value;
  if (holeKind(card) === "state") return { id: card.id, pick: null, text: typeof v === "number" ? String(v) : "", dirty: false };
  if (typeof v === "number") return { id: card.id, pick: "value", text: String(v), dirty: false };
  const pick = typeof v === "string" ? v : typeof card.default === "string" ? card.default : "none";
  return { id: card.id, pick, text: "", dirty: false };
}

/** the answer shape of a draft, or a reason it cannot go yet */
function answerOf(card: Card, d: Draft): { value: Json } | { wait: true } {
  const kind = holeKind(card);
  if (kind === "state" || d.pick === "value") {
    const p = parseNumberWithUnit(d.text, []);
    if (p.value === null || !Number.isFinite(p.value)) return { wait: true };
    return { value: p.value };
  }
  return { value: d.pick ?? "none" };
}

/** "Asked because: goal g2" said with the goal's readable line, never its id */
export function askedBecause(card: Card, flow: FlowApi, t: T, tx: (x: Txt | null | undefined) => string, locale: string): string {
  const hole = (card as FieldCard).hole;
  if (!hole) return tx(card.why);
  const bits: string[] = [];
  const goalRef = /^goal (\S+)$/.exec((hole.why ?? "").trim())?.[1];
  const goal = goalRef ? goals(flow.flow).find((g) => g.id === goalRef) : null;
  if (goal) bits.push(t("model.c1.why.goal", { goal: goalLine(goal, t, locale) }));
  else if (hole.why) return tx(card.why);
  if (!hole.blocking) bits.push(t("model.c1.why.zero"));
  return bits.join(" ");
}

/**
 * The reason as the service gives it item by item (why_items): "Asked because:"
 * leads the reason it names; a goal the reason names ("goal g2") is said by its
 * readable line, the core's id line and describe line left out; every other item
 * is a short line of its own. Without why_items: the joined sentence, as before.
 */
export function WhyLines({ card }: { card: Card }) {
  const { t, tx, locale } = useSettings();
  const flow = useFlow();
  const items = card.why_items ?? [];
  if (!items.length) return <>{askedBecause(card, flow, t as T, tx, locale)}</>;
  const lines: { k?: string; text: string }[] = [];
  let lead: string | undefined;
  for (let i = 0; i < items.length; i++) {
    const it = items[i];
    if (it.key === "C1.why.because") {
      lead = tx(it);
      continue;
    }
    // "goal g2" (the core's reason) is followed by that goal's own line: say the goal once, by its readable line
    if (it.source === "core" && /^goal \S+$/.test(it.text) && items[i + 1]?.goal) continue;
    const goal = it.goal ? goals(flow.flow).find((g) => g.id === it.goal) : null;
    lines.push({ k: lead, text: goal ? goalLine(goal, t as T, locale) : tx(it) });
    lead = undefined;
  }
  return (
    <>
      {lines.map((l, i) => (
        <span key={i} className="mdl-why-line">
          {l.k ? <span className="mdl-why-k">{l.k}</span> : null}
          {l.k ? " " : null}
          {l.text}
        </span>
      ))}
    </>
  );
}

/** a quantity's plain label beside the catalogue's raw id, when they differ */
function Gloss({ quantity }: { quantity: string | null | undefined }) {
  useQuantities();
  const { locale } = useSettings();
  if (!quantity) return null;
  const label = labelOf(quantity, locale);
  if (!label || label.toLocaleLowerCase(locale) === quantity.replace(/_/g, " ")) return null;
  return (
    <p className="mdl-gloss">
      <span className="num">{quantity}</span> · {label}
    </p>
  );
}

export function C1Screen({ card: given, flow: data }: ScreenProps) {
  const card = given!;
  const flow = useFlow();
  const { t, tx, txWith, locale } = useSettings();
  useQuantities();
  const m = useMotionPresets();
  const L = useStageLayer("model-c1");
  const cardRef = useRef<HTMLElement>(null);
  const [stored, setDraft] = useState<Draft>(() => startDraft(card));
  const draft = stored.id === card.id ? stored : startDraft(card);
  const [refusal, setRefusal] = useState<Txt | null>(null);
  const [opened, setOpened] = useState<string | null>(null);
  const isZeros = card.id === "C1.zeros";
  const isForm = card.id.startsWith("C1.form:");
  const kind = isZeros ? null : holeKind(card);
  // the service's own title, the quantity by the app's name for it
  const prompt = (card as FieldCard).quantity ? txWith(card.prompt, { quantity: quantityPhrase((card as FieldCard).quantity, locale) }) : tx(card.prompt);

  useEffect(() => {
    setDraft(startDraft(card));
    setRefusal(null);
    setOpened(null);
    // a number question takes the keys at once; elsewhere the card holds focus so digits pick rows
    const input = holeKind(card) === "state" && card.id !== "C1.zeros" ? cardRef.current?.querySelector<HTMLInputElement>(".mdl-value input") : null;
    (input ?? cardRef.current)?.focus({ preventScroll: true });
  }, [card.id]); // eslint-disable-line react-hooks/exhaustive-deps

  /* ------------------------------------------------ the stage: the part it is about glows */
  const bodies = useMemo(() => flow.scene?.bodies.map((b) => b.name) ?? [], [flow.scene]);
  const zeros = (isZeros && Array.isArray(card.value) ? card.value : []) as unknown as ZeroLine[];
  const openedLine = zeros.find((z) => z.card === opened) ?? null;
  const about = isZeros ? (openedLine ? bodiesOf(openedLine.where, bodies) : []) : bodiesOf((card as FieldCard).where, bodies);
  const aboutKey = about.join("|");
  useEffect(() => {
    if (!about.length) {
      L.style(null);
      return;
    }
    const s: Record<string, { glow?: number; emphasis?: number }> = {};
    for (const b of bodies) s[b] = about.includes(b) ? { glow: 0.75 } : { emphasis: 0.3 };
    L.style(s);
  }, [aboutKey, bodies]); // eslint-disable-line react-hooks/exhaustive-deps

  /* ------------------------------------------------ counter */
  const questions = openCards(data);
  const at = questions.findIndex((c) => c.id === card.id);

  /* ------------------------------------------------ answering */
  const submit = async () => {
    if (flow.busy) return;
    if (isZeros) {
      // "Fine, leave it so": accepting writes nothing
      if (opened && openedLine) return submitLine(openedLine.item);
      return flow.advance();
    }
    if (kind === "field") return flow.advance(); // also C1.form: said, not asked
    const a = answerOf(card, draft);
    if ("wait" in a) return;
    if (!draft.dirty && card.answered && JSON.stringify(a.value) === JSON.stringify(card.value)) return flow.advance();
    const r = await flow.answer(card.id, a.value);
    if (r) setRefusal(r);
  };

  const [lineDraft, setLineDraft] = useState<Draft | null>(null);
  const submitLine = async (item: Card) => {
    const d = lineDraft && lineDraft.id === item.id ? lineDraft : startDraft(item);
    const a = answerOf(item, d);
    if ("wait" in a) return;
    const r = await flow.answer(item.id, a.value);
    // on success the line is gone from the list (it became its own card); nothing is
    // collapsed here, since this screen may be leaving (its tree must hold still)
    if (r) setRefusal(r);
  };

  const canGo = isZeros ? (opened && openedLine ? !("wait" in answerOf(openedLine.item, lineDraft?.id === openedLine.item.id ? lineDraft : startDraft(openedLine.item))) : true) : kind === "field" ? true : !("wait" in answerOf(card, draft));
  const hints: HintKind[] = kind === "state" ? ["back"] : ["choose", "back"];
  useBottom({
    showBack: true,
    showContinue: true,
    canContinue: !flow.busy && canGo,
    busy: flow.busy,
    continueLabel: isZeros ? (openedLine ? t("model.zeros.answer") : t("model.zeros.accept")) : isForm ? t("model.form.go_on") : undefined,
    hints,
    onContinue: () => void submit(),
    onBack: () => (openedLine ? setOpened(null) : backFrom(flow, card.id)),
  });

  /* ------------------------------------------------ detail drawer: each method's limits */
  const opts = (Array.isArray(card.options) ? card.options : []) as OpenOption[];
  useDetail(
    isForm ? (
      <FormCandidates card={card as FieldCard} />
    ) : kind === "choice" ? (
      <section className="facts-section mdl-dsec">
        <p className="facts-title">{t("model.c1.limits")}</p>
        <dl className="facts">
          {opts
            .filter((o) => isTxt(o.limits))
            .map((o) => (
              <div className="fact" key={o.id}>
                <dt>{tx(o.label)}</dt>
                <dd>{tx(o.limits)}</dd>
              </div>
            ))}
        </dl>
      </section>
    ) : null,
    `${card.id}-${kind}`,
  );

  const head = isZeros ? (
    <span>{t("model.zeros.count", { n: zeros.length })}</span>
  ) : isForm ? (
    <span>{t("model.form.kicker")}</span>
  ) : at >= 0 ? (
    <span className="num" aria-live="polite">
      {t("model.c1.counter", { n: at + 1, total: questions.length })}
    </span>
  ) : null;
  const where = !isZeros ? (card as FieldCard).where : null;

  return (
    <div className="mdl mdl-c1">
      <div className="mdl-col">
        <motion.div custom={flow.direction} variants={m.card} initial="enter" animate="center" exit="exit" key={card.id} className="mdl-slide">
          <GlassCard ref={cardRef} tabIndex={-1} className={`mdl-card ${isForm ? "is-form" : ""}`} aria-labelledby="c1-q">
            <div className="mdl-meta">
              {head}
              {where && where !== "-" ? <span className="mdl-where">{where === "*" ? t("model.c1.everywhere") : where}</span> : null}
              {!isZeros && card.answered ? <span className="mdl-answered">{t("model.c1.answered")}</span> : null}
            </div>
            <CardHeader id="c1-q" prompt={prompt} why={isZeros ? tx(card.why) : isForm ? undefined : <WhyLines card={card} />} size={prompt.length > 46 ? "s" : "m"} />
            {!isZeros && !isForm ? <Gloss quantity={(card as FieldCard).quantity} /> : null}
            <div className={`mdl-body ${prompt.length > 46 ? "is-long" : ""}`}>
              {isZeros ? (
                <Zeros
                  lines={zeros}
                  opened={opened}
                  onOpen={(id) => {
                    setOpened(id);
                    setRefusal(null);
                    const line = zeros.find((z) => z.card === id);
                    setLineDraft(line ? startDraft(line.item) : null);
                  }}
                  draft={lineDraft}
                  onDraft={setLineDraft}
                  empty={tx(card.why)}
                />
              ) : kind === "choice" ? (
                <Choice card={card} draft={draft} onDraft={(d) => setDraft({ ...d, dirty: true })} digits />
              ) : kind === "state" ? (
                <State card={card} draft={draft} onDraft={(d) => setDraft({ ...d, dirty: true })} />
              ) : isForm ? (
                <FormInfo card={card as FieldCard} />
              ) : (
                <Field card={card as FieldCard} />
              )}
            </div>
            {refusal ? (
              <p className="refusal" role="alert">
                {tx(refusal)}
              </p>
            ) : card.refusal ? (
              <p className="refusal" role="alert">
                {tx(card.refusal)}
              </p>
            ) : null}
            {flow.error ? (
              <div className="mdl-gap">
                <ErrorState title={t("state.error.title")} detail={flow.error.message} retryLabel={t("state.retry")} onRetry={flow.error.retry} />
              </div>
            ) : null}
          </GlassCard>
        </motion.div>
      </div>
    </div>
  );
}

/* ================================================================ choice */

function Choice({ card, draft, onDraft, digits, compact }: { card: Card; draft: Draft; onDraft(d: Draft): void; digits?: boolean; compact?: boolean }) {
  const { t, tx } = useSettings();
  const all = (Array.isArray(card.options) ? card.options : []) as OpenOption[];
  const [more, setMore] = useState(false);
  const methods = all.filter((o) => o.id !== "none" && o.id !== "value");
  const none = all.find((o) => o.id === "none");
  const value = all.find((o) => o.id === "value");
  const room = MAX_ROWS - (none ? 1 : 0) - (value ? 1 : 0);
  const cut = methods.length > room + 1 && !more;
  const shownMethods = cut ? methods.slice(0, room - 1) : methods;
  const rows = [...(none ? [none] : []), ...shownMethods, ...(value ? [value] : [])];
  const numRef = useRef<HTMLInputElement>(null);

  const usable = (o: OpenOption) => o.ready !== false && !o.not_built;
  const pick = (o: OpenOption) => {
    if (!usable(o)) return;
    onDraft({ ...draft, pick: o.id });
    if (o.id === "value") window.setTimeout(() => numRef.current?.focus(), 30);
  };
  const chosen = all.find((o) => o.id === draft.pick);
  const unit = value?.unit ?? card.unit ?? "";

  return (
    <>
      {digits ? <DigitKeys on={(n) => rows[n - 1] && pick(rows[n - 1])} /> : null}
      <OptionList label={tx(card.prompt)}>
        {rows.map((o, i) => (
          <OptionRow
            key={o.id}
            index={i + 1}
            label={o.id === "value" ? `${tx(o.label)}${unit ? ` (${unit})` : ""}` : tx(o.label)}
            hint={o.id === "none" || o.id === "value" ? (isTxt(o.hint) ? tx(o.hint) : undefined) : isTxt(o.capability) ? tx(o.capability) : undefined}
            disabled={!usable(o)}
            reason={isTxt(o.not_built) ? tx(o.not_built) : t("model.c1.not_built")}
            aside={o.tier || o.cost ? <Tags tier={o.tier} cost={o.cost} /> : undefined}
            selected={draft.pick === o.id}
            onSelect={() => pick(o)}
          />
        ))}
      </OptionList>
      {cut ? (
        <button type="button" className="mdl-more" onClick={() => setMore(true)}>
          {t("model.c1.more", { n: methods.length - shownMethods.length })}
        </button>
      ) : null}
      {draft.pick === "value" ? (
        <div className="mdl-value">
          <NumberUnitInput
            ref={numRef}
            id={`v-${card.id}`}
            label={t("model.c1.value")}
            text={draft.text}
            unit={unit}
            units={[]}
            onText={(s) => onDraft({ ...draft, text: s })}
            size={compact ? "m" : "l"}
          />
        </div>
      ) : chosen && isTxt(chosen.limits) ? (
        <p className="mdl-limit">
          <span className="mdl-limit-k">{t("model.c1.its_limit")}</span> {tx(chosen.limits)}
        </p>
      ) : null}
    </>
  );
}

function Tags({ tier, cost }: { tier?: string | null; cost?: string | null }) {
  const { t } = useSettings();
  return (
    <span className="tags">
      {tier ? (
        <span className="tag" title={t("model.tag.tier")}>
          {levelWord(tier, t)}
        </span>
      ) : null}
      {cost ? (
        <span className="tag" title={t("model.tag.cost")}>
          {costWord(cost, t)}
        </span>
      ) : null}
    </span>
  );
}

/* ================================================================ state */

function State({ card, draft, onDraft, compact }: { card: Card; draft: Draft; onDraft(d: Draft): void; compact?: boolean }) {
  const { t, tx } = useSettings();
  const unit = (card.options?.unit as string | undefined) ?? card.unit ?? "";
  const hint = isTxt(card.options?.hint) ? tx(card.options.hint as Txt) : null;
  return (
    <div className="mdl-value">
      <NumberUnitInput id={`s-${card.id}`} label={t("model.c1.value")} text={draft.text} unit={unit} units={[]} onText={(s) => onDraft({ ...draft, text: s })} hint={hint} size={compact ? "m" : "l"} autoFocus={!compact} />
    </div>
  );
}

/* ================================================================ field */

function Field({ card }: { card: FieldCard }) {
  const { t, tx } = useSettings();
  const flow = useFlow();
  const exits = ((card.options?.exits ?? []) as { id: string; label: Txt }[]).filter((e) => isTxt(e.label));
  const methods = (card.options?.methods ?? []) as OpenOption[];
  const [choosing, setChoosing] = useState(false);
  // with no method listed on the question: the domain that gives the quantity, and its own methods
  const [domain, setDomain] = useState<MethodPick | null>(null);
  useEffect(() => {
    if (methods.length || !card.quantity) return;
    let live = true;
    void providesTable().then(
      (table) => {
        const s = summaryOf(flow.flow);
        const i = s ? s.domains.findIndex((d) => (table.get(d.capability) ?? []).includes(String(card.quantity))) : -1;
        if (live && s && i >= 0) setDomain({ domain: i, what: tx(s.domains[i].phenomenon) });
      },
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [card.id]); // eslint-disable-line react-hooks/exhaustive-deps
  if (choosing && methods.length) return <FieldMethods card={card} methods={methods} onDone={() => setChoosing(false)} />;
  if (choosing && domain)
    return (
      <>
        <MethodChooser pickFor={domain} immediate onDone={() => setChoosing(false)} />
        <button type="button" className="mdl-more" onClick={() => setChoosing(false)}>
          {t("model.field.back")}
        </button>
      </>
    );
  // "Take the rule off the goal": the goal's own "which value" card
  const goal = /goal (\S+)/.exec(card.hole?.why ?? "")?.[1];
  const reduceCard = (goal && flow.findCard(`B2.reduce:${goal}`)) || flow.flow?.cards.find((c) => c.id.startsWith("B2.reduce:") && flow.findCard(c.id.replace("reduce", "quantity"))?.value === card.quantity) || null;
  const doors: Record<string, (() => void) | null> = {
    reduce: reduceCard ? () => flow.goto(reduceCard.id) : null,
    method: methods.length || domain ? () => setChoosing(true) : null, // model.set_method on the domain that would publish it
    engine: null, // the service does not edit engine uses: said plainly on the row
  };
  return (
    <>
      <DigitKeys
        on={(n) => {
          const e = exits[n - 1];
          const go = e && doors[e.id];
          if (go) go();
        }}
      />
      {isTxt(card.detail) ? (
        <div className="mdl-field">
          <p className="mdl-field-k">{t("model.field.what")}</p>
          <p className="mdl-field-text">{tx(card.detail)}</p>
        </div>
      ) : null}
      {isTxt(card.exits) ? <p className="mdl-quiet">{tx(card.exits)}</p> : null}
      <OptionList label={t("model.field.exits")}>
        {exits.map((e, i) => (
          <OptionRow
            key={e.id}
            index={i + 1}
            label={tx(e.label)}
            hint={e.id === "method" && methods.length ? methods.map((x) => tx(x.label)).join(" · ") : e.id === "method" && domain ? domain.what : undefined}
            disabled={!doors[e.id]}
            reason={t(e.id === "reduce" ? "model.field.no_reduce" : e.id === "engine" ? "model.field.no_engine" : "model.field.no_method")}
            onSelect={() => doors[e.id]?.()}
          />
        ))}
      </OptionList>
    </>
  );
}

/* ================================================================ C1.form: the spread is not in this model */

interface Candidate {
  id: string;
  capability: Txt;
  label: Txt;
  tier: string | null;
  cost: string | null;
  limits: Txt | null;
  ready: boolean;
  not_built: Txt | null;
}

/** the study's domain whose phenomenon gives the quantity (model.summary + the catalogue's provides) */
function useProvidingDomain(quantity: string | null | undefined, key: string): MethodPick | null {
  const flow = useFlow();
  const { tx } = useSettings();
  const [domain, setDomain] = useState<MethodPick | null>(null);
  useEffect(() => {
    if (!quantity) return;
    let live = true;
    void providesTable().then(
      (table) => {
        const s = summaryOf(flow.flow);
        const i = s ? s.domains.findIndex((d) => (table.get(d.capability) ?? []).includes(String(quantity))) : -1;
        if (live && s && i >= 0) setDomain({ domain: i, what: tx(s.domains[i].phenomenon) });
      },
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return domain;
}

/**
 * Said, not asked: the goal wanted the spread through this part, and as the model
 * is wired it gives one number here. Two small drawings say it before the words
 * do (what you asked for, what this model gives), then one plain line (the
 * number is answered anyway; the spread may still be kept; the ways below make
 * sure), then the ways out. The service's whole reason (C1.form.why, which
 * speaks of the compile's wiring) is the Detail drawer's "Why we ask" (the
 * shell's, from card.why), above what computes it here. Continue goes on as it
 * is: the goal's number is answered either way.
 */
function FormInfo({ card }: { card: FieldCard }) {
  const { t, tx, locale } = useSettings();
  const flow = useFlow();
  const loc = locale as Locale;
  const exits = ((card.options?.exits ?? []) as { id: string; label: Txt }[]).filter((e) => isTxt(e.label));
  const goal = card.goal ?? /^C1\.form:([^@]+)@/.exec(card.id)?.[1] ?? null;
  const formCard = goal ? flow.findCard(`B2.form:${goal}`) : null;
  const now = formsOf(formCard);
  const without = now.filter((f) => f !== "through_part");
  const then: AnswerForm[] = without.length ? without : ["number"];
  const domain = useProvidingDomain(card.quantity, card.id);
  const [choosing, setChoosing] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);

  /** "Don't ask for the spread": B2.form without through_part; the card goes, and the flow goes on past it */
  const dropSpread = async () => {
    if (!goal || !formCard || flow.busy) return;
    const ids = flow.flow?.cards.map((c) => c.id) ?? [];
    const after = ids.slice(ids.indexOf(card.id) + 1);
    setRefusal(null);
    try {
      const r = await flow.geometry(() => api.answer(formCard.id, then));
      const left = new Set(r.flow.cards.map((c) => c.id));
      const next = after.find((id) => left.has(id));
      if (next) flow.goto(next);
    } catch (e) {
      if (e instanceof Refused) setRefusal(tx(e.text));
    }
  };

  if (choosing && domain)
    return (
      <>
        <MethodChooser pickFor={domain} immediate onDone={() => setChoosing(false)} />
        <button type="button" className="mdl-more" onClick={() => setChoosing(false)}>
          {t("model.field.back")}
        </button>
      </>
    );

  const doors: Record<string, (() => void) | null> = {
    method: domain ? () => setChoosing(true) : null,
    engine: null, // the service does not edit engine uses: said plainly on the row
    form: goal && formCard ? () => void dropSpread() : null,
  };
  const hint = (id: string): string | undefined => {
    if (id === "method" && domain) return domain.what;
    if (id === "form") return t("model.form.then", { forms: then.map((f) => formWord(f, loc)).join(" · ") });
    return undefined;
  };
  const reason = (id: string) => t(id === "engine" ? "model.field.no_engine" : id === "form" ? "model.form.no_goal" : "model.field.no_method");

  return (
    <>
      <DigitKeys
        on={(n) => {
          const e = exits[n - 1];
          const go = e && doors[e.id];
          if (go) go();
        }}
      />
      <div className="mdl-field mdl-form-said">
      <div className="mdl-form-pair" aria-hidden="true">
        <figure className="mdl-form-fig is-asked">
          <FormDrawing form="through_part" />
          <figcaption>{t("model.form.asked")}</figcaption>
        </figure>
        <svg className="mdl-form-arrow" width="28" height="12" viewBox="0 0 28 12" fill="none" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M2 6 H25 M21 2.5 L25 6 L21 9.5" />
        </svg>
        <figure className="mdl-form-fig">
          <FormDrawing form="number" />
          <figcaption>{t("model.form.gives")}</figcaption>
        </figure>
      </div>
      <p className="mdl-field-text mdl-form-why">{t("model.form.said")}</p>
      </div>
      <OptionList label={t("model.field.exits")}>
        {exits.map((e, i) => (
          <OptionRow key={e.id} index={i + 1} label={tx(e.label)} hint={hint(e.id)} disabled={!doors[e.id]} reason={reason(e.id)} onSelect={() => doors[e.id]?.()} />
        ))}
      </OptionList>
      {refusal ? (
        <p className="refusal" role="alert">
          {refusal}
        </p>
      ) : null}
    </>
  );
}

/** Detail: every method the catalogue has that computes it for this part, and the engines that answer it as a field */
function FormCandidates({ card }: { card: FieldCard }) {
  const { t, tx } = useSettings();
  const cands = (card.options?.candidates ?? []) as Candidate[];
  const engines = txts(card.options?.engines);
  const note = (card as FieldCard & { candidates_note?: Txt }).candidates_note;
  return (
    <section className="facts-section mdl-dsec">
      <p className="facts-title">{t("model.form.candidates")}</p>
      {isTxt(note) ? <p className="mdl-quiet">{tx(note)}</p> : null}
      <dl className="facts">
        {cands.map((c) => (
          <div className="fact" key={c.id}>
            <dt>
              {tx(c.label)} <span className="num">{[c.tier, c.cost].filter(Boolean).join(" · ")}</span>
            </dt>
            <dd>
              {tx(c.capability)}
              {!c.ready ? ` · ${c.not_built ? tx(c.not_built) : t("model.c1.not_built")}` : ""}
            </dd>
          </div>
        ))}
      </dl>
      {engines.length ? (
        <>
          <p className="facts-title">{t("model.form.engines")}</p>
          {engines.map((e, i) => (
            <p key={i} className="mdl-quiet">
              {tx(e)}
            </p>
          ))}
        </>
      ) : null}
    </section>
  );
}

/* ================================================================ zeros */

function Zeros({ lines, opened, onOpen, draft, onDraft, empty }: { lines: ZeroLine[]; opened: string | null; onOpen(id: string | null): void; draft: Draft | null; onDraft(d: Draft): void; empty: string }) {
  const { t, tx, locale } = useSettings();
  if (!lines.length) return <p className="state state-empty">{empty}</p>;
  return (
    <ul className="mdl-zeros">
      {/* remounted when a line opens or closes, so the newest owner of the digit keys is this list */}
      <DigitKeys key={opened ?? "-"} on={opened ? null : (n) => lines[n - 1] && onOpen(lines[n - 1].card)} />
      {lines.map((z, i) => {
        const isOpen = opened === z.card;
        const assumed = !!z.provisional;
        return (
          <li key={z.card} className={isOpen ? "is-open" : ""}>
            <button type="button" className="mdl-zero" aria-expanded={isOpen} onClick={() => onOpen(isOpen ? null : z.card)}>
              <kbd className="option-key" aria-hidden="true">
                {i + 1}
              </kbd>
              <span className="mdl-zero-q">
                {tx(z.question)}
                {labelOf(z.quantity, locale).toLocaleLowerCase(locale) !== z.quantity.replace(/_/g, " ") ? <span className="mdl-zero-gloss"> · {labelOf(z.quantity, locale)}</span> : null}
              </span>
              <span className={`mdl-zero-s ${assumed ? "is-assumed" : ""}`}>{tx(z.status)}</span>
            </button>
            <AnimatePresence initial={false}>
              {isOpen ? (
                <motion.div className="mdl-zero-open" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} transition={{ duration: 0.2 }}>
                  <ZeroWhy item={z.item} />
                  {holeKind(z.item) === "state" ? (
                    <State card={z.item} draft={draft && draft.id === z.item.id ? draft : startDraft(z.item)} onDraft={onDraft} compact />
                  ) : holeKind(z.item) === "choice" ? (
                    <ChoiceInline item={z.item} draft={draft && draft.id === z.item.id ? draft : startDraft(z.item)} onDraft={onDraft} />
                  ) : (
                    <Field card={z.item as FieldCard} />
                  )}
                  <p className="mdl-quiet">{t("model.zeros.opened")}</p>
                </motion.div>
              ) : null}
            </AnimatePresence>
          </li>
        );
      })}
    </ul>
  );
}

function ChoiceInline({ item, draft, onDraft }: { item: Card; draft: Draft; onDraft(d: Draft): void }) {
  // mounted after the list's own digit keys, so 1-9 pick this line's options while it is open
  return <Choice card={item} draft={draft} onDraft={onDraft} digits compact />;
}

/** Digit keys 1-9 for whatever mounted it last (useDigits keeps one owner at a time). */
function DigitKeys({ on }: { on: ((n: number) => void) | null }) {
  useDigits(on);
  return null;
}

/** the zeros line's own reason; a missing one is the service's sentence, never an empty line */
function ZeroWhy({ item }: { item: Card }) {
  const { t, tx, locale } = useSettings();
  const flow = useFlow();
  if (item.why_items?.length)
    return (
      <p className="why">
        <WhyLines card={item} />
      </p>
    );
  const text = askedBecause(item, flow, t as T, tx, locale);
  return text ? <p className="why">{text}</p> : null;
}

/**
 * "Change the method" of a field question: the methods that would publish the
 * field, each set with model.set_method on its capability's domain; the core's
 * refusal is said under the list. Enter or a digit picks; Esc goes back.
 */
function FieldMethods({ card, methods, onDone }: { card: FieldCard; methods: OpenOption[]; onDone(): void }) {
  const { t, tx } = useSettings();
  const flow = useFlow();
  const [refusal, setRefusal] = useState<string | null>(null);
  const usable = (o: OpenOption) => o.ready !== false && !o.not_built;
  const pick = async (o: OpenOption) => {
    if (!usable(o) || flow.busy) return;
    const [capability, method] = o.id.split("/");
    setRefusal(null);
    try {
      await flow.geometry(() => api.call<{ domain: number; flow: Flow }>("model.set_method", { domain: capability, method }));
      onDone();
    } catch (e) {
      if (e instanceof Refused) setRefusal(tx(e.text));
    }
  };
  return (
    <>
      <DigitKeys on={(n) => methods[n - 1] && void pick(methods[n - 1])} />
      <p className="mdl-field-k">{t("model.field.pick_method", { q: card.quantity ?? "" })}</p>
      <OptionList label={t("model.field.pick_method", { q: card.quantity ?? "" })}>
        {methods.map((o, i) => (
          <OptionRow
            key={o.id}
            index={i + 1}
            label={tx(o.label)}
            hint={isTxt(o.capability) ? tx(o.capability) : undefined}
            aside={o.tier || o.cost ? <Tags tier={o.tier} cost={o.cost} /> : undefined}
            disabled={!usable(o)}
            reason={isTxt(o.not_built) ? tx(o.not_built) : t("model.c1.not_built")}
            onSelect={() => void pick(o)}
          />
        ))}
      </OptionList>
      <button type="button" className="mdl-more" onClick={onDone}>
        {t("model.field.back")}
      </button>
      {refusal ? (
        <p className="refusal" role="alert">
          {refusal}
        </p>
      ) : null}
    </>
  );
}
