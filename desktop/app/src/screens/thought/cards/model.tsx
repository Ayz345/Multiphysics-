/**
 * Card 4, "This is how it will be computed" (PROTOCOL.md "Card 4: model"): WHICH SOLVER computes WHAT, ON WHICH PARTS, and WHAT PASSES BETWEEN
 * THEM. Drawn from the service's card as it comes; every word, number and reason is the service's.
 *
 *   pending questions   first, one row each (`card.pending`, kind "question"), answered before Run
 *   the chain strip     with two or more solvers (`card.chain`): a map; focus or the pointer on a node
 *                       lights its parts on the stage and marks its row, a click opens the row
 *   solver rows         built-in phenomena and engine uses alike: plain words, the real name brighter,
 *                       the cost pill; a stand-in is said in the service's own words ("read from a
 *                       stored table, the program is not started", "a formula in place of OpenMC")
 *                       Opened: the level list, which parts, the lead inputs (sections level, parts, lead)
 *   the links row       what passes between them: the links, and with a loop how they agree
 *   one solver          the chosen level's limits said under it, with a link to its other levels
 *   the verdict         only when it cannot run here: the service's head, reasons and switch
 *   the add line        "+ Something else also happens" (phenomenon.add on the parts it asks) and
 *                       "+ Connect a solver", its list shown as the service gives it
 *   the contract        answers, rests on, will not say, costs
 *   Run                 the bottom row's Continue ("Run") with the folder chip; it hands over to the run
 *                       station exactly as C4 does (model/handoff requestRun with flow.get and
 *                       model.contract); Enter while it cannot run points at what stops it
 */
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { api, Refused } from "../../../api";
import type { Flow, Json, Txt } from "../../../api/types";
import { thoughtCursor, thoughtPlace, useFlow } from "../../../app/flow";
import { useSettings } from "../../../app/settings";
import { useQuantityName } from "../../../i18n/quantities";
import { costWord, levelWord } from "../../../i18n/levels";
import { AddButton, Assumption, Contract, ContractLine, Divider, Field as FieldBox, FieldLine, InfoLine, InfoLink, Pill, PillMenu } from "../../../ui/thought";
import { requestRun } from "../../model/handoff";
import { bytes } from "../../run/format";
import { CURSOR } from "../../run/nav";
import { runStore } from "../../run/store";
import type { Status } from "../../run/types";
import type { Contract as C4Contract } from "../../model/shapes";
import { arriveOpen, registerCard, type CardCtx, type RowBodyProps } from "../cards";
import { useThoughtFlow } from "../store";
import { SectionView } from "../FieldControl";
import { Said } from "../text";
import type { Field, Row, Section, ThoughtCard } from "../types";
import { ChainStrip, LeadInputs, LevelList, LinkList, LoopSettings, ModelAdd, PartsPick, Verdict, type AddChoice, type Chain, type ChainEdge, type Level, type LinkView, type Switch } from "./model/index";

/* ---------------------------------------------------------------- the service's shapes (PROTOCOL "Card 4") */

type SolverRow = Row & {
  source?: "domain" | "engine";
  parts?: string[];
  runs_here?: boolean;
  runs_here_why?: Txt | null;
  switch?: Switch | null;
  stand_in?: Txt | null;
  cadence?: Txt | null;
  other_settings?: Txt | null;
  limits?: Txt | null;
  engine?: string;
  /** the chain strip's name (1aee529): keyed for a built-in, the program's proper name for an engine use */
  short?: Txt | null;
  /** the catalogue id ("heat.lumped") or the program's name ("OpenMC"); the row's line carries it */
  real?: string | null;
  /** one solver: the level the in-place "how else" link opens, and its words */
  points_to?: string | null;
  points_to_text?: Txt | null;
  /** the row's long sentence ("How hot each part gets"); its name is short ("Heat") */
  summary?: Txt | null;
  /** the core's own English (label, why, limits): a fallback, never printed in the row */
  core?: Record<string, Txt> | null;
};

interface WireLink {
  id: string;
  quantity: string;
  where: string;
  from: string;
  to: string;
  cadence: string;
  within_model?: boolean;
  proven: { by: string } | null;
  line: Txt;
  proof?: Txt | null;
}

interface WireLoop {
  id: string;
  members: string[];
  line: Txt;
  mc_noise: Txt | null;
}

interface WireLevel {
  id: string;
  /** the catalogue id (heat.lumped, heat.stack_1d, heat.fem) or meshfem */
  real?: string | null;
  /** a level run by an outside program says so at its right ("outside program"), with no tier or cost */
  side?: Txt | null;
  plain: Txt;
  help?: Txt | null;
  limits?: Txt | null;
  tier?: string | null;
  cost?: { text: string; key: string | null; id: string } | null;
  chosen: boolean;
  available: boolean;
  why_not: Txt | null;
  runs_here: boolean;
  runs_here_why: Txt | null;
  switch: Switch | null;
}

interface WireVerdict {
  can_run: boolean;
  text: Txt;
  reasons: { solver: string | null; text: Txt }[];
  switch: Switch | null;
}

interface WireAdd {
  id: string;
  label: Txt;
  /** "+ Connect a solver": no form on the list itself (the formula and the table entries carry theirs) */
  form?: null;
  asks?: Txt;
  available?: boolean;
  offered?: { id: string; label: Txt; plain?: Txt; help?: Txt; applies_to?: string[]; available: boolean; why_not?: Txt | null; note?: Txt | null; method?: string; form?: ConnectFormShape | OfferForm }[];
}

/** an offer's own form (the reaction: parts, fuel, Ea, heat of reaction, A), sent once with its method */
interface OfferForm {
  sections: Section[];
  method?: string;
  params?: Record<string, Json>;
  focus?: string | null;
}

/** the form of a "Connect a solver" entry (your own formula; a stored table), PROTOCOL "Add" */
interface ConnectFormShape {
  kind: string;
  engines: { id: string; label: Txt; modes: { id: string; label: Txt; produces: { id: string; label: Txt }[] }[] }[];
  sections: Section[];
  focus?: string | null;
}

interface WireContract {
  answers?: Txt[];
  rests_on?: Txt[];
  will_not_say?: Txt[];
  cost?: Txt | null;
  labels?: Record<"answers" | "rests_on" | "will_not_say" | "cost", Txt>;
}

const links = (c: ThoughtCard) => (c.links ?? []) as unknown as WireLink[];
const loops = (c: ThoughtCard) => (c.loops ?? []) as unknown as WireLoop[];
const verdictOf = (c: ThoughtCard) => (c.verdict ?? null) as unknown as WireVerdict | null;
const solverRow = (c: ThoughtCard, id: string) => (c.rows.find((r) => r.id === id) ?? null) as SolverRow | null;
const section = (row: Row, id: string): Section | null => row.form?.sections.find((s) => s.id === id) ?? null;
const study = (text: string): Txt => ({ key: null, text, source: "study" });
/** an "app" word by its key, its English as the fallback */
const keyed = (key: string | null | undefined, text: string): Txt => (key ? { key, text, source: "app" } : study(text));
const str = (x: Json | undefined): string => (typeof x === "string" ? x : "");
const pending = (c: ThoughtCard) => c.pending ?? [];

/**
 * A solver's own short name, for the strip's nodes and a link's two ends: an engine use's program
 * (the catalogue's label up to its " - ": "OpenMC"), a built-in phenomenon's level ("Point kinetics
 * with reactivity feedback", keyed when the service keys it). The contract gives no short name yet.
 */
function shortName(r: SolverRow | null, tx: (t: Txt | null) => string): string {
  if (!r) return "";
  // the service's own short name (keyed, or the program's proper name); else the row's level words
  if (r.short) return tx(r.short);
  const a = r.line?.args ?? {};
  if (r.source === "engine" && str(a.engine)) return tx(keyed(str(a.engine_key) || null, str(a.engine)));
  if (str(a.level)) return tx(keyed(str(a.level_key) || null, str(a.level)));
  return tx(r.name);
}

/** where a solver works, in a few words: its parts, "every part", or a count */
function whereWords(parts: string[], all: number, t: (k: "thought.model.parts.all" | "thought.model.parts.count", v?: Record<string, string | number>) => string): string {
  if (parts.length > 1 && all > 1 && parts.length >= all) return t("thought.model.parts.all");
  if (parts.length > 3) return t("thought.model.parts.count", { count: parts.length });
  return parts.join(", ");
}

/** a link's cadence words: its line's keyed arg */
const cadenceOf = (l: WireLink): Txt => keyed(str(l.line.args?.cadence_key) || null, str(l.line.args?.cadence) || l.cadence);

/* ---------------------------------------------------------------- the strip */

function ModelStrip({ ctx }: { ctx: CardCtx }) {
  const { t, tx } = useSettings();
  const qn = useQuantityName();
  const flow = useFlow();
  const all = flow.scene?.bodies.length ?? 0;
  const card = ctx.card;
  const chain = useMemo((): Chain | null => {
    if (!card.chain || card.chain.nodes.length < 2) return null;
    const nodes = card.chain.nodes.map((id) => {
      const r = solverRow(card, id);
      const parts = r?.parts ?? r?.highlight.parts ?? [];
      const where = [whereWords(parts, all, t), r?.cadence ? tx(r.cadence) : ""].filter(Boolean).join(" · ");
      return { id, name: study(shortName(r, tx)), plain: r?.name ?? study(id), where: study(where), runs_here: r?.runs_here !== false, parts, row: r ? id : null };
    });
    // one arrow per thing that passes between two solvers: a quantity on several parts is one arrow
    const edges: ChainEdge[] = [];
    for (const id of card.chain.edges) {
      const l = links(card).find((x) => x.id === id);
      if (!l) continue;
      const cad = cadenceOf(l);
      const same = edges.find((e) => e.from === l.from && e.to === l.to && e.id.split("|")[1] === l.quantity && tx(e.cadence) === tx(cad));
      if (same) continue;
      edges.push({ id: `${l.id}|${l.quantity}`, from: l.from, to: l.to, quantity: study(qn(l.quantity, "inside")), cadence: cad, proven: l.proven });
    }
    return { nodes, edges };
  }, [card, all, t, tx, qn]);
  if (!chain) return null;
  return (
    <ChainStrip
      chain={chain}
      lit={ctx.open?.row ?? null}
      onLight={(n) => ctx.light(n ? { parts: n.parts, row: n.row } : null)}
      onOpen={(n) => n.row && ctx.openRow(n.row)}
    />
  );
}

/* ---------------------------------------------------------------- the switch: lift the app's own safety setting */

async function lift(ctx: CardCtx, sw: Switch) {
  await api.call(sw.method, sw.params);
  // the card worked out again with programs allowed (a read through the frame, so its reply is applied)
  await ctx.edit("thought.card", { card: "model" });
}

/* ---------------------------------------------------------------- a solver row, opened */

/**
 * A solver's own settings as the generic controls draw them (d163977): a stand-in the person stated has
 * keyed fields (formulas one per quantity, needs a checklist, where the parts); a quantity by the app's
 * name for its id; a setting that is not the person's to change (editable false) is read, not a box.
 */
function settingFields(fields: Field[], qn: (id: string, form?: "start" | "inside") => string, tx: (t: Txt | null | undefined) => string): Field[] {
  type Q = Txt & { id?: string; quantity_id?: string };
  const qLabel = (q: Q): Txt => study(qn(String(q.quantity_id ?? q.id ?? ""), "start") || tx(q));
  return fields.flatMap((f): Field[] => {
    const x = f as Field & { editable?: boolean; quantities?: Q[] };
    if (x.editable === false) return [{ ...f, kind: "json" as Field["kind"] }];
    if (f.kind === ("formulas" as Field["kind"])) {
      const map = f.value && typeof f.value === "object" && !Array.isArray(f.value) ? (f.value as Record<string, Json>) : {};
      return (x.quantities ?? []).map((q) => {
        const id = String(q.quantity_id ?? q.id ?? "");
        return { ...f, id: `formulas:${id}`, kind: "text", label: qLabel(q), value: map[id] ?? "" };
      });
    }
    if (f.choices?.length)
      return [{ ...f, choices: (f.choices as unknown as (Q & { label?: Txt })[]).map((c) => ({ id: String(c.id ?? c.quantity_id), label: c.label ?? qLabel(c) })) }];
    return [f];
  });
}

function SolverBody({ row, ctx }: RowBodyProps) {
  const { t, tx } = useSettings();
  const flow = useFlow();
  const qn = useQuantityName();
  const r = row as SolverRow;
  const levelSec = section(row, "level");
  const partsSec = section(row, "parts");
  const leadSec = section(row, "lead");
  const otherSec = section(row, "other");
  const others = (row.form?.sections ?? []).filter((s) => !["level", "parts", "lead", "other"].includes(s.id));
  const wire = ((levelSec?.levels ?? []) as unknown as WireLevel[]) ?? [];
  const levels: Level[] = wire.map((l) => ({
    id: l.id,
    plain: l.plain,
    help: l.help ?? l.limits ?? l.plain,
    // the real name as the mockup shows it: the method's id ("heat.lumped"), an engine's ("meshfem")
    real: typeof l.real === "string" && l.real ? l.real : l.id.startsWith("engine/") ? l.id.slice(7) : l.id.replace("/", "."),
    tier: l.tier ? study(levelWord(l.tier, t)) : (l.side ?? null),
    cost: l.cost ? keyed(l.cost.key, l.cost.text) : null,
    chosen: l.chosen,
    available: l.available,
    why_not: l.why_not,
    runs_here: l.runs_here,
    runs_here_why: l.runs_here_why,
    switch: l.switch,
  }));
  const partsField = partsSec?.fields?.find((f) => f.id === "parts") ?? null;
  const partsEditable = !!partsField && (partsField as Field & { editable?: boolean }).editable !== false;
  const leadFields = leadSec?.fields ?? [];
  // the lead inputs' own sentences said once ("From each part's material: change it on the System card.")
  const leadLines = [...new Map(((leadSec?.lead_inputs ?? []) as { from?: string; line?: Txt }[]).filter((x) => x.from === "material" && x.line).map((x) => [tx(x.line!), x.line!])).values()];
  // "n other settings" only while those settings are not themselves shown (a stand-in's own section shows them)
  const moreText = others.some((s) => s.fields?.length) ? null : ((leadSec?.info?.[0] ?? r.other_settings ?? null) as Txt | null);
  const stated = r.source === "engine" && !!r.stand_in;
  const set = (params: Record<string, unknown>) => void ctx.edit(stated ? "solver.set" : "phenomenon.set", { row: row.id, ...params });
  const raw = (v: Json) => (v && typeof v === "object" && !Array.isArray(v) && "value" in v ? (v as { value: Json }).value : v);
  const focus = row.form?.focus ?? null;
  return (
    <>
      {r.summary ? <InfoLine style={{ marginTop: 0 }}>{tx(r.summary)}</InfoLine> : null}
      {levels.length ? (
        <div data-section="level">
          <LevelList levels={levels} label={levelSec?.label ? tx(levelSec.label) : undefined} onChoose={(l) => set({ level: l.id })} onSwitch={(sw) => void lift(ctx, sw)} />
        </div>
      ) : null}
      {(levels.length && (partsEditable || leadFields.length)) ? <Divider /> : null}
      {partsField && partsEditable ? (
        <div data-section="parts">
          <PartsPick
            parts={(partsField.choices ?? []).map((c) => c.id)}
            on={Array.isArray(partsField.value) ? (partsField.value as string[]) : []}
            label={partsSec?.label ? tx(partsSec.label) : undefined}
            onChange={(parts) => set({ parts })}
          />
        </div>
      ) : null}
      {leadFields.length || moreText ? (
        <div data-section="lead">
          <LeadInputs
            lead={leadFields}
            // "Other n settings": in place when the service's form carries them (section "other",
            // asked with open {row, section: "other"}); until then the count is said, quietly
            others={otherSec?.fields ?? []}
            onMore={() => ctx.openRow(row.id, "other")}
            moreText={moreText}
            note={leadLines.length ? study(leadLines.map((x) => tx(x)).join(" ")) : null}
            onCommit={(f, v) => set({ params: { [f.id]: raw(v) } })}
            onMaterial={(part) => {
              // the System card with that part open on its material
              arriveOpen("system", { row: `part:${part}`, section: "material" });
              flow.enterPlace(thoughtCursor("system"), thoughtPlace("system"));
            }}
            autoFocus={focus && focus !== "level" ? focus : undefined}
          />
        </div>
      ) : null}
      {others.map((s) => (
        <SectionView
          key={s.id}
          section={{ ...s, fields: settingFields(s.fields ?? [], qn, tx) }}
          onCommit={(f, v) => {
            // a formula box writes the whole formulas map back, the others theirs
            if (f.id.startsWith("formulas:")) {
              const all = (s.fields ?? []).find((x) => x.id === "formulas")?.value;
              const map = all && typeof all === "object" && !Array.isArray(all) ? (all as Record<string, Json>) : {};
              set({ params: { formulas: { ...map, [f.id.slice(9)]: raw(v) } } });
            } else set({ params: { [f.id]: raw(v) } });
          }}
        />
      ))}
    </>
  );
}

/* ---------------------------------------------------------------- what passes between them, opened */

function LinksBody({ row, ctx }: RowBodyProps) {
  const { tx } = useSettings();
  const qn = useQuantityName();
  const card = ctx.card;
  const linkSec = section(row, "links");
  const loopSec = section(row, "loop");
  const wire = ((linkSec?.links ?? links(card)) as unknown as WireLink[]) ?? [];
  const name = (id: string) => study(shortName(solverRow(card, id), tx));
  const list: LinkView[] = wire.map((l) => ({ id: l.id, quantity: study(qn(l.quantity, "start")), from: name(l.from), to: name(l.to), where: study(l.where), cadence: cadenceOf(l), proven: l.proven ?? (l.within_model ? { by: "within" } : null), proof: l.proof ?? null }));
  const unproven = wire.find((l) => !l.proven && !l.within_model)?.proof ?? null;
  const loopId = typeof loopSec?.loop === "string" ? loopSec.loop : null;
  const noise = loops(card).find((x) => x.id === loopId)?.mc_noise ?? null;
  return (
    <>
      {list.length ? (
        <div data-section="links">
          <LinkList links={list} unprovenNote={unproven} label={linkSec?.label ? tx(linkSec.label) : undefined} />
        </div>
      ) : null}
      {loopSec?.fields?.length ? (
        <>
          <Divider />
          <LoopSettings
            loop={{ id: loopId ?? "loop", solvers: [], fields: loopSec.fields, help: loopSec.info?.[0] ?? null, noise }}
            onSet={(p, v) => void ctx.edit("link.set", { [p]: v })}
            autoFocus={row.form?.focus && row.form.focus !== "loop" ? row.form.focus : undefined}
          />
        </>
      ) : null}
    </>
  );
}

/* ---------------------------------------------------------------- a question the resolver asks first */

/** a resolver question with no field to answer in (fixture Q: "stress in Kutu is not a field here"):
 *  its keyed ways out, each a door to where it is done */
interface WayOutCard {
  options?: { exits?: { id: string; label: Txt }[]; methods?: unknown[] };
  exits?: Txt;
  why_items?: (Txt & { goal?: string })[];
}

function QuestionBody({ row, ctx }: RowBodyProps) {
  const { t, tx } = useSettings();
  const flow = useFlow();
  const sections = row.form?.sections ?? [];
  return (
    <>
      {sections.map((s) => {
        if (s.fields?.length)
          return <SectionView key={s.id} section={s} autoFocusField={row.form?.focus} onCommit={(_f, v) => void ctx.edit("question.answer", { row: row.id, value: v })} />;
        const c = ((s as Section & { card?: WayOutCard }).card ?? null) as WayOutCard | null;
        const exits = (c?.options?.exits ?? []).filter((e) => e.label);
        if (!exits.length) return null;
        const goal = c?.why_items?.find((x) => x.goal)?.goal ?? null;
        // the doors: the goal's own row on the question card (its "which value"); "+ Connect a solver" here;
        // another method only where the question lists one (it answers question.answer with it)
        const doors: Record<string, (() => void) | null> = {
          reduce: goal
            ? () => {
                arriveOpen("question", { row: `goal:${goal}`, section: null });
                flow.enterPlace(thoughtCursor("question"), thoughtPlace("question"));
              }
            : null,
          engine: () => document.querySelectorAll<HTMLElement>(".tc-card .tc-add .tc-plus")[1]?.focus(),
          method: null,
        };
        const why = { reduce: "model.field.no_reduce", engine: "model.field.no_engine", method: "model.field.no_method" } as const;
        return (
          <div key={s.id} data-section={s.id}>
            {c?.exits ? (
              <InfoLine style={{ marginTop: 0 }}>
                <Said t={c.exits} />
              </InfoLine>
            ) : null}
            <FieldLine>
              {exits.map((e) => {
                const go = doors[e.id] ?? null;
                return (
                  <FieldBox key={e.id} label="" fieldId={`exit:${e.id}`}>
                    <Pill plain muted={!go} title={go ? undefined : t(why[e.id as keyof typeof why] ?? "model.field.no_method")} onClick={() => go?.()}>
                      {tx(e.label)}
                    </Pill>
                  </FieldBox>
                );
              })}
            </FieldLine>
          </div>
        );
      })}
    </>
  );
}

/* ---------------------------------------------------------------- under the rows */

/**
 * "+ Connect a solver" with the service's own form (its next batch): the chosen engine, the form's fields
 * as it gives them, sent once with solver.add. Nothing here guesses a field the form does not have.
 */
function ConnectForm({ form, ctx, onDone }: { form: ConnectFormShape; ctx: CardCtx; onDone(): void }) {
  const { t, tx } = useSettings();
  const qn = useQuantityName();
  const given = form.sections.flatMap((s) => s.fields ?? []);
  const [values, setValues] = useState<Record<string, Json>>(() => Object.fromEntries(given.map((f) => [f.id, f.value ?? null])));
  // a quantity by the app's own name for it (the form's labels are the core's English)
  const quantity = (c: { id: string; label: Txt }): { id: string; label: Txt } => ({ id: c.id, label: study(qn(c.id, "start") || tx(c.label)) });
  const engine = form.engines.find((e) => e.id === values.engine) ?? null;
  const mode = engine?.modes.find((m) => m.id === values.usage) ?? null;
  const produces = Array.isArray(values.produces) ? (values.produces as string[]) : [];
  const formulas = (values.formulas && typeof values.formulas === "object" && !Array.isArray(values.formulas) ? values.formulas : {}) as Record<string, Json>;
  // the form's fields with the choices that follow from the ones above (choices_from), one formula box per
  // quantity it gives (one_per: produces), the table's file as a path box
  const fields: Field[] = given.flatMap((f): Field[] => {
    const from = (f as Field & { choices_from?: string }).choices_from;
    if (from === "engine.modes") return [{ ...f, value: values[f.id] ?? null, choices: (engine?.modes ?? []).map((m) => ({ id: m.id, label: m.label })) }];
    if (from === "engine.modes.produces") return [{ ...f, value: produces, choices: (mode?.produces ?? []).map(quantity) }];
    if (f.kind === ("formulas" as Field["kind"]))
      return produces.map((q) => ({ ...f, id: `formulas:${q}`, kind: "text", label: study(qn(q, "start") || q), value: (formulas[q] as Json) ?? "" }));
    if (f.kind === ("file" as Field["kind"])) return [{ ...f, kind: "text", value: values[f.id] ?? "" }];
    if (f.id === "needs") return [{ ...f, value: values[f.id] ?? [], choices: (f.choices ?? []).map(quantity) }];
    return [{ ...f, value: values[f.id] ?? f.value ?? null }];
  });
  const put = (id: string, v: Json) =>
    setValues((x) => {
      if (id.startsWith("formulas:")) return { ...x, formulas: { ...formulas, [id.slice(9)]: v } };
      // a new program clears what followed from the old one
      if (id === "engine") return { ...x, engine: v, usage: null, produces: [], formulas: {} };
      if (id === "usage") return { ...x, usage: v, produces: [], formulas: {} };
      return { ...x, [id]: v };
    });
  // a choice with one way only is taken: the one program, its one use, the one quantity it gives
  useEffect(() => {
    if (!values.engine && form.engines.length === 1) put("engine", form.engines[0].id);
    else if (engine && !values.usage && engine.modes.length === 1) put("usage", engine.modes[0].id);
    else if (mode && !produces.length && (mode.produces ?? []).length === 1) put("produces", [mode.produces![0].id]);
  }, [values.engine, values.usage, produces.length]); // eslint-disable-line react-hooks/exhaustive-deps
  const ready = !!values.engine && !!values.usage && produces.length > 0;
  const send = () => {
    const kept = Object.fromEntries(Object.entries(values).filter(([, v]) => v !== null && v !== "" && !(Array.isArray(v) && !v.length)));
    void ctx.edit("solver.add", { kind: form.kind, ...kept });
    onDone();
  };
  return (
    <div className="tc-m-addlist" data-section="connect">
      {form.sections.map((s) => (
        <span key={s.id} style={{ display: "contents" }}>
          <SectionView section={{ ...s, fields }} autoFocusField={form.focus ?? undefined} onCommit={(f, v) => put(f.id, v)} />
          {(s.info ?? []).map((x, i) => (
            <p key={i} className="tc-m-add-head">
              <Said t={x} />
            </p>
          ))}
        </span>
      ))}
      <div className="tc-m-add-foot">
        <AddButton
          disabled={!ready}
          onClick={() => {
            if (ready) send();
          }}
        >
          {t("thought.model.add.confirm")}
        </AddButton>
        <InfoLink onClick={onDone}>{t("thought.model.add.cancel")}</InfoLink>
      </div>
    </div>
  );
}

function Below({ ctx }: { ctx: CardCtx }) {
  const { t, tx, txWith } = useSettings();
  // a run the service would not start (a scan whose runs would all be the same: identical_runs), said here
  const [runSaid, setRunSaid] = useState<Txt | null>(null);
  runRefusal.set = setRunSaid;
  flowNow.current = useFlow();
  const tf = useThoughtFlow();
  titleNow.current = tf ? (typeof tf.title === "string" ? tf.title : tx(tf.title)) : null;
  const [connecting, setConnecting] = useState<string | null>(null);
  const card = ctx.card;
  const v = verdictOf(card);
  const solvers = card.rows.filter((r) => r.kind === "solver") as SolverRow[];
  const one = card.one_solver ? solvers[0] : null;
  const add = (card.add ?? []) as unknown as WireAdd[];
  const phen = add.find((a) => a.id === "phenomenon");
  const conn = add.find((a) => a.id === "solver");
  const connectForm = ((connecting && conn?.offered?.find((o) => o.id === connecting)?.form) || null) as ConnectFormShape | null;
  const choice = (o: NonNullable<WireAdd["offered"]>[number]): AddChoice => ({
    id: o.id,
    label: o.plain ?? o.label,
    detail: o.note ?? o.help ?? (o.plain ? o.label : null),
    available: o.available,
    why_not: o.why_not ?? null,
    parts: o.applies_to ?? [],
    form: !!(o.form && !("engines" in o.form)),
  });
  const [reacting, setReacting] = useState<string | null>(null);
  const offerForm = (reacting && (phen?.offered?.find((o) => o.id === reacting)?.form as OfferForm | undefined)) || null;
  const k = (card.contract ?? null) as unknown as WireContract | null;
  const lines = (xs: Txt[] | undefined): ReactNode =>
    [...new Map((xs ?? []).map((x) => [tx(x), x])).values()].map((x, i) => (
      <span key={i}>
        {i ? " · " : null}
        <Said t={x} />
      </span>
    ));
  const terms = k
    ? (["answers", "rests_on", "will_not_say", "cost"] as const).filter((n) => (n === "cost" ? !!k.cost : !!k[n]?.length))
    : [];
  return (
    <>
      {one?.limits ? (
        <Assumption>
          <span>
            {tx(one.limits)}
            {one.points_to ? (
              <>
                {" "}
                <InfoLink onClick={() => ctx.openRow(one.id, "level")}>{one.points_to_text ? tx(one.points_to_text) : t("thought.model.levels.see")}</InfoLink>
              </>
            ) : null}
          </span>
        </Assumption>
      ) : null}
      {v && !v.can_run ? <Verdict verdict={{ text: v.text, reasons: v.reasons.map((x) => x.text), switch: v.switch }} onSwitch={(sw) => void lift(ctx, sw)} /> : null}
      {phen || conn ? (
        <ModelAdd
          phenomena={(phen?.offered ?? []).map(choice)}
          solvers={(conn?.offered ?? []).map((o) => ({ ...choice(o), parts: [] }))}
          labels={{ phenomenon: phen ? tx(phen.label) : undefined, solver: conn ? tx(conn.label) : undefined }}
          readOnly={(conn?.offered ?? []).some((o) => o.form) ? [] : ["solver"]}
          onAdd={(kind, c, parts) => {
            if (kind === "phenomenon" && c.form) setReacting(c.id);
            else if (kind === "phenomenon") void ctx.edit("phenomenon.add", { capability: c.id, parts });
            if (kind === "solver") setConnecting(c.id);
          }}
          style={{ marginTop: 10 }}
        />
      ) : null}
      {connectForm ? <ConnectForm form={connectForm} ctx={ctx} onDone={() => setConnecting(null)} /> : null}
      {offerForm && reacting ? <OfferFormView form={offerForm} capability={reacting} ctx={ctx} onDone={() => setReacting(null)} /> : null}
      {runSaid ? (
        <p className="tc-refusal" role="alert" style={{ margin: "10px 0 0" }}>
          {tx(runSaid)}
        </p>
      ) : null}
      {/* an add refused (the reaction's fuel, a solver that cannot be connected): said under the add (B7) */}
      {ctx.refusedAway ? (
        <p className="tc-refusal" role="alert" style={{ margin: "10px 0 0" }}>
          {tx(ctx.refusedAway)}
        </p>
      ) : null}
      {terms.length && k ? (
        <>
          <Divider />
          <Contract>
            {terms.map((n) => (
              <ContractLine key={n} term={k.labels?.[n] ? tx(k.labels[n]) : n}>
                {n === "cost" && k.cost ? txWith(k.cost, { slowest: costWord(str(k.cost.args?.slowest_id), t) }) : lines(k[n as "answers" | "rests_on" | "will_not_say"])}
              </ContractLine>
            ))}
          </Contract>
        </>
      ) : null}
    </>
  );
}

/* ---------------------------------------------------------------- Run: as C4 hands over */

/** Run's refusal said on the card (the card's bottom is not a component; the card body registers its setter) */
const runRefusal: { set: ((t: Txt | null) => void) | null } = { set: null };

/**
 * An offer's own form (the reaction): its fields with the generic controls, the values kept here and sent
 * once with the offer's method ("Add"); a required field left empty keeps Add off. A refusal of the add
 * (model.add.fuel.missing) is said under the add line by the card.
 */
function OfferFormView({ form, capability, ctx, onDone }: { form: OfferForm; capability: string; ctx: CardCtx; onDone(): void }) {
  const { t } = useSettings();
  const given = form.sections.flatMap((s) => s.fields ?? []);
  const [values, setValues] = useState<Record<string, Json>>(() => Object.fromEntries(given.map((f) => [f.id, f.value ?? f.default ?? null])));
  const empty = (v: Json | undefined) => v === null || v === undefined || v === "" || (Array.isArray(v) && !v.length);
  const ready = given.every((f) => !f.required || !empty(values[f.id]));
  return (
    <div className="tc-m-addlist" data-section="offer">
      {form.sections.map((s) => (
        <SectionView
          key={s.id}
          section={{ ...s, fields: (s.fields ?? []).map((f) => ({ ...f, value: values[f.id] ?? null })) }}
          autoFocusField={form.focus ?? undefined}
          onCommit={(f, v, u) => setValues((x) => ({ ...x, [f.id]: u && v !== null && typeof v !== "object" ? { value: v, unit: u } : v }))}
        />
      ))}
      <div className="tc-m-add-foot">
        <AddButton
          disabled={!ready}
          onClick={() => {
            if (!ready) return;
            // phenomenon.add {capability, parts, params: {fuel, Ea, ...}}: the parts beside, the rest its params
            const { parts, ...rest } = Object.fromEntries(Object.entries(values).filter(([, v]) => !empty(v)));
            void ctx.edit(form.method ?? "phenomenon.add", { ...(form.params ?? {}), capability, parts: parts ?? [], params: rest });
            onDone();
          }}
        >
          {t("thought.model.add.confirm")}
        </AddButton>
        <InfoLink onClick={onDone}>{t("thought.model.add.cancel")}</InfoLink>
      </div>
    </div>
  );
}

/** the app's flow, for Run (the card's bottom is not a component; the card body keeps this current) */
const flowNow: { current: ReturnType<typeof useFlow> | null } = { current: null };
/** the study's words for the run screen when it has no sentence: its title, in the window's language */
const titleNow: { current: string | null } = { current: null };

/**
 * Run starts the run (A1): into the runs folder the chip names (service.settings runs_root, run.start),
 * then the run station's live screen, the rail going Model -> Answer. The launch card comes only when
 * something must be decided first: the service refused to start (a folder that cannot be written, no
 * room, a run in the way), and the launch card says why and lets the person choose.
 */
async function run(): Promise<void> {
  const [fl, contract] = await Promise.all([api.call<Flow>("flow.get"), api.call<C4Contract>("model.contract")]);
  const f = flowNow.current;
  const a1 = fl.cards.find((c) => c.id === "A1.sentence");
  try {
    if (!f) throw new Error("no flow");
    const s = (await api.call<{ settings: { runs_root: string } }>("service.settings")).settings;
    const r = await api.call<{ folder: string; status: Status }>("run.start", { root: s.runs_root });
    runStore.reset({ contract, ask: typeof a1?.value === "string" && a1.value ? a1.value : titleNow.current, fold: null });
    runStore.set({ folder: r.folder, status: r.status, fold: null, arrival: null, opened: null });
    runRefusal.set?.(null);
    f.enterPlace(CURSOR.live, { station: "run", detached: false });
  } catch (e) {
    // a scan whose runs would all carry the same inputs: refused, said on the card, no folder made
    const data = e instanceof Refused ? (e.data as { code?: string; text?: Txt } | null) : null;
    if (e instanceof Refused && (e.code === "identical_runs" || data?.code === "identical_runs")) {
      runRefusal.set?.(data?.text ?? e.text);
      return;
    }
    requestRun({ flow: fl, contract });
  }
}

/** "Change": the runs folder chosen (the window's folder dialog), the card read again; a refusal said */
async function chooseFolder(ctx: CardCtx, title: string, root: string, tx: (t: Txt) => string): Promise<string | null> {
  const p = await api.transport.pickFolder(root, title);
  if (!p || p === root) return null;
  try {
    await api.call("service.set_settings", { runs_root: p });
  } catch (e) {
    return e instanceof Refused ? tx(e.text) : e instanceof Error ? e.message : String(e);
  }
  await ctx.edit("thought.card", { card: "model" });
  return null;
}

/** the chip's dialog, opened and closed by the chip (the card's bottom is not a component) */
const folderDialog: { toggle: (() => void) | null } = { toggle: null };

/**
 * The folder chip's dialog, in place under the card's rows: where runs are written (the
 * path), what a run's folder holds, the free space in the long sentence, and "Change".
 */
function FolderDialog({ ctx }: { ctx: CardCtx }) {
  const { t, tx } = useSettings();
  const [open, setOpen] = useState(false);
  const [root, setRoot] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  folderDialog.toggle = () => setOpen((o) => !o);
  useEffect(() => () => void (folderDialog.toggle = null), []);
  const free = ((ctx.card.run ?? null) as { free?: Txt | null } | null)?.free ?? null;
  useEffect(() => {
    if (!open) return;
    void api.call<{ settings: { runs_root: string } }>("service.settings").then(
      (r) => setRoot(r.settings.runs_root),
      () => setRoot(null),
    );
    requestAnimationFrame(() => document.querySelector(".tc-m-folder")?.scrollIntoView({ block: "nearest" }));
  }, [open, free?.text]);
  if (!open) return null;
  return (
    <div className="tc-m-folder" data-section="folder" role="group" aria-label={t("run.d1.detail")}>
      <Divider />
      <FieldLine>
        <FieldBox label={t("run.d1.root")} grow fieldId="folder">
          <span className="tc-m-folder-path">{root ?? "–"}</span>
        </FieldBox>
        <FieldBox label="" fieldId="folder:change">
          <Pill
            plain
            onClick={async () => {
              if (!root) return;
              setRefusal(null);
              const r = await chooseFolder(ctx, t("run.d1.folder"), root, tx);
              if (r) setRefusal(r);
              else void api.call<{ settings: { runs_root: string } }>("service.settings").then((x) => setRoot(x.settings.runs_root));
            }}
          >
            {t("run.d1.change")}
          </Pill>
        </FieldBox>
      </FieldLine>
      {refusal ? (
        <p className="tc-refusal" role="alert">
          {refusal}
        </p>
      ) : null}
      {free ? <InfoLine>{tx(free)}</InfoLine> : null}
      <InfoLine>
        {t("run.d1.layout")}: {t("run.d1.layout.text")}
      </InfoLine>
    </div>
  );
}

/** Enter while it cannot run: to the question that waits, else to what stops it */
function pointAtBlock(ctx: CardCtx) {
  const q = pending(ctx.card)[0];
  if (q) {
    ctx.openRow(q.id);
    return;
  }
  const v = document.querySelector<HTMLElement>(".tc-m-verdict");
  v?.scrollIntoView({ block: "nearest" });
  // its switch when there is one, else the verdict itself (it says why)
  (v?.querySelector<HTMLElement>(".tc-link") ?? v)?.focus();
}

/* ---------------------------------------------------------------- the card */

function Rigor({ ctx }: { ctx: CardCtx }) {
  const { tx } = useSettings();
  const r = (ctx.card.rigor ?? null) as { value: string; text: Txt; choices: { id: string; label: Txt }[] } | null;
  if (!r) return null;
  return (
    <PillMenu
      aria-label={tx(r.text)}
      label={tx(r.text)}
      value={r.value}
      options={r.choices.map((c) => ({ id: c.id, label: tx(c.label) }))}
      onChange={(id) => {
        if (id !== r.value) void ctx.edit("model.rigor", { rigor: id });
      }}
    />
  );
}

registerCard("model", {
  built: true,
  dense: "model",
  bodies: { solver: SolverBody, links: LinksBody, question: QuestionBody },
  rowsOf: (card) => [...pending(card), ...card.rows],
  closed: (row) => {
    if (row.kind !== "solver") return null;
    const r = row as SolverRow;
    // a stand-in is said in its own words, never as the solver itself
    // the line names the real name itself (method: "heat.lumped", engine: "OpenMC"), brighter
    const arg = r.source === "engine" ? "engine" : "method";
    return { summary: r.stand_in ? <Said t={r.stand_in} bold={["formulas"]} mono={false} /> : <Said t={r.line} bold={[arg]} mono={false} /> };
  },
  chevron: () => true,
  // a solver that does not run here is said once, in the verdict and on its node; its row keeps its line
  refusal: (row) => (row.kind === "solver" && row.status === "blocked" ? null : row.refusal),
  rowClass: (row, ctx) => (ctx.lit?.row === row.id ? "tc-m-marked" : undefined),
  aside: (ctx) => <Rigor ctx={ctx} />,
  above: (ctx) => <ModelStrip ctx={ctx} />,
  below: (ctx) => (
    <>
      <Below ctx={ctx} />
      <FolderDialog ctx={ctx} />
    </>
  ),
  addFilter: () => false,
  refusalHere: true,
  bottom: (ctx, { t, tx, locale, flow, example, go }) => {
    const v = verdictOf(ctx.card);
    const runnable = !!v?.can_run && !pending(ctx.card).length;
    const runInfo = (ctx.card.run ?? null) as { folder?: Txt; free?: Txt | null; disk?: { free_bytes: number | null; total_bytes: number | null; drive: string | null } | null } | null;
    const folder = runInfo?.folder ?? null;
    // the free space where runs are written: the launch card's own source (runs.free_disk on the runs
    // root) in its own words and number format ("69,8 GB free of 999 GB on C:"), so the two read as one
    const disk = runInfo?.disk ?? null;
    // the service's own line (017d0bf: the run screen's form, read at call time); the same words from its
    // disk reading while a reply has no line
    // the chip says the short form ("87,8 GB free"); the long sentence is in its dialog
    const free = disk && disk.free_bytes !== null ? t("thought.model.free.short", { free: bytes(disk.free_bytes, locale) }) : runInfo?.free ? tx(runInfo.free) : null;
    return {
      continueLabel: example || flow.opened_as === "example" ? t("model.c4.run_as_is") : t("model.c4.run"),
      canContinue: runnable,
      chip: folder ? (free ? `${tx(folder)} · ${free}` : tx(folder)) : undefined,
      onChip: () => folderDialog.toggle?.(),
      onContinue: () => {
        if (runnable) void run();
      },
      onBlocked: () => pointAtBlock(ctx),
      // a shipped example opens here: Run as it is, or look through it from the start (its System card)
      ...(example || flow.opened_as === "example" ? { aside: t("thought.model.from_start"), onAside: () => go("system") } : {}),
    };
  },
});
