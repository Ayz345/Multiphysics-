/**
 * Card 3, "What do you want to find out?" (PROTOCOL.md "Card 3: question").
 *
 *   sentence   one line of text, always shown: the study's title and the line over the answer. It is
 *              the person's own words, sent as they are (study.set_sentence); nothing reads it.
 *   goal:<id>  one row: closed, its pills (what, where, which value, limit, form), each opening the
 *              open goal at its own field; open, those fields on one line, the limit with its bar
 *              under it, "Remove this goal" at the foot (goal.set, goal.drop)
 *   add        "+ Goal" (goal.add: the new goal comes back open)
 *   study      "Duration and kind": the kinds of study in plain words, what the chosen one does, the
 *              duration; what varies / how many tries / what you have only when the kind asks
 *              (study.set_kind)
 *
 * Under one temperature per part a goal's "which value" offers only "its value"; the others are
 * listed, not chosen, with the service's reason. The limit is always a pill ("No limit" when empty).
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { api } from "../../../api";
import { useFlow } from "../../../app/flow";
import { partsOf } from "../../system/parts";
import type { Json, Txt } from "../../../api/types";
import { useSettings } from "../../../app/settings";
import { appText } from "../../../i18n/text";
import { useQuantityName } from "../../../i18n/quantities";
import { parseNumberWithUnit } from "../../../system/units";
import {
  AddButton,
  AddLine,
  ChoiceGrid,
  Divider,
  Field as FieldBox,
  FieldLine,
  InfoLine,
  InfoLink,
  LimitBar,
  NumberBox,
  Pill,
  PillChecks,
  PillMenu,
  Segmented,
  TextBox,
} from "../../../ui/thought";
import { registerCard, type CardCtx, type RowBodyProps } from "../cards";
import { HELP_LINGER_MS, numText, SectionView, unitLabel } from "../FieldControl";
import { Said } from "../text";
import type { Field, Row, Section } from "../types";

/** the limit's choices in a word each ("None · Below · Above · Criterion") */
const LIMIT_SHORT: Record<string, "thought.limit.short.none" | "thought.limit.short.below" | "thought.limit.short.above" | "thought.limit.short.criterion"> = {
  none: "thought.limit.short.none",
  not_above: "thought.limit.short.below",
  not_below: "thought.limit.short.above",
  catalogue: "thought.limit.short.criterion",
};

/** a goal the service proposed (a new study's): its quiet sentence, until the person changes it */
function Proposed({ t: words }: { t: Txt }) {
  const { tx } = useSettings();
  return (
    <span className="tc-dim tc-proposed" title={tx(words)}>
      {tx(words)}
    </span>
  );
}

interface Goal {
  id: string;
  quantity: string;
  where: string[];
  which: string | null;
  when: string;
  limit: { sense?: string; value?: number } | null;
  forms: string[];
}
const goalOf = (row: Row) => (row.goal ?? null) as unknown as Goal | null;

/**
 * How many "which value" choices each goal had when its form was last read. The closed goal row does
 * not say it, so a goal whose value is "its value" and whose form has not
 * shown other choices draws no which pill (decided 1 Dec: one possible choice is not a choice).
 */
const whichChoices = new Map<string, number>();
const whichIsChoice = (g: Goal) => (!!g.which && g.which !== "none") || (whichChoices.get(g.id) ?? 1) > 1;
const pillOf = (row: Row, id: string) => row.pills.find((p) => p.id === id) ?? null;

/* ---------------------------------------------------------------- the sentence */

/** the question in the person's own words: a line of text, kept as written */
function Sentence({ row, ctx }: RowBodyProps) {
  const { tx } = useSettings();
  const shown = row.line?.text ?? "";
  const [text, setText] = useState(shown);
  const [escaped, setEscaped] = useState(false);
  const [had, setHad] = useState(shown);
  if (had !== shown) {
    setHad(shown);
    setText(shown);
  }
  const send = () => {
    if (text.trim() !== shown.trim()) void ctx.edit("study.set_sentence", { text: text.trim() });
  };
  const optional = (row as { optional?: Txt }).optional;
  return (
    <FieldLine className="tc-sentence">
      <FieldBox label={tx(row.name)} grow fieldId="sentence">
        <TextBox
          value={text}
          onChange={setText}
          trailing={optional ? tx(optional) : undefined}
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              setEscaped(true);
              setText(shown);
            }
            if (e.key === "Enter") {
              // the sentence keeps its Enter: written, not Continue (the box stands outside any open row)
              e.preventDefault();
              send();
            }
          }}
          onFocus={() => setEscaped(false)}
          onBlur={() => (escaped ? setText(shown) : send())}
        />
      </FieldBox>
    </FieldLine>
  );
}

/** "+ Goal": the new goal comes back open */
function AddGoal({ row, ctx }: RowBodyProps) {
  const { tx } = useSettings();
  return (
    <AddLine tight>
      <AddButton onClick={() => void ctx.edit("goal.add", {})}>{tx(row.name)}</AddButton>
    </AddLine>
  );
}

/* ---------------------------------------------------------------- a goal, closed */

/** the closed goal: every element a pill that opens its own field */
function GoalPills({ row }: { row: Row }) {
  const { tx } = useSettings();
  const qn = useQuantityName();
  const g = goalOf(row);
  const args = (row.line?.args ?? {}) as Record<string, Json>;
  if (!g) return <Said t={row.line} mono={false} />;
  const limit = pillOf(row, "limit");
  return (
    <>
      <Pill data-opens="quantity">{qn(g.quantity)}</Pill> <Pill data-opens="where">{g.where.length ? g.where.join(", ") : tx(appText("goal.where.anywhere"))}</Pill>{" "}
      {whichIsChoice(g) ? (
        <>
          <Pill data-opens="which">{tx({ key: String(args.which_key ?? `goal.which.${g.which || "none"}`), text: String(args.which ?? ""), source: "app" })}</Pill>{" "}
        </>
      ) : null}
      <Pill data-opens="limit">{limit ? tx(limit.text) : tx(appText("goal.limit.none"))}</Pill>
    </>
  );
}

function FormPill({ row }: { row: Row }) {
  const { tx } = useSettings();
  const form = pillOf(row, "form");
  return form ? <Pill data-opens="form">{tx(form.text)}</Pill> : null;
}

/* ---------------------------------------------------------------- a goal, open */

function GoalBody({ row, ctx }: RowBodyProps) {
  const { tx, t } = useSettings();
  const qn = useQuantityName();
  const g = goalOf(row);
  const section = row.form?.sections[0] ?? null;
  if (!g || !section) return null;
  const set = (params: Record<string, unknown>) => void ctx.edit("goal.set", { goal: g.id, ...params });
  const field = (id: string) => section.fields?.find((f) => f.id === id) ?? null;
  const q = field("quantity");
  // the quantity's own rule for its suggestions is said as the field's help, while it has focus
  const shown: Section = { ...section, fields: (section.fields ?? []).map((f) => (f.id === "quantity" ? { ...f, help: (f as { suggestion_rule?: Txt }).suggestion_rule ?? f.help } : f)) };
  const form = pillOf(row, "form");

  const render = (f: Field): ReactNode | undefined => {
    switch (f.id) {
      case "quantity": {
        const ids = [...new Set([...(((q as { suggested?: string[] } | null)?.suggested) ?? []), String(f.value ?? "")].filter(Boolean))];
        return (
          <FieldBox label={tx(f.label)} fieldId="quantity">
            <PillMenu selected value={String(f.value ?? "")} options={ids.map((id) => ({ id, label: qn(id) }))} onChange={(v) => set({ quantity: v })} />
          </FieldBox>
        );
      }
      case "where":
        return (
          <FieldBox label={tx(f.label)} fieldId="where">
            <PillChecks
              plain={false}
              values={Array.isArray(f.value) ? (f.value as string[]) : []}
              options={(f.choices ?? []).map((c) => ({ id: c.id, label: tx(c.label) }))}
              empty={tx(((f as { anywhere?: Txt }).anywhere ?? appText("goal.where.anywhere")) as Txt)}
              onChange={(v) => set({ where: v })}
            />
          </FieldBox>
        );
      case "which": {
        const open = (f.choices ?? []).filter((c) => c.available !== false);
        whichChoices.set(g.id, open.length);
        if (open.length <= 1) {
          const only = open[0] ?? (f.choices ?? []).find((c) => c.id === (f.value ?? "none")) ?? null;
          const why = (f.choices ?? []).find((c) => c.available === false)?.why_not ?? null;
          return (
            <FieldBox label={tx(f.label)} fieldId="which">
              <span className="tc-plain-value" title={why ? tx(why) : undefined}>
                {only ? tx(only.label) : ""}
              </span>
            </FieldBox>
          );
        }
        return (
          <FieldBox label={tx(f.label)} fieldId="which">
            <PillMenu
              value={String(f.value ?? "none")}
              options={(f.choices ?? []).map((c) => ({
                id: c.id,
                label: tx(c.label),
                disabled: c.available === false,
                detail: c.available === false ? tx(c.why_not ?? null) : (c as { real?: Txt | null }).real ? tx((c as { real?: Txt }).real!) : undefined,
              }))}
              onChange={(v) => set({ which: v })}
            />
          </FieldBox>
        );
      }
      case "forms":
        return (
          <span data-section="form" style={{ display: "contents" }}>
            <FieldBox label={tx(f.label)} fieldId="forms">
              <PillChecks
                plain={false}
                values={Array.isArray(f.value) ? (f.value as string[]) : []}
                options={(f.choices ?? []).map((c) => {
                  // not here and why (goal.form.no_clock); in a many-run kind, per run (goal.form.per_run)
                  const x = c as typeof c & { per_run?: boolean; note?: Txt | null };
                  return { id: c.id, label: tx(c.label), disabled: c.available === false, detail: c.available === false ? tx(c.why_not ?? null) : x.per_run && x.note ? tx(x.note) : undefined };
                })}
                empty={tx(appText("goal.form.pill.number"))}
                label={form ? tx(form.text) : undefined}
                onChange={(v) => set({ forms: v })}
              />
            </FieldBox>
          </span>
        );
      case "limit":
        return null;
      default:
        return undefined;
    }
  };

  return (
    <>
      <SectionView section={shown} onCommit={(f, v) => set({ [f.id]: v })} render={render} skip={["limit"]} />
      {field("limit") ? <GoalLimit field={field("limit")!} onSet={(limit) => set({ limit })} /> : null}
      {row.can_remove ? (
        <p className="tc-foot">
          <InfoLink onClick={() => void ctx.edit("goal.drop", { goal: g.id })}>{t("thought.remove.goal")}</InfoLink>
        </p>
      ) : null}
    </>
  );
}

/**
 * The goal's limit: none / must stay under / must stay above / a criterion from the catalogue, its
 * value with its unit, and the bar: the failing side in the verdict colour. The bar's ends are drawn
 * around the limit (the card does not carry the parts' range: see the report).
 */
/** the limit field's start (the part's start temperature, 0f01ba1) in the unit the limit is typed in */
function startIn(f: Field, unit: string | null | undefined): number | null {
  const s = (f as Field & { start?: { value: number; unit: string } | null }).start;
  if (!s || typeof s.value !== "number") return null;
  const from = s.unit === "°C" ? "C" : s.unit;
  const to = unit === "°C" ? "C" : unit;
  if (from === to) return s.value;
  const k = from === "C" ? s.value + 273.15 : from === "F" ? ((s.value - 32) * 5) / 9 + 273.15 : s.value;
  return to === "C" ? k - 273.15 : to === "F" ? ((k - 273.15) * 9) / 5 + 32 : to === "K" ? k : null;
}

/** the bar's ends: from the start (or zero) to a little past the limit */
function barRange(limit: number, start: number | null): { min: number; max: number } {
  if (start === null) return { min: limit > 0 ? 0 : limit * 1.8, max: limit > 0 ? limit * 1.8 : 0 };
  const lo = Math.min(start, limit);
  const hi = Math.max(start, limit);
  const span = hi - lo || Math.abs(limit) || 1;
  return { min: lo - span * 0.12, max: hi + span * 0.35 };
}

function GoalLimit({ field: f, onSet }: { field: Field; onSet(limit: Record<string, unknown>): void }) {
  const { tx, t, locale } = useSettings();
  const v = (f.value ?? {}) as { sense?: string; value?: number; unit?: string; against?: string };
  const stated = v.against ? "catalogue" : (v.sense ?? "none");
  // a sense chosen before its value: the box shows at once, the limit is sent with its number
  const [wanted, setWanted] = useState<string | null>(null);
  const [hadStated, setHadStated] = useState(stated);
  if (hadStated !== stated) {
    setHadStated(stated);
    setWanted(null);
  }
  const sense = wanted ?? stated;
  const units = f.units?.length ? f.units : ["K", "°C"];
  // the limit's own unit, else °C where offered (a temperature reads in °C first, as everywhere in the app)
  const unit = v.unit === "C" ? "°C" : (v.unit ?? (units.includes("°C") ? "°C" : units[0]));
  const shown = numText(v.value, locale);
  const [text, setText] = useState(shown);
  const [had, setHad] = useState(shown);
  const [escaped, setEscaped] = useState(false);
  const [focused, setFocused] = useState(false);
  const leave = useRef<number | null>(null);
  useEffect(() => () => window.clearTimeout(leave.current ?? undefined), []);
  if (had !== shown) {
    setHad(shown);
    setText(shown);
  }
  const choices = f.choices ?? [];
  const criteria = (choices.find((c) => c.id === "catalogue") as { criteria?: { id: string; label: Txt; describe?: Txt }[] } | undefined)?.criteria ?? [];
  const send = (s = sense, typed = text) => {
    if (s === "none") return onSet({ sense: "none" });
    if (s === "catalogue") return;
    const p = parseNumberWithUnit(typed, units.map((u) => unitLabel(u)));
    if (p.value === null) return;
    const u = p.unit ? (p.unit === "°C" ? "C" : p.unit) : unit === "°C" ? "C" : unit;
    onSet({ sense: s, value: p.value, unit: u });
  };
  const n = parseNumberWithUnit(text, []).value;
  return (
    <div
      data-section="limit"
      onFocus={() => {
        window.clearTimeout(leave.current ?? undefined);
        leave.current = window.setTimeout(() => setFocused(true), HELP_LINGER_MS);
      }}
      onBlur={(e) => {
        if (e.currentTarget.contains(e.relatedTarget as Node)) return;
        leave.current = window.setTimeout(() => setFocused(false), HELP_LINGER_MS);
      }}
    >
      <FieldLine>
        <FieldBox label={tx(f.label)} fieldId="limit">
          <Segmented
            // short words, so the value box stays on the line (A8); the service's own sentence on hover
            options={choices
              .filter((c) => c.id !== "catalogue" || criteria.length)
              .map((c) => ({ id: c.id, label: LIMIT_SHORT[c.id] ? t(LIMIT_SHORT[c.id]) : tx(c.label) }))}
            value={sense}
            onChange={(s) => {
              if (s === "catalogue") return onSet({ against: criteria[0]?.id });
              if (s === "none") return send(s);
              if (parseNumberWithUnit(text, []).value === null) setWanted(s);
              else send(s);
            }}
          />
        </FieldBox>
        {sense === "not_above" || sense === "not_below" ? (
          <FieldBox label={t("thought.goal.value")}>
            <NumberBox
              value={text}
              autoFocus={wanted !== null}
              unit={unitLabel(unit)}
              units={units.map((u) => unitLabel(u))}
              onText={setText}
              onKeyDown={(e) => {
                if (e.key === "Escape") setEscaped(true);
                if (e.key === "Enter") send();
              }}
              onFocus={() => setEscaped(false)}
              onBlur={() => (escaped ? setText(shown) : text !== shown ? send() : undefined)}
            />
          </FieldBox>
        ) : null}
        {sense === "catalogue" ? (
          <FieldBox label={t("thought.goal.criterion")}>
            <PillMenu selected value={v.against ?? null} options={criteria.map((c) => ({ id: c.id, label: tx(c.label), detail: c.describe ? tx(c.describe) : undefined }))} onChange={(id) => onSet({ against: id })} />
          </FieldBox>
        ) : null}
      </FieldLine>
      {(sense === "not_above" || sense === "not_below") && n !== null ? (
        <LimitBar
          {...barRange(n, startIn(f, unit))}
          start={startIn(f, unit)}
          startLabel={startIn(f, unit) !== null ? `${numText(+startIn(f, unit)!.toPrecision(4), locale)} ${unitLabel(unit)}` : undefined}
          limit={n}
          sense={sense === "not_above" ? "upper" : "lower"}
          limitLabel={`${numText(n, locale)} ${unitLabel(unit)}`}
          label={`${tx(f.label)}: ${numText(n, locale)} ${unitLabel(unit)}`}
        />
      ) : null}
      {focused && f.help ? <p className="tc-help">{tx(f.help)}</p> : null}
    </div>
  );
}

/* ---------------------------------------------------------------- duration and kind */

interface StudyType {
  id: string;
  plain: Txt;
  real: Txt | string;
  says: Txt;
  chosen: boolean;
  implemented: boolean;
  asks: string[];
}

function StudyBody({ row, ctx }: RowBodyProps) {
  const { tx, t } = useSettings();
  // the study's parts (a measurement is about some of them), a repeated part's copies under its name
  const partNames = partsOf(useFlow().scene as never).map((p) => p.name);
  const sections = row.form?.sections ?? [];
  const kind = sections.find((s) => s.id === "kind") ?? null;
  const set = (params: Record<string, unknown>, section: string) => void ctx.edit("study.set_kind", params, { open: { row: row.id, section } });
  const types = ((kind?.families as { types: StudyType[] }[] | undefined) ?? []).flatMap((f) => f.types);
  const chosen = types.find((x) => x.chosen) ?? null;
  return (
    <>
      {kind ? (
        <div data-section="kind">
          <FieldLine>
            <FieldBox label={tx(kind.label ?? null) || t("thought.study.type")} full fieldId="kind">
              <ChoiceGrid items={types.filter((x) => x.implemented).map((x) => ({ id: x.id, label: tx(x.plain) }))} value={chosen?.id ?? null} onChange={(id) => set({ type: id }, "kind")} />
            </FieldBox>
          </FieldLine>
          {chosen ? (
            <InfoLine>
              {tx(chosen.says)} <span className="tc-dim">({typeof chosen.real === "string" ? chosen.real : tx(chosen.real)})</span>
            </InfoLine>
          ) : null}
        </div>
      ) : null}
      {sections
        .filter((s) => s.id !== "kind")
        .map((s) =>
          s.id === "vary" ? (
            <span key={s.id} style={{ display: "contents" }}>
              <Divider />
              <Vary section={s} onSet={(vary) => set({ vary }, "vary")} />
            </span>
          ) : s.id === "have" ? (
            <span key={s.id} style={{ display: "contents" }}>
              <Divider />
              <Have section={s} goals={ctx.card.rows.map(goalOf).filter((g): g is Goal => !!g)} parts={partNames} onSet={(have) => set({ have }, "have")} />
            </span>
          ) : (
            <SectionView key={s.id} section={s} onCommit={(f, v) => set({ [f.id === "duration" ? "duration" : f.id]: v }, s.id)} />
          ),
        )}
    </>
  );
}

/* ---------------------------------------------------------------- what you have: a file */

interface HaveEntry {
  kind: string;
  quantity: string;
  where: string[];
  path: string;
  note: string;
}
interface HavePreview {
  ok: boolean;
  refusal?: Txt;
  points?: number;
  t?: number[];
  v?: (number | null)[];
  final?: Record<string, unknown>;
  signals?: string[];
}

/**
 * A kind that needs a measurement or a baseline (B6): its file. The path in a box with "Choose a file"
 * (the window's own dialog), what the core itself would read from it said back in one line
 * (have.preview), a refusal in the service's sentence. Written with study.set_kind {have: [entry]}, the
 * entry about the first goal's quantity and parts (as B6 did).
 */
function Have({ section, goals, parts, onSet }: { section: Section; goals: Goal[]; parts: string[]; onSet(have: HaveEntry[]): void }) {
  const { t, tx, locale } = useSettings();
  const qn = useQuantityName();
  const f = section.fields?.find((x) => x.id === "have") ?? null;
  const kind = (f as (Field & { kind_id?: string }) | null)?.kind_id ?? "measurement";
  const list = Array.isArray(f?.value) ? (f!.value as unknown as HaveEntry[]) : [];
  const own = list.find((h) => h.kind === kind) ?? null;
  const [path, setPath] = useState(own?.path ?? "");
  const [seen, setSeen] = useState<{ path: string; data: HavePreview | null } | null>(null);
  useEffect(() => setPath(own?.path ?? ""), [own?.path]);
  // what the core reads from the file: asked a moment after the path stops changing
  useEffect(() => {
    const q = path.trim();
    if (!q) return setSeen(null);
    let live = true;
    const id = window.setTimeout(() => {
      setSeen({ path: q, data: null });
      api.call<HavePreview>("have.preview", { path: q, kind, max_points: 200 }).then(
        (r) => live && setSeen({ path: q, data: r }),
        (e) => live && setSeen({ path: q, data: { ok: false, refusal: { key: null, text: e instanceof Error ? e.message : String(e), source: "app" } } }),
      );
    }, 400);
    return () => {
      live = false;
      window.clearTimeout(id);
    };
  }, [path, kind]);
  // what the core read is the point of the file: brought into view inside the card
  const here = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (seen?.data) window.setTimeout(() => here.current?.lastElementChild?.scrollIntoView({ block: "nearest", behavior: "smooth" }), 30);
  }, [seen]);
  // what the file is about: the quantity, the parts and a note (B6's); the first goal's until said
  const g = goals[0];
  const about = { quantity: own?.quantity || g?.quantity || "temperature", where: own?.where?.length ? own.where : (g?.where ?? []), note: own?.note ?? "" };
  const [note, setNote] = useState(about.note);
  useEffect(() => setNote(own?.note ?? ""), [own?.note]);
  const write = (p: string, change: Partial<HaveEntry> = {}) => {
    const q = p.trim();
    const entry: HaveEntry = { kind, quantity: about.quantity, where: about.where, path: q, note: about.note, ...change };
    if (q === (own?.path ?? "") && !Object.keys(change).length) return;
    if (!q && own) return onSet(list.filter((h) => h.kind !== kind));
    if (!q) return;
    onSet([...list.filter((h) => h.kind !== kind), entry]);
  };
  const quantities = [...new Set([about.quantity, ...goals.map((x) => x.quantity)].filter(Boolean))];
  const choose = async () => {
    const p = await api.transport.pickOpen({
      title: t(kind === "baseline" ? "thought.have.pick.baseline" : "thought.have.pick.measurement"),
      name: t(kind === "baseline" ? "thought.have.files.baseline" : "thought.have.files.measurement"),
      extensions: kind === "baseline" ? ["json"] : ["csv", "txt", "dat", "json"],
    });
    if (p) {
      setPath(p);
      write(p);
    }
  };
  const d = seen?.data ?? null;
  const said = (() => {
    if (!seen) return null;
    if (!d) return <InfoLine>{t("question.b6.preview.reading")}</InfoLine>;
    if (!d.ok)
      return (
        <p className="tc-refusal" role="alert">
          {d.refusal ? tx(d.refusal) : ""}
        </p>
      );
    if (d.t && d.v) {
      const vs = d.v.filter((x): x is number => typeof x === "number");
      const line = [
        t("question.b6.preview.points", { n: d.points ?? d.t.length, t0: numText(Math.min(...d.t), locale), t1: numText(Math.max(...d.t), locale) }),
        vs.length ? t("thought.have.values", { v0: numText(+Math.min(...vs).toPrecision(5), locale), v1: numText(+Math.max(...vs).toPrecision(5), locale) }) : null,
      ].filter(Boolean);
      return (
        <InfoLine>
          {t("question.b6.preview.title")}: {line.join(", ")}
        </InfoLine>
      );
    }
    const names = d.signals ?? Object.keys(d.final ?? {});
    return (
      <InfoLine>
        {t("question.b6.preview.title")}: {t("question.b6.preview.signals", { n: names.length })}
        {names.length ? ` (${names.slice(0, 4).join(", ")}${names.length > 4 ? " …" : ""})` : ""}
      </InfoLine>
    );
  })();
  return (
    <div data-section="have" ref={here}>
      <FieldLine>
        <FieldBox label={tx(f?.label ?? section.label ?? null)} grow fieldId="have">
          <TextBox
            value={path}
            placeholder={t("question.b6.file_hint")}
            label={t("thought.have.path")}
            onChange={setPath}
            onBlur={() => write(path)}
            onKeyDown={(e) => {
              if (e.key === "Enter") write(path);
            }}
          />
        </FieldBox>
        <FieldBox label="" fieldId="have:choose">
          <Pill plain onClick={() => void choose()}>
            {t("thought.have.choose")}
          </Pill>
        </FieldBox>
      </FieldLine>
      {said}
      {own?.path ? (
        <FieldLine>
          <FieldBox label={t("question.b6.of_what")} fieldId="have:quantity">
            <PillMenu
              aria-label={t("question.b6.of_what")}
              label={qn(about.quantity, "start")}
              value={about.quantity}
              options={quantities.map((id) => ({ id, label: qn(id, "start") }))}
              onChange={(id) => write(path, { quantity: id })}
            />
          </FieldBox>
          {parts.length ? (
            <FieldBox label={t("question.b6.where")} fieldId="have:where">
              <PillChecks aria-label={t("question.b6.where")} values={about.where} options={parts.map((id) => ({ id, label: id }))} empty={t("thought.have.where.all")} onChange={(where) => write(path, { where })} />
            </FieldBox>
          ) : null}
          <FieldBox label={t("question.b6.note")} grow fieldId="have:note">
            <TextBox value={note} onChange={setNote} onBlur={() => note !== about.note && write(path, { note })} onKeyDown={(e) => e.key === "Enter" && note !== about.note && write(path, { note })} />
          </FieldBox>
        </FieldLine>
      ) : null}
    </div>
  );
}

interface VaryTarget {
  id: string;
  effect: string | null;
  target: string | null;
  words: Txt;
  unit: string | null;
  available: boolean;
  why_not: Txt | null;
}

/** what varies: the input (in effect words), its low and high ends and the number of steps */
function Vary({ section, onSet }: { section: Section; onSet(vary: Record<string, unknown>[]): void }) {
  const { tx, t, locale } = useSettings();
  const f = section.fields?.[0] ?? null;
  const entry = ((Array.isArray(f?.value) ? f!.value[0] : null) ?? null) as { effect?: string; target?: string; low?: number; high?: number; steps?: number } | null;
  const targets = ((f as { targets?: VaryTarget[] } | null)?.targets ?? []).filter((x, i, all) => all.findIndex((y) => y.id === x.id) === i);
  const [pick, setPick] = useState<string | null>(entry?.effect ?? entry?.target ?? targets.find((x) => x.available)?.id ?? null);
  const tg = targets.find((x) => x.id === pick) ?? null;
  const [lo, setLo] = useState(numText(entry?.low, locale));
  const [hi, setHi] = useState(numText(entry?.high, locale));
  const [steps, setSteps] = useState(numText(entry?.steps, locale));
  const send = (id = pick) => {
    const target = targets.find((x) => x.id === id);
    const a = parseNumberWithUnit(lo, []).value;
    const b = parseNumberWithUnit(hi, []).value;
    const n = parseNumberWithUnit(steps, []).value;
    if (!target || a === null || b === null || n === null) return;
    const where = target.effect ? { effect: target.id } : { target: target.target };
    onSet([{ ...where, kind: "range", low: { value: a, unit: target.unit }, high: { value: b, unit: target.unit }, steps: Math.round(n) }]);
  };
  const enter = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") send();
  };
  const unit = unitLabel(tg?.unit);
  return (
    <div data-section="vary">
      <FieldLine>
        <FieldBox label={tx(f?.label ?? section.label ?? null)} grow fieldId="vary">
          <PillMenu
            selected
            value={pick}
            options={targets.map((x) => ({ id: x.id, label: tx(x.words), disabled: !x.available, detail: x.available ? undefined : tx(x.why_not ?? null) }))}
            onChange={(id) => {
              setPick(id);
              send(id);
            }}
          />
        </FieldBox>
        <FieldBox label={t("thought.vary.low")}>
          <NumberBox value={lo} unit={unit} onText={setLo} onKeyDown={enter} onBlur={() => send()} />
        </FieldBox>
        <FieldBox label={t("thought.vary.high")}>
          <NumberBox value={hi} unit={unit} onText={setHi} onKeyDown={enter} onBlur={() => send()} />
        </FieldBox>
        <FieldBox label={t("thought.vary.steps")}>
          <NumberBox value={steps} short onText={setSteps} onKeyDown={enter} onBlur={() => send()} />
        </FieldBox>
      </FieldLine>
      {(section.info ?? []).map((x, i) => (
        <InfoLine key={i}>
          <Said t={x} />
        </InfoLine>
      ))}
    </div>
  );
}

registerCard("question", {
  built: true,
  bodies: { goal: GoalBody, study: StudyBody },
  inline: { sentence: Sentence, add: AddGoal },
  closed: (row) =>
    row.kind === "goal" && row.goal
      ? {
          summary: (row as Row & { proposed?: Txt | null }).proposed ? (
            <>
              <GoalPills row={row} /> <Proposed t={(row as Row & { proposed: Txt }).proposed} />
            </>
          ) : (
            <GoalPills row={row} />
          ),
          trailing: <FormPill row={row} />,
        }
      : row.kind === "study"
        ? { trailing: null }
        : null,
  chevron: () => true,
  dividerBefore: (row) => row.kind === "study",
});

export type { CardCtx };
