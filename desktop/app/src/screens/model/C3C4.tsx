/**
 * C3 "This is what would run" and C4 "And this is what it will not tell you",
 * one mounted screen so the stage labels of C3 can gather into C4's card
 * (C1 -> C3 labels appear; C3 -> C4 labels gather into the
 * three boxes).
 *
 * C3 is read, not answered: part by part, what is computed there, by which
 * method and why (Domain.why; a missing reason is the service's sentence for
 * it, never an empty line); what feeds it - the couplings the file states, or
 * where it states none the ones the resolver would derive, said so; engine
 * uses (which engine, when it is called, what it produces); one line about the
 * constants, the list in the Detail drawer. In Expert a method is changed and
 * a phenomenon added in the card, and every setting edited in the drawer
 * (./C3Expert.tsx).
 *
 * C4: one calm card. One sentence of what will be answered (the person's
 * question, each goal with the limit that judges it), one of what it will cost,
 * then what it will not tell you as short named lines; the method limits, the
 * whole reads-zero list, the notes and each piece's cost class are the Detail
 * drawer's. Run is the screen's Continue (Enter) when can_run is "ready".
 * Otherwise the service's sentence and reasons in its place: "sound, but this
 * machine is missing", with a link to This machine; or the study's own gaps by
 * name, each linking back to the card that can fix it.
 */
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { api, type Card, type Example, type Flow, type Scene, type Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { costWord, levelWord } from "../../i18n/levels";
import { useBottom, useDetail, useShell } from "../../app/shell";
import { Button, CardHeader, EmptyState, ErrorState, GlassCard, LoadingState } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { useStageLayer } from "../../stage/layers";
import { stage } from "../../stage/Stage";
import type { ScreenProps } from "../types";
import { backFrom } from "./nav";
import { requestMachine, requestRun } from "./handoff";
import { contractOf, isTxt, openCards, summaryOf, txts, type Contract, type Coupling, type Domain, type FieldCard, type Summary } from "./shapes";
import { MethodChooser, PhenomenonChooser, Settings, type MethodPick } from "./C3Expert";
import { useExecutorRuns } from "./runs";
import { chipWords, goalLine, goals, limitPhrase, type T } from "../question/goals";
import { quantityName } from "../../i18n/quantities";
import { appText, translateText } from "../../i18n/text";
import type { MessageKey } from "../../i18n";
import { useQuantities } from "../question/quantities";
import { ModelMarks, type Link, type PartLabel } from "./stageMarks";

export function C3C4Screen({ card: given, flow: data }: ScreenProps) {
  const card = given!;
  const flow = useFlow();
  const m = useMotionPresets();
  const marks = useMemo(() => new ModelMarks(), []);
  const summary = summaryOf(data);
  const isC4 = card.id === "C4.contract";
  const [flying, setFlying] = useState<{ text: string; from: DOMRect; box: number }[]>([]);
  const prevCard = useRef(card.id);

  useEffect(() => () => marks.dispose(), [marks]);

  // C3: the system comes back to the frame; labels of what is computed appear on each part
  const { locale } = useSettings();
  const labels = useMemo(() => partLabels(summary, flow.scene, locale === "tr" ? "tr" : "en"), [summary, flow.scene, locale]);
  const links = useMemo(() => partLinks(summary, flow.scene), [summary, flow.scene]);
  useEffect(() => {
    if (isC4) return;
    stage.preset("frame");
    marks.set(flow.scene, labels, links, { stagger: !m.reduce });
  }, [isC4, labels, links, flow.scene, marks, m.reduce]);

  // C3 -> C4: the labels gather into the three boxes, then leave the stage
  useLayoutEffect(() => {
    const from = prevCard.current;
    prevCard.current = card.id;
    if (!isC4) return;
    if (from === "C3.model" && !m.reduce) {
      const pills = marks.labelElements().flatMap((el) => [...el.querySelectorAll<HTMLElement>(".mdl-pill")]);
      const out = pills
        .map((p, i) => ({ text: p.textContent ?? "", from: p.getBoundingClientRect(), box: i % 3 }))
        .filter((x) => x.from.width > 0)
        .slice(0, 24);
      setFlying(out);
    }
    marks.set(null, [], []);
  }, [card.id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!summary && !isC4) return <Shelled title={card.prompt} state="empty" />;

  return (
    <>
      {isC4 ? <C4 card={card} data={data} flying={flying} onFlown={() => setFlying([])} /> : <C3 card={card} summary={summary!} />}
    </>
  );
}

/* ================================================================ stage marks */

function partLabels(s: Summary | null, scene: Scene | null, locale: "en" | "tr" = "en"): PartLabel[] {
  if (!s || !scene) return [];
  const names = scene.bodies.map((b) => b.name);
  const local = (body: string) =>
    s.domains
      .filter((d) => !d.everywhere && d.where.includes(body))
      .map((d) => translateText(d.phenomenon, locale));
  const everywhere = s.domains.filter((d) => d.everywhere).map((d) => translateText(d.phenomenon, locale));
  const crowded = names.length > 8;
  const out: PartLabel[] = [];
  for (const b of s.bodies) {
    if (!names.includes(b.body)) continue;
    const mine = local(b.body);
    // with many parts only the parts with something of their own are labelled
    const pills = crowded ? mine : [...everywhere, ...mine];
    const engines = s.engines.filter((e) => e.bodies.includes(b.body)).map((e) => e.label.text.split(" - ")[0]);
    const all = [...new Set([...pills, ...(crowded ? [] : engines)])];
    if (!all.length) continue;
    out.push({ body: b.body, pills: all.length > 3 ? [...all.slice(0, 3), `+${all.length - 3}`] : all });
  }
  return crowded ? out.slice(0, 8) : out;
}

/** parts in contact that one computation spans are coupled across that contact */
function partLinks(s: Summary | null, scene: Scene | null): Link[] {
  if (!s || !scene) return [];
  const computed = (body: string) => s.domains.filter((d) => d.everywhere || d.where.includes(body)).map((d) => d.id);
  const out: Link[] = [];
  for (const c of scene.contacts as { between?: string[] }[]) {
    const [a, b] = c.between ?? [];
    if (!a || !b) continue;
    const shared = computed(a).filter((x) => computed(b).includes(x));
    if (shared.length) out.push({ a, b });
  }
  return out.slice(0, 64);
}

/* ================================================================ C3 */

function C3({ card, summary }: { card: Card; summary: Summary }) {
  const flow = useFlow();
  const shell = useShell();
  const { t, tx, expert, locale } = useSettings();
  const m = useMotionPresets();
  const ref = useRef<HTMLElement>(null);
  useEffect(() => ref.current?.focus({ preventScroll: true }), []);

  // Expert: a door open in the card (change a method, add a phenomenon); its Continue is the door's
  const [edit, setEdit] = useState<null | { kind: "method"; pick: MethodPick } | { kind: "add" }>(null);
  const [door, setDoor] = useState<{ go: (() => void) | null; label: string | null; can: boolean }>({ go: null, label: null, can: false });
  useEffect(() => {
    if (!expert) setEdit(null);
  }, [expert]);
  const register = useMemo(() => (go: (() => void) | null, label: string | null, can: boolean) => setDoor({ go, label, can }), []);
  const close = () => {
    setEdit(null);
    window.setTimeout(() => ref.current?.focus({ preventScroll: true }), 0);
  };

  useBottom({
    showBack: true,
    showContinue: true,
    canContinue: !flow.busy && (!edit || door.can),
    continueLabel: edit ? (door.label ?? undefined) : undefined,
    hints: edit ? ["choose", "back"] : ["back"],
    onContinue: () => (edit ? door.go?.() : flow.advance()),
    onBack: () => (edit ? close() : backFrom(flow, card.id)),
  });

  const groups = useMemo(() => byPart(summary), [summary]);
  const k = summary.constants;
  useQuantities();
  // "goal g1" is the core's reason: said with the goal's readable line
  const reason = (w: Txt) => {
    const ref = /^goal (\S+)$/.exec(w.text.trim())?.[1];
    const g = ref ? goals(flow.flow).find((x) => x.id === ref) : null;
    return g ? t("model.c3.why_goal", { goal: goalLine(g, t as T, locale) }) : tx(w);
  };
  const derived = !summary.couplings.length && summary.couplings_derived?.couplings?.length ? summary.couplings_derived : null;
  useDetail(<Constants summary={summary} contract={contractOf(flow.flow)} />, `c3-${JSON.stringify(summary)}`);

  return (
    <div className="mdl mdl-c3">
      <div className="mdl-col">
        <motion.div custom={flow.direction} variants={m.card} initial="enter" animate="center" exit="exit" className="mdl-slide">
          <GlassCard ref={ref} tabIndex={-1} className="mdl-card mdl-read" aria-labelledby="c3-q">
            <CardHeader id="c3-q" prompt={tx(card.prompt)} why={tx(card.why)} size="s" />
            {edit?.kind === "method" ? (
              <div className="mdl-body mdl-read-body">
                <MethodChooser pickFor={edit.pick} register={register} onDone={close} />
              </div>
            ) : edit?.kind === "add" ? (
              <div className="mdl-body mdl-read-body">
                <PhenomenonChooser register={register} onDone={close} />
              </div>
            ) : (
            <div className="mdl-body mdl-read-body">
              {!summary.domains.length && !summary.engines.length ? <EmptyState text={t("model.c3.empty")} /> : null}
              {derived ? <p className="mdl-quiet mdl-derived">{tx(derived.note)}</p> : null}
              {groups.map((g) => (
                <section key={g.title} className="mdl-part">
                  <h2 className="mdl-part-name">{g.everywhere ? t("model.c3.everywhere") : g.title}</h2>
                  {g.domains.map((d) => (
                    <div key={d.id} className="mdl-domain">
                      <p className="mdl-domain-what">
                        <span className="mdl-domain-ph">{tx(d.phenomenon)}</span>
                        <span className="mdl-domain-by"> {t("model.c3.by")} </span>
                        <span>{tx(d.method_label)}</span>
                      </p>
                      {d.reason ? (
                        <p className="mdl-domain-why">
                          {t("model.c3.because")} {tx(d.reason)}
                        </p>
                      ) : d.why && d.why.text && (locale !== "tr" || /^goal \S+$/.test(d.why.text.trim())) ? (
                        <p className="mdl-domain-why">
                          {t("model.c3.because")} {reason(d.why)}
                        </p>
                      ) : d.why && d.why.text ? (
                        <p className="mdl-domain-why mdl-why-absent">{t("model.c3.why_in_detail")}</p>
                      ) : d.why_absent ? (
                        <p className="mdl-domain-why mdl-why-absent">
                          {t("model.c3.because")} {tx(d.why_absent)}
                        </p>
                      ) : null}
                      <Feeds couplings={derived ? derived.couplings : summary.couplings} derived={!!derived} domain={d} part={g.everywhere ? null : g.title} />
                      <p className="mdl-domain-tags">
                        <span className="tags">
                          {d.tier ? <span className="tag">{levelWord(d.tier, t)}</span> : null}
                          {d.cost ? <span className="tag">{costWord(d.cost, t)}</span> : null}
                          {!d.ready ? <span className="tag tag-warn">{t("model.c3.not_ready")}</span> : null}
                        </span>
                        {expert ? (
                          <button type="button" className="mdl-link mdl-expert-door" onClick={() => setEdit({ kind: "method", pick: { domain: summary.domains.indexOf(d), what: tx(d.phenomenon) } })}>
                            {t("model.c3.expert.method")}
                          </button>
                        ) : null}
                      </p>
                    </div>
                  ))}
                </section>
              ))}
              {summary.engines.length ? (
                <section className="mdl-part">
                  <h2 className="mdl-part-name">{t("model.c3.engines")}</h2>
                  {summary.engines.map((e) => (
                    <div key={e.id} className="mdl-domain">
                      <p className="mdl-domain-what">
                        <span className="mdl-domain-ph">{e.label.text.split(" - ")[0]}</span>
                      </p>
                      <p className="mdl-domain-why">
                        <span className="mdl-k">{t("model.c3.when")}</span> {tx(e.usage_words)}
                      </p>
                      {e.produces.length ? (
                        <p className="mdl-domain-why">
                          <span className="mdl-k">{t("model.c3.produces")}</span> <span className="num">{e.produces.join(", ")}</span>
                        </p>
                      ) : null}
                      {e.why && e.why.text ? (
                        <p className="mdl-domain-why">
                          {t("model.c3.because")} {reason(e.why)}
                        </p>
                      ) : (
                        <p className="mdl-domain-why mdl-why-absent">
                          {t("model.c3.because")} {e.why_absent ? tx(e.why_absent) : t("model.c3.why_none")}
                        </p>
                      )}
                    </div>
                  ))}
                </section>
              ) : null}
            </div>
            )}
            <footer className="mdl-foot mdl-c3-foot">
              <button type="button" className="mdl-link" onClick={() => shell.setDrawerOpen(true)}>
                {t("model.c3.constants", { n: k.from_library, m: k.stated })}
              </button>
              {expert && !edit ? (
                <button type="button" className="mdl-link mdl-expert-door" onClick={() => setEdit({ kind: "add" })}>
                  {t("model.c3.expert.add")}
                </button>
              ) : null}
            </footer>
          </GlassCard>
        </motion.div>
      </div>
    </div>
  );
}

interface PartGroup {
  title: string;
  everywhere: boolean;
  domains: Domain[];
}

function byPart(s: Summary): PartGroup[] {
  const out: PartGroup[] = [];
  const every = s.domains.filter((d) => d.everywhere);
  if (every.length) out.push({ title: "*", everywhere: true, domains: every });
  for (const b of s.bodies) {
    const ds = s.domains.filter((d) => !d.everywhere && d.where.includes(b.body));
    if (ds.length) out.push({ title: b.body, everywhere: false, domains: ds });
  }
  // a domain whose parts the summary does not list still shows
  const shown = new Set(out.flatMap((g) => g.domains.map((d) => d.id)));
  const rest = s.domains.filter((d) => !shown.has(d.id));
  if (rest.length) out.push({ title: rest[0].where.join(", ") || "-", everywhere: false, domains: rest });
  return out;
}

/** a coupling's source by its keyed name; the catalogue's word inside it said in Turkish where the app has one */
function sourceName(x: Txt, locale: "en" | "tr"): string {
  const a = (x.args ?? {}) as Record<string, unknown>;
  const word = (v: unknown) => (typeof v === "string" ? translateText({ key: null, text: v, source: "core" }, locale) : "");
  const over: Record<string, string> = {};
  for (const k of ["method", "source", "engine"]) if (typeof a[k] === "string") over[k] = word(a[k]);
  return translateText(x, locale, over);
}

/** what feeds a computation on a part: "takes Heating power (fixed before the clock starts)" */
function Feeds({ couplings, derived, domain, part }: { couplings: Coupling[]; derived: boolean; domain: Domain; part: string | null }) {
  const { t, tx, txWith, expert, locale } = useSettings();
  const feeds = couplings.filter((c) => c.to === domain.id && (!part || c.where === part));
  if (!feeds.length) return null;
  // the service's keyed line per coupling (C3.takes, 5d8f01b): said in the window's language, its cadence too
  const keyed = !expert && feeds.every((c) => c.line);
  if (keyed) {
    const said = [
      ...new Set(
        feeds.map((c) =>
          txWith(c.line!, {
            cadence: c.cadence ? translateText(appText(`C3.cadence.${c.cadence}`), locale === "tr" ? "tr" : "en") : "",
            // the source by its keyed name (C3.source.*), its catalogue word in Turkish where the app has it ("Isıtma gücü")
            source: c.from_name ? sourceName(c.from_name, locale === "tr" ? "tr" : "en") : translateText(c.from_words, locale === "tr" ? "tr" : "en"),
          }),
        ),
      ),
    ];
    const line = said.join("; ");
    return <p className="mdl-domain-why">{line.charAt(0).toLocaleUpperCase(locale) + line.slice(1)}</p>;
  }
  // one line per source, its quantities together
  const by = new Map<string, { from: Txt; cadence: Txt; q: string[] }>();
  for (const c of feeds) {
    const key = `${c.from}|${c.cadence}`;
    const e = by.get(key) ?? { from: c.from_words, cadence: c.cadence_words, q: [] };
    if (!e.q.includes(c.quantity)) e.q.push(c.quantity);
    by.set(key, e);
  }
  return (
    <p className="mdl-domain-why">
      <span className="mdl-k">{derived ? `${t("model.c3.takes")} (${t("model.c3.derived")})` : t("model.c3.takes")}</span>{" "}
      {[...by.values()].map((e, i) => (
        <span key={i}>
          {i ? "; " : ""}
          {/* the quantities by name; their ids only with Expert on */}
          {tx(e.from)} <span className={expert ? "num mdl-q" : "mdl-q"}>({expert ? e.q.join(", ") : e.q.map((q) => quantityName(q, locale === "tr" ? "tr" : "en", "inside")).join(", ")})</span>, {tx(e.cadence)}
        </span>
      ))}
    </p>
  );
}

/** the Detail drawer of C3: every setting (Expert: editable), and the materials' numbers with where they came from */
function Constants({ summary, contract }: { summary: Summary; contract: Contract | null }) {
  const { t, tx, expert, locale } = useSettings();
  // in a Turkish window the resolver's English reasons are quoted here, not said inside a Turkish line
  const quoted = locale === "tr" ? summary.domains.filter((d) => !d.reason && d.why && d.why.text && !/^goal \S+$/.test(d.why.text.trim())) : [];
  return (
    <>
    {quoted.length ? (
      <section className="facts-section mdl-dsec">
        <p className="facts-title">{t("model.c3.why_title")}</p>
        {quoted.map((d) => (
          <div key={d.id} className="mdl-dlimit">
            <p className="mdl-dlimit-what">{tx(d.phenomenon)}</p>
            <blockquote className="mdl-quote">“{d.why!.text}”</blockquote>
          </div>
        ))}
      </section>
    ) : null}
    <section className="facts-section mdl-dsec">
      <Settings flowKey={JSON.stringify(summary.constants) + summary.domains.map((d) => d.method).join("|")} />
      {contract?.where_numbers_came_from?.length ? (
        <>
          <p className="facts-title mdl-gap">{t("model.const.materials")}</p>
          {contract.where_numbers_came_from.map((b) => (
            <div key={b.body} className="mdl-const">
              <p className="mdl-const-d">{b.body}</p>
              <ul className="mdl-const-list mdl-const-mat">
                {b.values.map((v) => (
                  <li key={v.name}>
                    <span className="mdl-const-n">{v.name}</span>
                    <span className="mdl-const-v">{tx(v.describe)}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </>
      ) : null}
      {expert ? (
        <ul className="mdl-written num">
          {summary.domains.map((d) => (
            <li key={d.id}>
              {d.capability}/{d.method}
              {d.pinned ? " · pinned" : ""}
              {d.kept ? " · kept" : ""}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
    </>
  );
}

/* ================================================================ C4 */

/**
 * C4, calm: one card. It leads with one sentence of what will be answered (the person's own
 * question, then each goal and the limit that judges it) and one of what it will cost; what it
 * will not tell you follows as short named lines. The method limits, the full list of what reads
 * zero, the notes and the cost of each piece are the Detail drawer's (three depths: Card, Detail,
 * Expert). Run is the screen's Continue: Enter runs.
 */
function C4({ card, data, flying, onFlown }: { card: Card; data: Flow | null; flying: { text: string; from: DOMRect; box: number }[]; onFlown(): void }) {
  // the goals as the question station said them (the catalogue's own line stays on hover)
  const goalViews = goals(data);
  const flow = useFlow();
  const shell = useShell();
  const { t, tx, txWith, locale } = useSettings();
  const m = useMotionPresets();
  const c = contractOf(data);
  const runs = useExecutorRuns(JSON.stringify(data?.cards.find((x) => x.id === "C4.contract")?.value ?? null));
  const cardRef = useRef<HTMLElement>(null);
  const [target, setTarget] = useState<DOMRect | null>(null);
  const [runNote, setRunNote] = useState(false);
  const [machine, setMachine] = useState(false);
  useQuantities();
  // when it cannot run: would it, with this computer's own solvers allowed? (catalog.example_check on the study's file)
  const [check, setCheck] = useState<Pick<Example, "kind" | "kind_words" | "switch"> | null>(null);
  const [switching, setSwitching] = useState(false);
  // the study's file, or (an example opened as a copy, not saved yet) the example's
  const path = flow.target.path ?? flow.target.copyOf;

  useLayoutEffect(() => {
    if (flying.length) setTarget(cardRef.current?.getBoundingClientRect() ?? new DOMRect());
  }, [flying.length]);

  const state = c?.can_run.state;
  // Run only when the service says it can run here (a goal reading zero or an engine it cannot start is not ready)
  const ready = state === "ready" && c?.can_run.ready !== false;
  useEffect(() => {
    setCheck(null);
    if (ready || !state || !path) return;
    let dead = false;
    api.call<Pick<Example, "kind" | "kind_words" | "switch">>("catalog.example_check", { path }).then(
      (r) => !dead && setCheck(r),
      () => undefined,
    );
    return () => {
      dead = true;
    };
  }, [ready, state, path]);
  // the one plain action: let this computer's own solvers run (the service's setting, while it runs), then work it out again
  const allow = async () => {
    if (!check?.switch) return;
    setSwitching(true);
    try {
      await api.call(check.switch.method, check.switch.params);
      await flow.geometry(() => api.call<{ flow: Flow }>("model.resolve"));
    } finally {
      setSwitching(false);
    }
  };
  const run = () => {
    if (!c || !ready || !data) return;
    if (!requestRun({ flow: data, contract: c })) setRunNote(true);
  };
  useBottom({
    showBack: true,
    showContinue: ready,
    canContinue: ready && !flow.busy,
    continueLabel: t(flow.target.copyOf ? "model.c4.run_as_is" : "model.c4.run"),
    hints: ["back"],
    onContinue: run,
    onBack: () => backFrom(flow, card.id),
  });

  // the system steps back behind the card, so its text keeps its contrast
  const L = useStageLayer("model-c4");
  const names = (flow.scene?.bodies ?? []).map((b) => b.name).join("|");
  useEffect(() => {
    const s: Record<string, { emphasis: number }> = {};
    for (const n of names.split("|").filter(Boolean)) s[n] = { emphasis: 0.28 };
    L.style(s);
  }, [names]); // eslint-disable-line react-hooks/exhaustive-deps

  const openMachine = () => {
    if (requestMachine()) return;
    setMachine(true);
    shell.setDrawerOpen(true);
  };
  useEffect(() => {
    if (!shell.drawerOpen) setMachine(false);
  }, [shell.drawerOpen]);
  useDetail(machine ? <Machine /> : c ? <ContractDetail contract={c} /> : null, `c4-${machine}-${locale}-${JSON.stringify(c?.cost ?? null)}`);

  if (!c) return <Shelled title={card.prompt} state="empty" />;
  const wnt = c.will_not_tell;

  // the person's question, or (with none typed) the goals alone
  const ask = c.will_answer.goals.find((g) => g.ask)?.ask ?? null;
  const rows = c.will_answer.goals.map((g) => {
    const gv = goalViews.find((x) => x.id === g.goal) ?? null;
    const lim = gv ? limitPhrase(gv, t as T, locale) : null;
    return { id: g.goal, line: gv ? goalLine(gv, t as T, locale) : g.line ? tx(g.line) : tx(g.describe), limit: lim ?? (g.limit.account ? tx(g.limit.account) : null), title: tx(g.describe) };
  });
  // two goals that read alike (the largest and the mean of one quantity) are told apart by the catalogue's line, its unit left out
  const goalRows = rows.map((r) => (rows.filter((x) => x.line === r.line).length > 1 ? { ...r, line: capital(r.title.replace(/\s\[[^\]]*\]/g, ""), locale) } : r));
  const askedAs = chipWords("B1.type", data, t as T, tx, locale) ?? (c.will_answer.asked_as ? tx(c.will_answer.asked_as) : null);
  const under = chipWords("B5.loads", data, t as T, tx, locale);

  // the cost in one sentence: the service's keyed line, its slowest piece in the window's words
  const costLine = c.cost.line ? txWith(c.cost.line, { slowest: costWord(c.cost.slowest, t) }) : tx(c.cost.sentence);
  const differs = runs.state === "ready" && runs.data.differs_from_core;

  // what it will not tell you: short named lines; the long ones are the drawer's
  const zeros = zeroLines(c, t, tx, locale);
  const SHOW = ready ? 4 : 2;
  const open = [...(c.missing_lines?.length ? c.missing_lines.map((x) => tx(x)) : wnt.missing.map((x) => tx(x.text))), ...wnt.unconnected.map((x) => tx(x)), ...(c.warnings ?? []).map((x) => tx(x))];
  const quiet = !open.length && !zeros.length && !wnt.method_limits.length;
  // what the answer stands on, each said once ("No heat leaves Box 1: ... its faces are taken as insulated")
  const stands = [...new Set((c.assumptions ?? []).flatMap((g) => g.assumptions.map((x) => tx(x))))];
  const reasons = [...new Set((c.can_run.reasons ?? []).map((x) => tx(x)))];

  return (
    <div className="mdl mdl-c4">
      <div className="mdl-col mdl-c4-col">
        <motion.div custom={flow.direction} variants={m.card} initial="enter" animate="center" exit="exit" className="mdl-slide">
          <GlassCard ref={cardRef} className="mdl-card mdl-c4-card" aria-labelledby="c4-q">
            <div className="mdl-c4-top">
              <p className="mdl-c4-k">{t("model.c4.k")}</p>
              {/* an example opened here: the way to walk it from its first question */}
              {flow.target.copyOf ? (
                <button type="button" className="mdl-link mdl-c4-walk" onClick={() => flow.goto("A2.parts")}>
                  {t("model.c4.walk")}
                </button>
              ) : null}
            </div>
            <h1 id="c4-q" className="question question-s mdl-c4-lead">
              {ask ? t("model.c4.lead.ask", { ask }) : t("model.c4.lead.goals")}
            </h1>
            <div className="mdl-body mdl-c4-body">
              <ul className="mdl-c4-goals">
                {goalRows.map((g, i) => (
                  <li key={`${g.id}-${i}`} title={g.title}>
                    <span>{g.line}</span>
                    {g.limit ? <span className="mdl-c4-limit"> · {g.limit}</span> : null}
                  </li>
                ))}
              </ul>
              {askedAs || under ? <p className="mdl-c4-context">{[askedAs, under].filter(Boolean).join(" · ")}</p> : null}

              {/* in place of Run when it cannot run */}
              {state && !ready ? (
                <section className="mdl-verdict" role="status">
                  <p className="mdl-verdict-t">{tx(c.can_run.text)}</p>
                  {reasons.length ? (
                    <ul className="mdl-reasons">
                      {reasons.map((x, i) => (
                        <li key={i}>{x}</li>
                      ))}
                    </ul>
                  ) : null}
                  {check?.kind === "switch_on" && check.switch ? (
                  <div className="mdl-switch">
                    <Button variant="secondary" onClick={() => void allow()} disabled={switching || flow.busy}>
                      {t("model.c4.switch")}
                    </Button>
                    <p className="mdl-c4-context">{t("model.c4.switch.note")}</p>
                  </div>
                ) : check?.kind === "missing" && check.kind_words ? (
                  <p className="mdl-c4-context">{tx(check.kind_words)}</p>
                ) : null}
                {state === "not_yet" ? <Gaps contract={c} /> : null}
                  {state === "sound_but_machine_missing" ? (
                    <ul className="mdl-reasons">
                      {[...txts(c.can_run.unavailable), ...txts(c.can_run.also_missing)].map((x, i) => (
                        <li key={i}>{tx(x)}</li>
                      ))}
                    </ul>
                  ) : null}
                  {state === "not_exercised" ? (
                    <ul className="mdl-reasons">
                      {txts(c.can_run.not_exercised).map((x, i) => (
                        <li key={i}>{tx(x)}</li>
                      ))}
                    </ul>
                  ) : null}
                  {state === "sound_but_machine_missing" || state === "not_exercised" ? (
                    <button type="button" className="mdl-link" onClick={openMachine}>
                      {t("model.c4.machine")}
                    </button>
                  ) : null}
                </section>
              ) : null}
              <p className="mdl-c4-cost">{costLine}</p>
              <p className="mdl-c4-context">
                {differs ? `${t("model.runs.differs", { n: runs.data.core_run_count })} ` : ""}
                {c.cost.time_and_disk?.key === "C4.cost.estimate" ? t("model.c4.no_estimate") : tx(c.cost.time_and_disk)}
              </p>

              {stands.length ? (
                <section className="mdl-c4-not" aria-labelledby="c4-stands">
                  <h2 id="c4-stands" className="mdl-c4-h">
                    {t("model.c4.stands")}
                  </h2>
                  <ul className="mdl-c4-lines">
                    {stands.map((x, i) => (
                      <li key={i} className="is-open">
                        {x}
                      </li>
                    ))}
                  </ul>
                </section>
              ) : null}

              <section className="mdl-c4-not" aria-labelledby="c4-not">
                <h2 id="c4-not" className="mdl-c4-h">
                  {t("model.c4.not_tell")}
                </h2>
                {quiet && wnt.nothing_missing ? <p className="mdl-c4-line">{tx(wnt.nothing_missing)}</p> : null}
                <ul className="mdl-c4-lines">
                  {open.map((x, i) => (
                    <li key={`o${i}`} className="is-open">
                      {x}
                    </li>
                  ))}
                  {zeros.slice(0, SHOW).map((x, i) => (
                    <li key={`z${i}`}>{x}</li>
                  ))}
                </ul>
                {zeros.length > SHOW || wnt.method_limits.length ? (
                  <button type="button" className="mdl-link mdl-c4-more" onClick={() => shell.setDrawerOpen(true)}>
                    {zeros.length > SHOW ? t("model.c4.more", { n: zeros.length - SHOW }) : t("model.c4.limits.more")}
                  </button>
                ) : null}
              </section>

              {runNote ? (
                <p className="mdl-c4-context" role="status">
                  {t("model.c4.run_next")}
                </p>
              ) : null}
            </div>
          </GlassCard>
        </motion.div>
      </div>

      <AnimatePresence>
        {flying.length && target
          ? flying.map((f, i) => (
              <motion.span
                key={`${i}-${f.text}`}
                className="mdl-fly"
                initial={{ x: f.from.left, y: f.from.top, opacity: 1 }}
                animate={{ x: target.left + target.width / 2 - f.from.width / 2, y: target.top + 18 + (f.box % 3) * 24, opacity: [1, 1, 0], transition: { duration: 0.8, delay: i * 0.03, ease: [0.65, 0, 0.35, 1], opacity: { duration: 0.8, times: [0, 0.75, 1] } } }}
                onAnimationComplete={() => i === flying.length - 1 && onFlown()}
              >
                {f.text}
              </motion.span>
            ))
          : null}
      </AnimatePresence>
    </div>
  );
}

type TT = (k: MessageKey, v?: Record<string, string | number>) => string;

const capital = (x: string, locale: string) => x.charAt(0).toLocaleUpperCase(locale) + x.slice(1);

/** what reads zero, one short line each: the service's keyed lines, else the core's sentences said plainly */
function zeroLines(c: Contract, t: TT, tx: (x: Txt) => string, locale: string): string[] {
  const keyed = c.will_not_tell.reads_zero_lines;
  if (keyed?.length) return keyed.map((x) => tx(x));
  return c.will_not_tell.reads_zero.map((x) => zeroLine(x, t, tx, locale));
}

/** the Detail drawer of C4: each method's limits in the catalogue's words, everything that reads zero, the notes, each piece's cost */
function ContractDetail({ contract: c }: { contract: Contract }) {
  const { t, tx, locale } = useSettings();
  const wnt = c.will_not_tell;
  const zeros = zeroLines(c, t, tx, locale);
  return (
    <>
      {wnt.method_limits.length ? (
        <section className="facts-section mdl-dsec">
          <p className="facts-title">{t("model.c4.limits")}</p>
          {wnt.method_limits.map((x, i) => (
            <div key={i} className="mdl-dlimit">
              <p className="mdl-dlimit-what">{tx(x.what)}</p>
              <p className="mdl-dlimit-text">{tx(x.limit)}</p>
            </div>
          ))}
        </section>
      ) : null}
      {zeros.length ? (
        <section className="facts-section mdl-dsec">
          <p className="facts-title">{t("model.c4.reads_zero")}</p>
          <ul className="mdl-lines">
            {zeros.map((x, i) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
        </section>
      ) : null}
      {wnt.notes.length || wnt.resolver_notes.length ? (
        <section className="facts-section mdl-dsec">
          <p className="facts-title">{t("model.c4.notes")}</p>
          <ul className="mdl-lines">
            {[...wnt.notes, ...wnt.resolver_notes].map((x, i) => (
              <li key={i}>{tx(x)}</li>
            ))}
          </ul>
        </section>
      ) : null}
      <section className="facts-section mdl-dsec">
        <p className="facts-title">{t("model.c4.pieces")}</p>
        <ul className="mdl-pieces">
          {c.cost.pieces.map((p, i) => (
            <li key={i}>
              <span>{tx(p.what)}</span>
              <span className="tag">{costWord(p.cost, t)}</span>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}

/**
 * "coolant_temperature in Body 1 has nothing feeding it, so it is zero." (the core's line, with the
 * quantity's id) said with the quantity's name, in the person's language; any other line as it came
 */
const ZERO = /^([a-z][a-z0-9_]*) in (.+) has nothing feeding it, so it is zero\.?$/;
function zeroLine(x: Txt, t: (k: MessageKey, v?: Record<string, string | number>) => string, tx: (x: Txt) => string, locale: string): string {
  const m = x.source === "core" ? ZERO.exec(x.text) : null;
  if (!m) return tx(x);
  const line = t("model.c4.zero", { quantity: quantityName(m[1], locale === "tr" ? "tr" : "en", "inside"), body: m[2] });
  return line.charAt(0).toLocaleUpperCase(locale) + line.slice(1);
}

/** the study's own gaps, by name, each with the card that can fix it */
function Gaps({ contract }: { contract: Contract }) {
  const flow = useFlow();
  const { t, tx } = useSettings();
  const cards = flow.flow?.cards ?? [];
  const questions = openCards(flow.flow);
  const zeros = cards.find((c) => c.id === "C1.zeros");
  const cardFor = (text: string): Card | null => {
    const q = questions.find((c) => c.prompt.text === text || (c as { hole?: { question?: string } }).hole?.question === text);
    if (q) return q;
    if (zeros && Array.isArray(zeros.value) && (zeros.value as { question?: Txt }[]).some((z) => z.question?.text === text)) return zeros;
    // a sentence that names the method a question was answered with ("chemistry.cell_kinetics in Body 1")
    const byMethod = questions.find((c) => typeof c.value === "string" && c.value.includes("/") && text.includes(c.value.replace("/", ".")));
    if (byMethod) return byMethod;
    // a sentence that names a computation the model holds: the goal it is there for
    const summary = summaryOf(flow.flow);
    const dom = summary?.domains.find((d) => text.includes(`${d.capability}.${d.method}`));
    const goal = dom?.why ? /goal (\S+)/.exec(dom.why.text)?.[1] : undefined;
    const goalCard = goal ? flow.findCard(`B2.quantity:${goal}`) : null;
    if (goalCard) return goalCard;
    // a sentence that names a question's quantity and part
    return (
      (questions as FieldCard[]).find((c) => c.quantity && text.includes(String(c.quantity)) && (!c.where || text.includes(String(c.where)))) ?? null
    );
  };
  const rows: { text: Txt; card: Card | null }[] = [
    ...contract.will_not_tell.missing.filter((x) => x.blocking).map((x) => ({ text: x.text, card: cardFor(x.text.text) })),
    ...txts(contract.can_run.problems).map((x) => ({ text: x, card: cardFor(x.text) })),
  ];
  const first = flow.flow?.current ? flow.findCard(flow.flow.current) : null;
  return (
    <ul className="mdl-gaps">
      {rows.map((r, i) => {
        const target = r.card ?? (first && first.station !== "model" ? first : null) ?? (questions.find((q) => !q.answered && q.required) || null);
        return (
          <li key={i}>
            <span className="mdl-gap-t">{tx(r.text)}</span>
            {target ? (
              <button type="button" className="mdl-link" onClick={() => flow.goto(target.id)}>
                {t("model.c4.fix", { card: shortCard(target, tx) })}
              </button>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

function shortCard(c: Card, tx: (t: Txt | null | undefined) => string): string {
  const s = tx(c.prompt);
  return s.length > 48 ? `${s.slice(0, 46)}…` : s;
}

/** This machine, as machine.engines lists it, until the run package wires its page */
function Machine() {
  const { t, tx } = useSettings();
  const [list, setList] = useState<{ id: string; label: Txt; check?: { exercised: boolean; why?: Txt } }[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let dead = false;
    api.call<{ engines: { id: string; label: Txt; check?: { exercised: boolean; why?: Txt } }[] }>("machine.engines").then(
      (r) => !dead && setList(r.engines),
      (e) => !dead && setError(e instanceof Error ? e.message : String(e)),
    );
    return () => {
      dead = true;
    };
  }, []);
  return (
    <section className="facts-section mdl-dsec">
      <p className="facts-title">{t("model.machine.title")}</p>
      {error ? <ErrorState title={t("state.error.title")} detail={error} retryLabel={t("state.retry")} /> : null}
      {!list && !error ? <LoadingState label={t("model.machine.loading")} /> : null}
      {list ? (
        <ul className="mdl-const-list mdl-const-mat">
          {list.map((e) => (
            <li key={e.id}>
              <span className="mdl-const-n">{tx(e.label)}</span>
              <span className="mdl-const-v">{e.check && isTxt(e.check.why) ? tx(e.check.why) : ""}</span>
            </li>
          ))}
        </ul>
      ) : null}
      <p className="facts-empty mdl-gap">{t("model.machine.later")}</p>
    </section>
  );
}

/* ================================================================ empty */

function Shelled({ title, state }: { title: Txt; state: "empty" }) {
  const { t, tx } = useSettings();
  const flow = useFlow();
  useBottom({ showBack: true, showContinue: false, hints: ["back"], onBack: () => backFrom(flow, flow.cursor) });
  return (
    <div className="mdl">
      <div className="mdl-col">
        <GlassCard className="mdl-card">
          <CardHeader prompt={tx(title)} size="s" />
          <div className="mdl-gap">{state === "empty" ? <EmptyState text={t("model.c3.no_value")} /> : null}</div>
        </GlassCard>
      </div>
    </div>
  );
}
