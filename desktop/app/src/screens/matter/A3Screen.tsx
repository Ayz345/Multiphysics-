/**
 * A3 Maddeler, on the real service (cards A3.matter:<body>, and A3.matter
 * beyond six parts; matter.set, catalog.materials).
 *
 * One part at a time: the camera comes to the part, the others step back. One
 * search box and the six most likely materials (name, density, one word);
 * picking fills the part (matter.set): it turns from glass to solid in the
 * material's low-saturation colour, and after a beat the camera goes to the
 * next part still unfilled. Three ways in all: from the library (with "my
 * materials"), define it myself (a recipe, ./Recipe.tsx), leave it empty.
 *
 * Many parts: a list with multi-select, in the list and on the stage, and one
 * action, "the rest are the same".
 *
 * Every write is matter.set through flow.geometry: the card is answered by the
 * study's own value, never by flow.answer, so nothing is written that the
 * person did not pick.
 */
import { AnimatePresence, motion } from "motion/react";
import { materialName } from "../../i18n/materials";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { api, Refused, type Card, type Flow, type SceneBody, type Txt } from "../../api";
import { useFlow, type FlowApi } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { useBottom, useDetail, useDigits, type HintKind } from "../../app/shell";
import { Button, CardHeader, EmptyState, ErrorState, GlassCard, LoadingState, SearchBox } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { stage } from "../../stage/Stage";
import { useStageLayer } from "../../stage/layers";
import { materialTone } from "../../stage/materialTone";
import type { ScreenProps } from "../types";
import { MatterDetail } from "./MatterDetail";
import { NewSubstance } from "./NewSubstance";
import { Recipe, type RecipeHandle } from "./Recipe";
import {
  choiceOf,
  fmt,
  libraryPick,
  likely,
  minePick,
  shortMatter,
  useMaterials,
  useNameHits,
  useSearch,
  type LibraryMaterial,
  type MatterChoice,
  type Materials,
  type Pick,
} from "./materials";
import "./matter.css";

export const A3_PREFIX = "A3.matter:";

export function A3Screen({ card: given }: ScreenProps) {
  const card = given!;
  return card.id === "A3.matter" ? <ManyParts card={card} /> : <OnePart card={card} />;
}

/* ================================================================ shared pieces */

/** the A3 per-part card ids in order, and which still have nothing */
function partCards(f: FlowApi): { ids: string[]; unfilled: string[] } {
  const ids = (f.flow?.cards ?? []).filter((c) => c.id.startsWith(A3_PREFIX)).map((c) => c.id);
  return { ids, unfilled: ids.filter((id) => (f.findCard(id)?.value ?? null) === null) };
}

/** where the person goes after a pick: the next part still unfilled, else A4 */
function nextPlace(f: FlowApi, from: string): string | null {
  const { ids, unfilled } = partCards(f);
  const i = ids.indexOf(from);
  const order = i < 0 ? ids : [...ids.slice(i + 1), ...ids.slice(0, i)];
  const next = order.find((id) => unfilled.includes(id));
  if (next) return next;
  return f.flow?.cards.find((c) => c.id === "A4.start_temperature")?.id ?? null;
}

/** run one matter.set per body inside a single flow.geometry, so the flow is taken once */
async function setMany(flow: FlowApi, items: { body: string; choice: MatterChoice }[]): Promise<{ note: Txt | null; refused: Txt | null }> {
  let refusedLater: Txt | null = null;
  const r = await flow.geometry(async () => {
    let last: { note: Txt | null; flow: Flow } | null = null;
    for (const [i, it] of items.entries()) {
      try {
        last = await api.call<{ note: Txt | null; flow: Flow }>("matter.set", { body: it.body, choice: it.choice });
      } catch (e) {
        // the first refusal says it at once; a later one keeps what was already set
        if (i === 0 || !(e instanceof Refused) || !last) throw e;
        refusedLater = e.text;
        break;
      }
    }
    return last!;
  });
  return { note: r.note ?? null, refused: refusedLater };
}

/** the choice to repeat for "the rest are the same" (a named mix is one of mine by then) */
function repeatable(c: MatterChoice): MatterChoice {
  if (c.source === "custom" && c.name) return { source: "mine", name: c.name };
  const { keep_in_catalog: _k, ...rest } = c;
  return rest;
}

function Swatch({ colour, empty }: { colour?: string | null; empty?: boolean }) {
  return <span className={`mt-swatch ${empty ? "is-empty" : colour ? "" : "is-glass"}`} style={colour ? { background: materialTone(colour) ?? undefined } : undefined} aria-hidden="true" />;
}

interface PickerProps {
  label: string;
  mats: ReturnType<typeof useMaterials>[0];
  reload(): void;
  groups: { id: string; label: string; items: Pick[] }[];
  query: string;
  setQuery(q: string): void;
  hi: number;
  setHi(n: number): void;
  current: string | null;
  pending: string | null;
  searching: boolean;
  searchRef: React.RefObject<HTMLInputElement>;
  onPick(p: Pick): void;
  onCustom(): void;
  onEmpty(): void;
  emptyChosen: boolean;
  /** "the rest are the same", when it applies */
  rest?: { label: string; onClick(): void } | null;
}

/** the search box, the six most likely (or the hits, grouped), and the two other ways */
function Picker(p: PickerProps) {
  const { t, locale } = useSettings();
  const flat = p.groups.flatMap((g) => g.items);
  const keyed = !p.query.trim();
  const onKey = (e: ReactKeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!flat.length) return;
      p.setHi(p.hi < 0 ? (e.key === "ArrowDown" ? 0 : flat.length - 1) : (p.hi + (e.key === "ArrowDown" ? 1 : -1) + flat.length) % flat.length);
    } else if (e.key === "Escape" && p.query) {
      e.preventDefault();
      p.setQuery("");
    }
  };
  let index = 0;
  return (
    <div className="mt-picker">
      <SearchBox ref={p.searchRef} label={t("matter.search.label")} placeholder={t("matter.search.placeholder")} value={p.query} onValue={(q) => p.setQuery(q)} onKeyDown={onKey} />
      <div className="mt-results" role="listbox" aria-label={p.label}>
        {p.mats.status === "loading" && !p.query ? (
          <LoadingState label={t("matter.loading.library")} />
        ) : p.mats.status === "error" && !p.query ? (
          <div className="mt-state">
            <ErrorState title={t("matter.error.library")} detail={p.mats.message} retryLabel={t("state.retry")} onRetry={p.reload} />
          </div>
        ) : p.searching && !flat.length ? (
          <LoadingState label={t("matter.loading.search")} />
        ) : !flat.length && p.query ? (
          <EmptyState text={t("matter.search.none", { q: p.query.trim() })} />
        ) : (
          p.groups.map((g) => (
            <div key={g.id} className="mt-group" role="group" aria-label={g.label || undefined}>
              {g.label ? <p className="mt-group-label">{g.label}</p> : null}
              {g.items.map((it) => {
                const i = index++;
                const selected = p.current === it.name;
                return (
                  <button
                    key={it.kind + it.name}
                    type="button"
                    role="option"
                    aria-selected={selected}
                    className={`mt-row ${selected ? "is-selected" : ""} ${i === p.hi ? "is-hi" : ""} ${p.pending === it.name ? "is-pending" : ""}`}
                    onClick={() => p.onPick(it)}
                    onMouseEnter={() => p.setHi(i)}
                    data-name={it.name}
                  >
                    {keyed && i < 6 ? (
                      <kbd className="option-key" aria-hidden="true">
                        {i + 1}
                      </kbd>
                    ) : (
                      <span className="mt-row-gap" aria-hidden="true" />
                    )}
                    <span className="mt-row-name">{it.kind === "library" ? materialName(it.id ?? it.name, it.name, locale) : it.name}</span>
                    <span className="mt-row-density num">
                      {it.density !== null ? (
                        <>
                          {fmt(it.density, locale)} <span className="mt-unit">g/cm³</span>
                        </>
                      ) : null}
                    </span>
                    <span className="mt-row-class">
                      {t(it.cls)}
                      {it.kind === "mine" && it.phase && ["solid", "liquid", "gas"].includes(it.phase) ? ` · ${t(`matter.phase.${it.phase}` as "matter.phase.solid")}` : ""}
                    </span>
                    {i === p.hi && !selected ? <kbd className="mt-enter" aria-hidden="true">Enter</kbd> : null}
                    {selected ? <CheckGlyph /> : null}
                  </button>
                );
              })}
            </div>
          ))
        )}
      </div>
      <div className="mt-ways" role="group" aria-label={t("matter.ways")}>
        <button type="button" className="mt-way" onClick={p.onCustom}>
          <span>{t("matter.way.custom")}</span>
          <kbd>7</kbd>
        </button>
        <button type="button" className={`mt-way ${p.emptyChosen ? "is-on" : ""}`} onClick={p.onEmpty} aria-pressed={p.emptyChosen}>
          <span>{t("matter.way.empty")}</span>
          <kbd>8</kbd>
        </button>
        {p.rest ? (
          <button type="button" className="mt-way is-rest" onClick={p.rest.onClick}>
            <span>{p.rest.label}</span>
            <kbd>9</kbd>
          </button>
        ) : null}
      </div>
    </div>
  );
}

/** picker rows: the hits of a search, grouped (mine first), or the six most likely */
function usePickerRows(mats: ReturnType<typeof useMaterials>[0], query: string, bodies: SceneBody[], nameHits: LibraryMaterial[]) {
  const { t } = useSettings();
  const search = useSearch(query);
  const groups = useMemo(() => {
    if (query.trim()) {
      if (!search || search.status !== "ready") return [];
      const g: { id: string; label: string; items: Pick[] }[] = [];
      if (search.data.mine.length) g.push({ id: "mine", label: t("matter.group.mine"), items: search.data.mine.map(minePick) });
      if (search.data.library.length) g.push({ id: "library", label: t("matter.group.library"), items: search.data.library.map(libraryPick) });
      return g;
    }
    if (mats.status !== "ready") return [];
    return [{ id: "likely", label: "", items: likely(mats.data, bodies, nameHits) }];
  }, [query, search, mats, bodies, nameHits, t]);
  return { groups, searching: !!query.trim() && (!search || search.status !== "ready") };
}

/** type a letter anywhere on the screen: it goes into the search box */
function useTypeToSearch(on: boolean, ref: React.RefObject<HTMLInputElement>, setQuery: (f: (q: string) => string) => void) {
  useEffect(() => {
    if (!on) return;
    const h = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || e.key.length !== 1 || /[\d\s]/.test(e.key)) return;
      const a = document.activeElement as HTMLElement | null;
      if (a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA" || a.isContentEditable)) return;
      if (a?.closest(".drawer, .settings")) return;
      e.preventDefault();
      ref.current?.focus();
      setQuery((q) => q + e.key);
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [on, ref, setQuery]);
}

/** arrows move the highlight while the card (not a field) has the keys; the search box handles its own */
function useArrows(on: boolean, n: number, setHi: (f: (h: number) => number) => void) {
  useEffect(() => {
    if (!on) return;
    const h = (e: KeyboardEvent) => {
      if (e.defaultPrevented || (e.key !== "ArrowDown" && e.key !== "ArrowUp") || !n) return;
      const a = document.activeElement as HTMLElement | null;
      if (a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA" || a.isContentEditable)) return;
      if (a?.closest(".drawer, .settings")) return;
      e.preventDefault();
      const down = e.key === "ArrowDown";
      setHi((h) => (h < 0 ? (down ? 0 : n - 1) : (h + (down ? 1 : -1) + n) % n));
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [on, n, setHi]);
}

/* ================================================================ one part at a time */

function OnePart({ card }: { card: Card }) {
  const flow = useFlow();
  const { t, tx, locale } = useSettings();
  const m = useMotionPresets();
  const L = useStageLayer("matter");
  const body = card.body ?? card.id.slice(A3_PREFIX.length);
  const bodies = useMemo(() => flow.scene?.bodies ?? [], [flow.scene]);
  const self = bodies.find((b) => b.name === body) ?? null;
  const value = (card.value ?? null) as MatterChoice | null;
  const [mats, reload] = useMaterials();
  const nameHits = useNameHits(body);

  const [step, setStep] = useState<"pick" | "custom">("pick");
  const [query, setQuery] = useState("");
  const [hi, setHi] = useState(-1);
  const [note, setNote] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const [pending, setPending] = useState<string | null>(null);
  const [last, setLast] = useState<{ choice: MatterChoice; label: string } | null>(null);
  const [side, setSide] = useState(false);
  const searchRef = useRef<HTMLInputElement>(null);
  const cardRef = useRef<HTMLElement>(null);
  const recipe = useRef<RecipeHandle>(null);
  // Enter with nothing chosen: the line under the list says what to do (no material is ever guessed)
  const [nudged, setNudged] = useState(false);
  const latest = useRef(flow);
  latest.current = flow;
  const timer = useRef<number | null>(null);

  const { groups, searching } = usePickerRows(mats, query, bodies, nameHits);
  const flat = groups.flatMap((g) => g.items);

  // a card of its own: fresh search, the card holds focus (digits pick, letters search)
  useEffect(() => {
    setStep("pick");
    setQuery("");
    setHi(-1);
    setNote(null);
    setRefusal(null);
    setSide(false);
    cardRef.current?.focus({ preventScroll: true });
  }, [card.id]);
  // a search is looking: its first hit is highlighted; no search, nothing until arrows or the mouse
  useEffect(() => setHi(query.trim() ? 0 : -1), [query]);
  useEffect(() => () => void (timer.current && window.clearTimeout(timer.current)), []);

  // arriving from A2 on a part that is already filled: go to the first one that is not
  useEffect(() => {
    const prev = flow.history[flow.history.length - 1];
    if (flow.direction === 1 && prev === "A2.parts" && value) {
      const { unfilled } = partCards(flow);
      if (unfilled.length) flow.goto(unfilled[0]);
    }
    // only on arrival
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* ---------------- stage: this part forward, the others back; a click on another part goes to it */
  useEffect(() => {
    const id = window.setTimeout(() => stage.focusBody(body), 30);
    return () => window.clearTimeout(id);
  }, [body, bodies.length]);
  useEffect(() => {
    L.pick("body", (hit) => {
      if (!hit || hit.body === body) return;
      const f = latest.current;
      if (f.findCard(A3_PREFIX + hit.body)) f.goto(A3_PREFIX + hit.body);
    });
  }, [L, body]);

  /* ---------------- writing */
  const goNext = () => {
    const f = latest.current;
    if (f.cursor !== card.id) return;
    const next = nextPlace(f, card.id);
    if (next) f.goto(next);
    else f.advance();
  };

  const apply = async (choice: MatterChoice, label: string) => {
    if (flow.busy || pending) return;
    setPending(label);
    setRefusal(null);
    setNote(null);
    try {
      const r = await setMany(flow, [{ body, choice }]);
      setLast({ choice: repeatable(choice), label });
      if (r.note) {
        // what the core said of the pick (a stated value not carried): read it before moving on
        setNote(tx(r.note));
        setPending(null);
        return;
      }
      if (!m.reduce) {
        L.style({ [body]: { glow: 0.7 } });
        window.setTimeout(() => L.style(null), 420);
      }
      timer.current = window.setTimeout(
        () => {
          setPending(null);
          goNext();
        },
        m.reduce ? 200 : 760,
      );
    } catch (e) {
      setPending(null);
      if (e instanceof Refused) setRefusal(tx(e.text));
    }
  };

  const pick = (p: Pick) => void apply(choiceOf(p), p.name);
  const empty = () => void apply({ source: "empty" }, t("matter.empty.label"));

  // every part still without matter, this one included
  const others = partCards(flow).unfilled;
  const canRepeat = !!last && others.length > 0 && step === "pick";
  const repeatRest = async () => {
    if (!last || flow.busy) return;
    setRefusal(null);
    try {
      const r = await setMany(
        flow,
        others.map((id) => ({ body: id.slice(A3_PREFIX.length), choice: last.choice })),
      );
      if (r.refused) setRefusal(tx(r.refused));
      else {
        const f = latest.current;
        const a4 = f.flow?.cards.find((c) => c.id === "A4.start_temperature");
        if (a4) f.goto(a4.id);
      }
    } catch (e) {
      if (e instanceof Refused) setRefusal(tx(e.text));
    }
  };

  /* ---------------- keys */
  useTypeToSearch(step === "pick", searchRef, setQuery);
  useArrows(step === "pick", flat.length, setHi);
  useDigits((n) => {
    if (step !== "pick" || pending) return;
    if (n <= 6 && !query.trim()) {
      const p = flat[n - 1];
      if (p) pick(p);
    } else if (n === 7) setStep("custom");
    else if (n === 8) empty();
    else if (n === 9 && canRepeat) void repeatRest();
  });

  // Enter picks what is highlighted, never a suggestion the person has not looked at;
  // with nothing highlighted it goes on only from a part already answered
  const highlighted = hi >= 0 ? (flat[hi] ?? null) : null;
  const onContinue = () => {
    if (flow.busy || pending) return;
    if (step === "custom") return void recipe.current?.submit();
    if (highlighted) return pick(highlighted);
    if (value) return goNext();
    // nothing highlighted and nothing chosen: Continue is not offered (the line under the list says why)
  };
  const onBack = async () => {
    if (flow.busy) return;
    if (side) return setSide(false);
    if (step === "custom") {
      await recipe.current?.cancel();
      setStep("pick");
      window.setTimeout(() => cardRef.current?.focus({ preventScroll: true }), 0);
      return;
    }
    flow.back();
  };

  const hints: HintKind[] = step === "pick" ? ["choose", "continue", "back"] : ["next", "back"];
  const nextUnfilled = partCards(flow).unfilled.find((id) => id !== card.id) ?? null;
  useBottom({
    showBack: true,
    showContinue: true,
    canContinue: !flow.busy && !pending && (step === "custom" || !!highlighted || !!value),
    continueLabel:
      step === "custom"
        ? t("matter.recipe.use")
        : highlighted
          ? t("matter.use", { name: highlighted.name })
          : value && nextUnfilled
            ? t("matter.next_part", { name: nextUnfilled.slice(A3_PREFIX.length) })
            : undefined,
    busy: flow.busy || !!pending,
    hints,
    onContinue,
    onBlocked: () => {
      if (step !== "pick" || flow.busy || pending) return;
      // said, not chosen: focusing the search would highlight its first row and make the next Enter pick it
      setNudged(true);
    },
    onBack: () => void onBack(),
  });

  useDetail(<MatterDetail body={body} />, `matter:${body}`);

  /* ---------------- render */
  const lib = mats.status === "ready" ? mats.data : null;
  const fromLibrary = value?.source === "library" && lib ? (lib.library.find((x) => x.name === value.name) ?? null) : null;
  const shown = shortMatter(value, self, locale);
  const { ids } = partCards(flow);

  return (
    <div className="mt">
      <motion.div
        className="mt-wrap"
        initial={m.reduce ? { opacity: 0 } : { opacity: 0, x: -24 }}
        animate={{ opacity: 1, x: 0, transition: m.reduce ? m.react : { type: "spring", stiffness: 260, damping: 32, delay: 0.12 } }}
        exit={m.reduce ? { opacity: 0, transition: m.react } : { opacity: 0, y: -40, scale: 0.96, transition: { duration: 0.26, ease: [0.4, 0, 1, 1] } }}
      >
        <GlassCard ref={cardRef} tabIndex={-1} width="narrow" className={`mt-card ${step === "custom" ? "is-recipe" : ""}`} aria-labelledby="mt-q">
          <span className="mt-scrim" aria-hidden="true" />
          {ids.length > 1 && step === "pick" ? (
            <nav className="mt-strip" aria-label={t("matter.parts")}>
              {ids.map((id) => {
                const name = id.slice(A3_PREFIX.length);
                const b = bodies.find((x) => x.name === name);
                const v = (flow.findCard(id)?.value ?? null) as MatterChoice | null;
                const here = id === card.id;
                return (
                  <button
                    key={id}
                    type="button"
                    className={`mt-strip-part ${here ? "is-current" : ""} ${v?.source === "empty" ? "is-emptied" : ""}`}
                    aria-current={here ? "step" : undefined}
                    title={t("matter.goto", { name })}
                    aria-label={t("matter.goto", { name })}
                    tabIndex={here ? -1 : 0}
                    onClick={here ? undefined : () => flow.goto(id)}
                  >
                    <span className="mt-strip-bar" style={v && v.source !== "empty" && b?.colour ? { background: materialTone(b.colour) ?? undefined } : undefined} />
                    <span className="mt-strip-name">
                      {name}
                      {v?.source === "empty" ? ` · ${t("matter.empty.label")}` : ""}
                    </span>
                  </button>
                );
              })}
            </nav>
          ) : null}
          <div className="mt-slide">
            <AnimatePresence mode="popLayout" custom={flow.direction} initial={false}>
              <motion.div key={`${card.id}|${step}`} className="mt-step" custom={flow.direction} variants={m.card} initial="enter" animate="center" exit="exit">
                {!self && !bodies.length ? (
                  <EmptyState text={t("matter.no_parts")} />
                ) : (
                  <>
                    <CardHeader id="mt-q" prompt={tx(card.prompt)} why={step === "custom" ? t("matter.recipe.why") : tx(card.why)} size="s" />
                    {step === "pick" ? (
                      <>
                        {(shown.label || shown.empty) && !(value?.name && flat.some((x) => x.name === value.name)) ? (
                          <p className="mt-now">
                            <Swatch colour={self?.colour} empty={shown.empty} />
                            <span className="mt-now-k">{t("matter.now")}</span>
                            <span className="mt-now-v">{shown.empty ? t("matter.empty.chosen") : shown.own && !value?.name ? t("matter.own_mix") : shown.label}</span>
                          </p>
                        ) : null}
                        <Picker
                          label={tx(card.prompt)}
                          mats={mats}
                          reload={reload}
                          groups={groups}
                          query={query}
                          setQuery={setQuery}
                          hi={hi}
                          setHi={setHi}
                          current={value?.name ?? null}
                          pending={pending}
                          searching={searching}
                          searchRef={searchRef}
                          onPick={pick}
                          onCustom={() => setStep("custom")}
                          onEmpty={empty}
                          emptyChosen={value?.source === "empty"}
                          rest={canRepeat ? { label: restLabel(t, last!, others.length), onClick: () => void repeatRest() } : null}
                        />
                      </>
                    ) : (
                      <Recipe ref={recipe} bodies={[body]} initial={value} fromLibrary={fromLibrary} materials={lib} onNewSubstance={() => setSide(true)} onDone={(c, label) => {
                        setLast({ choice: repeatable(c), label });
                        // a mix kept under a name is one of mine now: read the list again
                        if (c.name) reload();
                        goNext();
                      }} />
                    )}
                    {note ? (
                      <p className="mt-note" role="status">
                        {note}
                      </p>
                    ) : null}
                    {refusal ? (
                      <p className="refusal" role="alert">
                        {refusal}
                      </p>
                    ) : null}
                    {!value && !highlighted && !pending && step === "pick" && !refusal ? (
                      <p className={`mt-required ${nudged ? "is-nudged" : ""}`} role="status" title={(card as Card & { no_default?: Txt }).no_default?.text}>
                        {t(nudged ? "matter.pick_nudge" : "matter.pick_first")}
                      </p>
                    ) : null}
                    {!refusal && card.refusal && step === "pick" && ids.every((id) => flow.findCard(id)?.value) && !bodies.some((b) => b.filled) ? (
                      <p className="mt-required">{tx(card.refusal)}</p>
                    ) : null}
                  </>
                )}
              </motion.div>
            </AnimatePresence>
          </div>

          {flow.error ? (
            <div className="mt-state">
              <ErrorState title={t("state.error.title")} detail={flow.error.message} retryLabel={t("state.retry")} onRetry={flow.error.retry} />
            </div>
          ) : null}

        </GlassCard>
      </motion.div>

      <AnimatePresence>
        {side && step === "custom" ? (
          <NewSubstance
            key="side"
            onClose={() => setSide(false)}
            onCreated={(name) => {
              setSide(false);
              recipe.current?.addSubstance(name);
            }}
          />
        ) : null}
      </AnimatePresence>
    </div>
  );
}

/* ================================================================ many parts: a list */

function ManyParts({ card }: { card: Card }) {
  const flow = useFlow();
  const { t, tx, locale } = useSettings();
  const m = useMotionPresets();
  const L = useStageLayer("matter");
  const bodies = useMemo(() => flow.scene?.bodies ?? [], [flow.scene]);
  const items = (Array.isArray(card.value) ? card.value : []) as unknown as { body: string; value: MatterChoice | null; card: string }[];
  const [mats, reload] = useMaterials();

  const [step, setStep] = useState<"list" | "pick" | "custom">("list");
  const [selected, setSelected] = useState<string[]>([]);
  const [query, setQuery] = useState("");
  const [hi, setHi] = useState(-1);
  const [refusal, setRefusal] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [pending, setPending] = useState<string | null>(null);
  const [last, setLast] = useState<{ choice: MatterChoice; label: string } | null>(null);
  const [side, setSide] = useState(false);
  const searchRef = useRef<HTMLInputElement>(null);
  const cardRef = useRef<HTMLElement>(null);
  const recipe = useRef<RecipeHandle>(null);
  const latest = useRef(flow);
  latest.current = flow;

  const { groups, searching } = usePickerRows(mats, query, bodies, []);
  const flat = groups.flatMap((g) => g.items);
  const unfilled = items.filter((i) => !i.value).map((i) => i.body);
  const sel = new Set(selected);

  useEffect(() => setHi(query.trim() ? 0 : -1), [query]);
  useEffect(() => {
    setQuery("");
    setHi(-1);
    setRefusal(null);
    if (step === "list") window.setTimeout(() => cardRef.current?.focus({ preventScroll: true }), 0);
  }, [step]);

  /* ---------------- stage: the whole system; the selected parts glow; a click selects */
  useEffect(() => {
    const id = window.setTimeout(() => stage.preset("frame"), 30);
    return () => window.clearTimeout(id);
  }, []);
  const selKey = selected.join("\u0001");
  useEffect(() => {
    // the selected parts glow; the others step back, so a part inside another can be seen
    L.style(selected.length ? Object.fromEntries(bodies.map((b) => [b.name, selected.includes(b.name) ? { glow: 0.85 } : { emphasis: 0.3 }])) : null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [L, selKey, bodies]);
  const toggle = (b: string) => setSelected((s) => (s.includes(b) ? s.filter((x) => x !== b) : [...s, b]));
  useEffect(() => {
    L.pick("body", (hit) => {
      if (hit && latest.current.cursor === "A3.matter") toggle(hit.body);
    });
  }, [L]);

  /* ---------------- writing */
  const apply = async (choice: MatterChoice, label: string, targets: string[]) => {
    if (flow.busy || pending || !targets.length) return;
    setPending(label);
    setRefusal(null);
    setNote(null);
    try {
      const r = await setMany(flow, targets.map((b) => ({ body: b, choice })));
      setLast({ choice: repeatable(choice), label });
      if (r.refused) setRefusal(tx(r.refused));
      if (r.note) setNote(tx(r.note));
      setSelected([]);
      setStep("list");
    } catch (e) {
      if (e instanceof Refused) setRefusal(tx(e.text));
    } finally {
      setPending(null);
    }
  };
  const pick = (p: Pick) => void apply(choiceOf(p), p.name, selected);
  const empty = () => void apply({ source: "empty" }, t("matter.empty.label"), selected);
  const canRepeat = !!last && unfilled.length > 0 && step === "list";
  const repeatRest = () => last && void apply(last.choice, last.label, unfilled);

  /* ---------------- keys */
  useTypeToSearch(step === "pick", searchRef, setQuery);
  useArrows(step === "pick", flat.length, setHi);
  useDigits((n) => {
    if (pending) return;
    if (step === "list") {
      if (n === 1) setSelected(unfilled);
      else if (n === 2) setSelected([]);
      else if (n === 9 && canRepeat) repeatRest();
      return;
    }
    if (step !== "pick") return;
    if (n <= 6 && !query.trim()) {
      const p = flat[n - 1];
      if (p) pick(p);
    } else if (n === 7) setStep("custom");
    else if (n === 8) empty();
  });

  const onContinue = () => {
    if (flow.busy || pending) return;
    if (step === "custom") return void recipe.current?.submit();
    if (step === "pick") {
      const p = hi >= 0 ? flat[hi] : null;
      if (p) pick(p);
      return;
    }
    if (selected.length) return setStep("pick");
    // every part filled or left empty on purpose before going on
    if (unfilled.length) return;
    const a4 = flow.flow?.cards.find((c) => c.id === "A4.start_temperature");
    if (a4) flow.goto(a4.id);
    else flow.advance();
  };
  const onBack = async () => {
    if (flow.busy) return;
    if (side) return setSide(false);
    if (step === "custom") {
      await recipe.current?.cancel();
      return setStep("pick");
    }
    if (step === "pick") return setStep("list");
    flow.back();
  };

  useBottom({
    showBack: true,
    showContinue: true,
    canContinue: !flow.busy && !pending && (step === "custom" || (step === "pick" ? hi >= 0 && !!flat[hi] : selected.length > 0 || unfilled.length === 0)),
    continueLabel:
      step === "list" && selected.length
        ? t("matter.list.choose", { n: selected.length })
        : step === "custom"
          ? t("matter.recipe.use")
          : step === "pick" && hi >= 0 && flat[hi]
            ? t("matter.use", { name: flat[hi].name })
            : undefined,
    busy: flow.busy || !!pending,
    hints: step === "list" ? ["choose", "continue", "back"] : ["choose", "back"],
    onContinue,
    onBack: () => void onBack(),
  });

  const first = selected[0] ?? items[0]?.body ?? null;
  useDetail(first ? <MatterDetail body={first} /> : null, `matter:${first}`);

  const filledCount = items.filter((i) => i.value).length;
  const lib = mats.status === "ready" ? mats.data : null;

  return (
    <div className="mt">
      <motion.div
        className="mt-wrap"
        initial={m.reduce ? { opacity: 0 } : { opacity: 0, x: -24 }}
        animate={{ opacity: 1, x: 0, transition: m.reduce ? m.react : { type: "spring", stiffness: 260, damping: 32, delay: 0.12 } }}
        exit={m.reduce ? { opacity: 0, transition: m.react } : { opacity: 0, y: -40, scale: 0.96, transition: { duration: 0.26, ease: [0.4, 0, 1, 1] } }}
      >
        <GlassCard ref={cardRef} tabIndex={-1} width="narrow" className={`mt-card mt-many ${step === "custom" ? "is-recipe" : ""}`} aria-labelledby="mt-q">
          <span className="mt-scrim" aria-hidden="true" />
          <div className="mt-slide">
            <AnimatePresence mode="popLayout" custom={step === "list" ? -1 : 1} initial={false}>
              <motion.div key={step} className="mt-step" custom={step === "list" ? -1 : 1} variants={m.card} initial="enter" animate="center" exit="exit">
                {step === "list" ? (
                  <>
                    <CardHeader id="mt-q" prompt={tx(card.prompt)} why={t("matter.list.why")} size="s" />
                    {!items.length ? (
                      <EmptyState text={t("matter.no_parts")} />
                    ) : (
                      <>
                        <div className="mt-list-head">
                          <span className="mt-count num">{unfilled.length ? t("matter.list.count.left", { filled: filledCount, n: items.length, left: unfilled.length }) : t("matter.list.count", { filled: filledCount, n: items.length })}</span>
                          <span className="mt-quick">
                            <button type="button" className="mt-link" onClick={() => setSelected(unfilled)} disabled={!unfilled.length}>
                              {t("matter.list.select_unfilled", { n: unfilled.length })} <kbd>1</kbd>
                            </button>
                            <button type="button" className="mt-link" onClick={() => setSelected([])} disabled={!selected.length}>
                              {t("matter.list.clear")} <kbd>2</kbd>
                            </button>
                          </span>
                        </div>
                        <div className="mt-list" role="group" aria-label={t("matter.parts")}>
                          {items.map((it) => {
                            const b = bodies.find((x) => x.name === it.body) ?? null;
                            const s = shortMatter(it.value, b, locale);
                            const on = sel.has(it.body);
                            return (
                              <button key={it.body} type="button" role="checkbox" aria-checked={on} className={`mt-item ${on ? "is-on" : ""}`}
                                onClick={() => toggle(it.body)}
                                onKeyDown={(e) => {
                                  // Space ticks a row; Enter goes on, as everywhere else
                                  if (e.key === "Enter") {
                                    e.preventDefault();
                                    onContinue();
                                  }
                                }}
                              >
                                <span className="check-box" aria-hidden="true">
                                  <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.6">
                                    <path d="M2 5.2 L4.2 7.4 L8 2.8" strokeLinecap="round" strokeLinejoin="round" />
                                  </svg>
                                </span>
                                <span className="mt-item-name">{it.body}</span>
                                <span className={`mt-item-matter ${s.label || s.empty ? "" : "is-none"}`}>
                                  <Swatch colour={b?.colour} empty={s.empty} />
                                  {s.empty ? t("matter.empty.chosen") : s.label ? s.label : s.own ? ownMix(b, t, locale) : t("matter.list.nothing")}
                                </span>
                              </button>
                            );
                          })}
                        </div>
                        {canRepeat ? (
                          <Button variant="secondary" kbd="9" className="mt-rest" onClick={repeatRest}>
                            {restLabel(t, last!, unfilled.length)}
                          </Button>
                        ) : null}
                      </>
                    )}
                  </>
                ) : step === "pick" ? (
                  <>
                    <CardHeader id="mt-q" prompt={t("matter.list.pick.prompt", { n: selected.length })} why={selected.slice(0, 4).join(", ") + (selected.length > 4 ? t("matter.list.more", { n: selected.length - 4 }) : "")} size="s" />
                    <Picker
                      label={t("matter.list.pick.prompt", { n: selected.length })}
                      mats={mats}
                      reload={reload}
                      groups={groups}
                      query={query}
                      setQuery={setQuery}
                      hi={hi}
                      setHi={setHi}
                      current={null}
                      pending={pending}
                      searching={searching}
                      searchRef={searchRef}
                      onPick={pick}
                      onCustom={() => setStep("custom")}
                      onEmpty={empty}
                      emptyChosen={false}
                    />
                  </>
                ) : (
                  <>
                    <CardHeader id="mt-q" prompt={t("matter.list.pick.prompt", { n: selected.length })} why={t("matter.recipe.why")} size="s" />
                    <Recipe ref={recipe} bodies={selected} initial={null} fromLibrary={null} materials={lib} onNewSubstance={() => setSide(true)} onDone={(c, label) => {
                      setLast({ choice: repeatable(c), label });
                      if (c.name) reload();
                      setSelected([]);
                      setStep("list");
                    }} />
                  </>
                )}
                {note ? (
                  <p className="mt-note" role="status">
                    {note}
                  </p>
                ) : null}
                {refusal ? (
                  <p className="refusal" role="alert">
                    {refusal}
                  </p>
                ) : null}
              </motion.div>
            </AnimatePresence>
          </div>
          {flow.error ? (
            <div className="mt-state">
              <ErrorState title={t("state.error.title")} detail={flow.error.message} retryLabel={t("state.retry")} onRetry={flow.error.retry} />
            </div>
          ) : null}
        </GlassCard>
      </motion.div>
      <AnimatePresence>
        {side && step === "custom" ? (
          <NewSubstance
            key="side"
            onClose={() => setSide(false)}
            onCreated={(name) => {
              setSide(false);
              recipe.current?.addSubstance(name);
            }}
          />
        ) : null}
      </AnimatePresence>
    </div>
  );
}

function restLabel(t: ReturnType<typeof useSettings>["t"], last: { choice: MatterChoice; label: string }, n: number): string {
  if (last.choice.source === "empty") return n === 1 ? t("matter.rest.empty.one") : t("matter.rest.empty", { n });
  if (last.choice.source === "custom" && !last.choice.name) return n === 1 ? t("matter.rest.mix.one") : t("matter.rest.mix", { n });
  return n === 1 ? t("matter.rest.one", { name: last.label }) : t("matter.rest", { name: last.label, n });
}

function ownMix(b: SceneBody | null, t: ReturnType<typeof useSettings>["t"], locale: string): string {
  const d = (b?.matter as { density_g_cm3?: number } | null)?.density_g_cm3;
  return d ? t("matter.own_mix.density", { d: fmt(d, locale) }) : t("matter.own_mix");
}

const CheckGlyph = () => (
  <svg className="mt-check" width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
    <path d="M3 7.3 L5.8 10 L11 4" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

export type { Materials };
