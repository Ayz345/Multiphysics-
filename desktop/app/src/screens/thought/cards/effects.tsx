/**
 * Card 2, "What happens to it?" (PROTOCOL.md "Card 2: effects"). The card opens on the service's assumption sentences; each effect
 * is one row answering three questions:
 *
 *   how much     the amount section's numbers (one field: the section's own label, "How much")
 *   where        a pill naming the part or the face; opened in place: the whole part or one face, the
 *                part(s), the part's faces as a list (each with the service's availability and reason),
 *                the service's sentence about what a face condition requires
 *   how in time  a pill naming the shape; opened in place: the shapes as a segment ("more shapes" for
 *                the rest), the shape's numbers, the service's curve (MiniCurve; never computed here)
 *                and its totals sentence. Typing a number asks effect.set with dry_run for the curve;
 *                Enter or leaving the box writes it. A kind with no time shapes says so instead.
 *
 * Closed, a row reads its name, the service's line and the two pills; a pill opens the row at its
 * section (the frame's `open: {row, section}`). A refused edit is said on its row by the frame; a row
 * that waits says what for (status needs). The open row's chosen face is outlined on the stage
 * (BodyStyle.face), as is a face under the pointer or the arrows in the list, so the stage confirms
 * which side "right" is.
 *
 * Edits: effect.add {kind}, effect.set {effect, amounts? | where? | time?, dry_run?}, effect.remove
 * {effect}. Numbers are the person's own; every sentence is the service's (tx / <Said>), but for the
 * card's three words (i18n thoughtEffects.ts).
 */
import { Fragment, useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import type { Json, Txt } from "../../../api/types";
import { useSettings } from "../../../app/settings";
import { useStageLayer } from "../../../stage/layers";
import { parseNumberWithUnit } from "../../../system/units";
import { AddLine, ChoiceGrid, Divider, Field as FieldBox, FieldLine, InfoLine, InfoLink, MiniCurve, NumberBox, Pill, PillChecks, PillMenu, Segmented, type CurvePoint } from "../../../ui/thought";
import { registerCard, type CardCtx, type RowBodyProps } from "../cards";
import { thought } from "../client";
import { FieldControl, numText, unitLabel } from "../FieldControl";
import { unitText } from "../../../i18n/text";
import { Said } from "../text";
import type { AddEntry, Combined as CombinedEntry, Curve, Field, Row, Section } from "../types";
import "./effects.css";
import "./effects.mock";

/* ---------------------------------------------------------------- the service's shapes, as they come */

/** fields the schema leaves open, seen in the fixtures and the live service */
type FxField = Field & {
  /** the catalogue's typical values: {label (core), value} in the field's unit */
  typical?: { label: Txt; value: number }[];
  /** the section that can stand in for this field (h: the channel) */
  or_section?: string;
  /** the parts field: "Every part" */
  every?: Txt;
  minimum_exclusive?: boolean;
};
interface FaceItem {
  id: string;
  label: Txt;
  area_m2?: number;
  available?: boolean;
  why_not?: Txt | null;
  chosen?: boolean;
}
interface ShapeChoice {
  id: string;
  label: Txt;
  chosen?: boolean;
  more?: boolean;
}
interface Totals {
  line?: Txt;
}
type TimeValue = { shape: string; [k: string]: Json };
type Where = { parts: string[] } | { part: string; face: string } | { choose: true };

const asList = <T,>(x: unknown): T[] => (Array.isArray(x) ? (x as T[]) : []);
const effectIdOf = (row: Row) => row.effect?.id ?? row.id.replace(/^effect:/, "");
const sectionOf = (row: Row, id: string): Section | null => row.form?.sections.find((s) => s.id === id) ?? null;
const fieldsOf = (s: Section | null) => (s?.fields ?? []) as FxField[];

/** a value as the field holds it: a plain number, or {value, unit} */
const valueOf = (v: Json): number | null => {
  if (typeof v === "number") return v;
  if (v && typeof v === "object" && !Array.isArray(v) && typeof (v as { value?: Json }).value === "number") return (v as { value: number }).value;
  return null;
};

const TIME_UNIT_S: Record<string, number> = {
  s: 1,
  min: 60,
  h: 3600,
  day: 86400,
  year: 31557600,
};

/* ---------------------------------------------------------------- the open row */

type Place = "where" | "time" | null;

function EffectBody({ row, ctx }: RowBodyProps) {
  const ro = sectionOf(row, "read_only");
  if (ro || row.editable === false) return <ReadOnlyEffect row={row} section={ro} />;
  return <EditableEffect row={row} ctx={ctx} />;
}

/** an effect the card says and does not change (effects.read_only): the service's words only */
function ReadOnlyEffect({ row, section }: { row: Row; section: Section | null }) {
  const lines = section?.info?.length ? section.info : row.line ? [row.line] : [];
  return (
    <div data-section="read_only">
      {lines.map((x, k) => (
        <InfoLine key={k}>
          <Said t={x} />
        </InfoLine>
      ))}
    </div>
  );
}

/** the trailing words of an effect a solver gives: where it is changed */
function FromModel() {
  const { t } = useSettings();
  return <Pill plain>{t("thought.effects.on_model")}</Pill>;
}

function EditableEffect({ row, ctx }: RowBodyProps) {
  const { tx, t } = useSettings();
  const say = tx;
  const effect = effectIdOf(row);
  const amount = sectionOf(row, "amount");
  const where = sectionOf(row, "where");
  const time = sectionOf(row, "time");
  const channel = sectionOf(row, "channel");
  const asked = ctx.open?.row === row.id ? ctx.open.section : null;
  const [place, setPlace] = useState<Place>(asked === "where" || asked === "time" ? asked : null);
  const set = (params: Record<string, unknown>) => ctx.edit("effect.set", { effect, ...params });

  // the face the stage outlines: one under the pointer or the arrows in the list, else the chosen one
  const [lookFace, setLookFace] = useState<{
    part: string;
    face: string;
  } | null>(null);
  const L = useStageLayer("thought-effects");
  const face = lookFace ?? row.highlight?.face ?? null;
  const faceKey = face ? `${face.part}|${face.face}` : "";
  useEffect(() => {
    L.style(face ? { [face.part]: { face: face.face } } : null);
  }, [faceKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const pill = (id: string) => row.pills.find((p) => p.id === id) ?? null;
  const wherePill = pill("where");
  const timePill = pill("time");
  const toggle = (p: Exclude<Place, null>) => setPlace((x) => (x === p ? null : p));

  // the amounts: one field takes the section's label ("How much"), several their own
  const fields = fieldsOf(amount);
  // the line of the mockup: the amounts the effect cannot do without, then where and when; the rest
  // (an optional film coefficient, the catalogue's assumed specific heat) on the line under it
  const own = fields.filter((f) => f.required && !f.assumed);
  const rest = fields.filter((f) => !own.includes(f));
  const one = fields.length === 1 && amount?.label ? { ...fields[0], label: amount.label } : null;
  const commitAmount = (f: Field, v: Json, unit?: string | null) => {
    const n = valueOf(v);
    if (n === null) return;
    void set({ amounts: { [f.id]: { value: n, unit: unit ?? f.unit } } });
  };
  const parts = (() => {
    const w = row.effect?.where as Where | undefined;
    return w && "parts" in w ? w.parts : w && "part" in w ? [w.part] : [];
  })();
  const amountInfo = (amount?.info ?? []).filter((x) => !(x.key === "effect.amount.per_part" && parts.length < 2));
  // the film coefficient can be stood in for by the channel (S2): h is optional, so it is among the rest
  const orField = fields.find((f) => f.or_section) ?? null;
  const orSection = orField?.or_section ?? null;
  const channelHasValue = fieldsOf(channel).some((f) => valueOf(f.value) !== null);
  // open while the cooling still waits for one of the two (no h, or a channel begun), folded once h is said
  const [showChannel, setShowChannel] = useState(channelHasValue || !orField || valueOf(orField.value) === null);

  const pillField = (id: "where" | "time", sec: Section | null) => {
    const p = id === "where" ? wherePill : timePill;
    if (!p) return null;
    // a kind with no time shapes has no time pill (its info line says it stays the same); the where
    // pill gives way to its section while that is open (the parts are said once, in the section)
    if (id === "time" && !sec) return null;
    if (id === "where" && place === "where" && sec) return null;
    const label = sec?.label ? tx(sec.label) : "";
    const opens = !!p.opens;
    return (
      <FieldBox key={id} label={label} fieldId={`pill:${id}`}>
        <Pill selected={place === id || p.tone === "chosen"} muted={p.tone === "muted"} plain={!opens} aria-expanded={opens ? place === id : undefined} onClick={() => toggle(id)}>
          {say(p.text)}
        </Pill>
      </FieldBox>
    );
  };

  return (
    <>
      {/* how much, where, how in time: one line */}
      <FocusHelp sectionId="amount" fields={fields} onTypical={(f, v) => void set({ amounts: { [f.id]: { value: v, unit: f.unit } } })}>
        <FieldLine>
          {(one ? [one] : own).map((f) => (
            <FieldControl key={f.id} field={f} onCommit={(v, u) => commitAmount(f, v, u)} autoFocus={false} />
          ))}
          {pillField("where", where)}
          {pillField("time", time)}
        </FieldLine>
        {!one && rest.length ? (
          <FieldLine>
            {rest.map((f) => (
              <FieldControl key={f.id} field={f} onCommit={(v, u) => commitAmount(f, v, u)} />
            ))}
          </FieldLine>
        ) : null}
      </FocusHelp>
      {amountInfo.map((x, k) => (
        <InfoLine key={k}>
          <Said t={x} />
        </InfoLine>
      ))}
      {channel ? (
        <div data-section="channel">
          <InfoLine>
            <InfoLink onClick={() => setShowChannel((s) => !s)}>{channel.label ? tx(channel.label) : orSection}</InfoLink>
          </InfoLine>
          {showChannel ? (
            <FocusHelp fields={fieldsOf(channel)}>
              <FieldLine style={{ marginTop: 10 }}>
                {fieldsOf(channel).map((f) => (
                  <FieldControl key={f.id} field={f} onCommit={(v, u) => commitAmount(f, v, u)} />
                ))}
              </FieldLine>
            </FocusHelp>
          ) : null}
        </div>
      ) : null}

      {/* the question opened in place */}
      {place === "where" && where ? (
        <>
          <Divider />
          <WhereSection row={row} section={where} set={set} onLook={setLookFace} />
        </>
      ) : null}
      {place === "time" ? (
        <>
          <Divider />
          <TimeSection row={row} section={time} ctx={ctx} effect={effect} />
        </>
      ) : null}

      {row.can_remove ? (
        <div className="fx-foot">
          <button
            type="button"
            className="fx-remove"
            onClick={() => {
              const next = ctx.card.rows.filter((r) => r.kind === "effect" && r.id !== row.id);
              // the open row goes with the removal: the service answers with none open
              void ctx
                .edit("effect.remove", { effect })
                .then(() => {
                  // focus goes on: the next row, else the first kind on the add line
                  requestAnimationFrame(() => {
                    const to = next[0] ? document.querySelector<HTMLElement>(`[data-tc-head="${CSS.escape(next[0].id)}"]`) : document.querySelector<HTMLElement>(".tc-card .tc-add .tc-plus");
                    to?.focus();
                  });
                });
            }}
          >
            {t("thought.effects.remove")}
          </button>
        </div>
      ) : null}
    </>
  );
}

/**
 * Run `fn` now, or, while a pointer button is down, once it is up and its click has landed: a help
 * line that goes away on blur must not move what the pointer is pressing (the click would miss).
 */
let pointerDown = false;
if (typeof window !== "undefined") {
  window.addEventListener("pointerdown", () => (pointerDown = true), true);
  window.addEventListener("pointerup", () => setTimeout(() => (pointerDown = false), 0), true);
}
function afterPointer(fn: () => void) {
  if (!pointerDown) return fn();
  const done = () => {
    window.removeEventListener("click", done, true);
    setTimeout(fn, 0);
  };
  window.addEventListener("click", done, true);
  setTimeout(done, 600); // a press with no click (a drag): it goes anyway
}

/**
 * A line of fields and, under it while one of them has focus, that field's help, the catalogue's
 * hint and its typical values (each one a link that writes it).
 */
function FocusHelp({
  sectionId,
  fields,
  onTypical,
  also,
  children,
}: {
  sectionId?: string;
  fields: FxField[];
  onTypical?(f: FxField, v: number): void;
  /** the section's own help, said while any of its fields has focus */ also?: Txt[];
  children: ReactNode;
}) {
  const { tx } = useSettings();
  const [focused, setFocused] = useState<string | null>(null);
  const root = useRef<HTMLDivElement>(null);
  // a field focused as the line mounts (the new row opened on its amount) gives no onFocus: React holds
  // events back while it commits. Its help is said all the same.
  useEffect(() => {
    const a = document.activeElement as HTMLElement | null;
    if (root.current && a && root.current.contains(a)) setFocused(a.closest<HTMLElement>("[data-field]")?.dataset.field ?? null);
  }, []);
  const f = fields.find((x) => x.id === focused) ?? null;
  const typical = f?.typical ?? [];
  // the catalogue's hints are said all the time ("A few tens for air, ..."); a field's help joins while it has focus (S2)
  const hints = fields.filter((x) => x.hint).map((x) => tx(x.hint));
  const words = [...(f ? [f.help ? tx(f.help) : null, ...(also ?? []).map((x) => tx(x))] : []), ...hints].filter(Boolean).join(" ");
  return (
    <div
      ref={root}
      data-section={sectionId}
      onFocus={(e) => {
        const el = e.target as HTMLElement;
        if (el.closest(".tc-help")) return; // a typical value's link keeps the help open
        // after the press: the help line going away re-centres the card, and a pill that moved under the
        // pointer between press and release would never get its click
        const id = el.closest<HTMLElement>("[data-field]")?.dataset.field ?? null;
        afterPointer(() => setFocused(id));
      }}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node)) afterPointer(() => setFocused(null));
      }}
    >
      {children}
      {words || (f && typical.length) ? (
        <p className="tc-help">
          {words}
          {f && typical.length && onTypical
            ? typical.map((x, k) => (
                <Fragment key={k}>
                  {words || k ? " · " : ""}
                  <InfoLink onClick={() => onTypical(f, x.value)}>{tx(x.label)}</InfoLink>
                </Fragment>
              ))
            : null}
        </p>
      ) : null}
    </div>
  );
}

/**
 * The frame focuses the first control of the section a pill opened; in a radio group that is the
 * first item, not the chosen one: focus moves to the chosen item (once, when the section appears).
 */
function useChosenFocus() {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const a = document.activeElement as HTMLElement | null;
    if (!a || !box.current?.contains(a) || a.getAttribute("role") !== "radio" || a.getAttribute("aria-checked") === "true") return;
    a.closest('[role="radiogroup"]')?.querySelector<HTMLElement>('[role="radio"][aria-checked="true"]')?.focus();
  }, []);
  return box;
}

/* ---------------------------------------------------------------- where */

function WhereSection({ row, section, set, onLook }: { row: Row; section: Section; set(p: Record<string, unknown>): Promise<unknown>; onLook(f: { part: string; face: string } | null): void }) {
  const { tx, t } = useSettings();
  const say = tx;
  const choices = asList<ShapeChoice>(section.choices);
  const chosen = choices.find((c) => c.chosen)?.id ?? "whole";
  const [mode, setMode] = useState<string>(chosen);
  useEffect(() => setMode(chosen), [chosen]);
  const partsField = fieldsOf(section).find((f) => f.kind === "parts") ?? null;
  const named = Array.isArray(partsField?.value) ? (partsField!.value as string[]) : [];
  const options = (partsField?.choices ?? []).map((c) => ({
    id: c.id,
    label: tx(c.label),
  }));
  const faces = asList<FaceItem>(section.faces);
  const w = row.effect?.where as Where | undefined;
  const facePart = w && "part" in w ? w.part : named.length === 1 ? named[0] : null;
  const chosenFace = w && "face" in w ? w.face : (faces.find((f) => f.chosen)?.id ?? null);
  // the face the person is on in the list (also one that cannot be chosen: its reason is said)
  const [pick, setPick] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  useEffect(() => setPick(null), [chosenFace, facePart]);
  const on = pick ?? chosenFace;
  const about = faces.find((f) => f.id === (hover ?? on)) ?? null;
  const whyId = useId();
  const look = (id: string | null) => onLook(id && facePart ? { part: facePart, face: id } : null);
  const box = useChosenFocus();
  useEffect(() => () => onLook(null), []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div data-section="where" ref={box}>
      <FieldLine>
        {choices.length > 1 ? (
          <span className="fx-bare" data-field="where_mode">
            <Segmented
              label={section.label ? tx(section.label) : undefined}
              options={choices.map((c) => ({ id: c.id, label: tx(c.label) }))}
              value={mode}
              onChange={(m) => {
                setMode(m);
                // back to the whole part: the part the face was on
                if (m === "whole" && w && "face" in w) void set({ where: { parts: [w.part] } });
              }}
            />
          </span>
        ) : null}
        {mode === "face" ? (
          <span className="fx-bare" data-field="part">
            <PillMenu
              aria-label={partsField ? tx(partsField.label) : undefined}
              value={facePart}
              label={facePart ? undefined : t("thought.parts.none")}
              options={options}
              onChange={(p) => void set({ where: { parts: [p] } })}
            />
          </span>
        ) : partsField ? (
          <span className="fx-bare" data-field="parts">
            <PillChecks aria-label={tx(partsField.label)} values={named} options={options} empty={t("thought.parts.none")} onChange={(v) => v.length && void set({ where: { parts: v } })} />
          </span>
        ) : null}
        {mode !== "face" && partsField?.every && options.length > 1 && named.length < options.length ? (
          <span className="fx-bare">
            <Pill plain onClick={() => void set({ where: { parts: options.map((o) => o.id) } })}>
              {tx(partsField.every)}
            </Pill>
          </span>
        ) : null}
      </FieldLine>
      {mode === "face" && faces.length ? (
        <div
          onPointerOver={(e) => {
            const id = (e.target as HTMLElement).closest(".tc-grid-item")?.querySelector<HTMLElement>("[data-face]")?.dataset.face ?? null;
            if (id !== hover) {
              setHover(id);
              look(id ?? on);
            }
          }}
          onPointerLeave={() => {
            setHover(null);
            look(null);
          }}
          onFocus={(e) => {
            const id = (e.target as HTMLElement).querySelector<HTMLElement>("[data-face]")?.dataset.face ?? null;
            if (id) look(id);
          }}
          onBlur={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget as Node)) look(null);
          }}
        >
          <ChoiceGrid
            label={section.label ? tx(section.label) : undefined}
            items={faces.map((f) => ({
              id: f.id,
              label: (
                <span data-face={f.id} className={`fx-face ${f.available === false ? "fx-face-off" : ""}`} aria-describedby={f.available === false ? whyId : undefined}>
                  {tx(f.label)}
                </span>
              ),
            }))}
            value={on}
            onChange={(id) => {
              setPick(id);
              look(id);
              const f = faces.find((x) => x.id === id);
              if (f && f.available !== false && facePart && id !== chosenFace) void set({ where: { part: facePart, face: id } });
            }}
          />
        </div>
      ) : null}
      {mode === "face" && about && about.available === false && about.why_not ? (
        <p className="tc-why" id={whyId} role="status">
          {say(about.why_not)}
        </p>
      ) : null}
      {(section.info ?? []).map((x, k) => (
        <InfoLine key={k}>
          <Said t={x} />
        </InfoLine>
      ))}
    </div>
  );
}

/* ---------------------------------------------------------------- how in time */

function TimeSection({ row, section, ctx, effect }: { row: Row; section: Section | null; ctx: CardCtx; effect: string }) {
  const { tx, t, locale } = useSettings();
  const fx = { unit: (id: string) => unitText(id, locale) };
  const say = tx;
  const now = (row.effect?.time ?? { shape: "constant" }) as TimeValue;
  const box = useChosenFocus();

  // the live preview: effect.set with dry_run while a number is typed, never written
  const [preview, setPreview] = useState<{
    row: Row | null;
    refused: Txt | null;
  } | null>(null);
  const seq = useRef(0);
  const timer = useRef<number | null>(null);
  useEffect(() => {
    seq.current++;
    setPreview(null);
  }, [row]);
  useEffect(
    () => () => {
      if (timer.current) window.clearTimeout(timer.current);
    },
    [],
  );
  const ask = (tv: TimeValue) => {
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      const n = ++seq.current;
      thought.edit("effects", "effect.set", { effect, time: tv, dry_run: true }, ctx.open).then(
        (r) => {
          if (n !== seq.current) return;
          setPreview({
            row: r.card.rows.find((x) => x.id === row.id) ?? null,
            refused: r.refused?.text ?? null,
          });
        },
        () => undefined,
      );
    }, 200);
  };
  const commit = (tv: TimeValue) => {
    if (timer.current) window.clearTimeout(timer.current);
    seq.current++;
    void ctx.edit("effect.set", { effect, time: tv });
  };
  const forget = () => {
    if (timer.current) window.clearTimeout(timer.current);
    seq.current++;
    setPreview(null);
  };

  if (!section || !asList(section.choices).length) {
    // a kind with no time shapes: the service says so in its amount section (time.not_for_kind,
    // 0793ed9); here only what a time section itself sends, nothing made up
    const said: Txt[] = section?.info ?? [];
    if (!said.length) return null;
    return (
      <div data-section="time">
        {said.map((x, k) => (
          <InfoLine key={k} style={k === 0 ? { marginTop: 0 } : undefined}>
            {say(x)}
          </InfoLine>
        ))}
      </div>
    );
  }

  const shown = preview?.row ? (sectionOf(preview.row, "time") ?? section) : section;
  const choices = asList<ShapeChoice>(section.choices);
  const main = choices.filter((c) => !c.more);
  const more = choices.filter((c) => c.more);
  const shape = choices.find((c) => c.chosen)?.id ?? now.shape;
  const moreChosen = more.find((c) => c.id === shape) ?? null;
  const fields = fieldsOf(section);
  const curve = shown.curve as Curve | undefined;
  const totals = shown.totals as Totals | undefined;
  const points: CurvePoint[] = curve ? curve.t_s.map((tt, i) => ({ t: tt, v: curve.value[i] ?? 0 })) : [];
  const peak = curve && curve.value.length ? Math.max(...curve.value) : null;
  const endLabel = curve ? durationLabel(curve, fx.unit, locale) : undefined;

  return (
    <div data-section="time" ref={box}>
      <div className="fx-shapes">
        <Segmented
          label={section.label ? tx(section.label) : undefined}
          options={main.map((c) => ({ id: c.id, label: tx(c.label) }))}
          value={moreChosen ? null : shape}
          onChange={(s) => s !== shape && commit({ shape: s })}
        />
        {more.length ? (
          <PillMenu
            aria-label={t("thought.effects.more")}
            selected={!!moreChosen}
            label={moreChosen ? tx(moreChosen.label) : t("thought.effects.more")}
            value={moreChosen?.id ?? null}
            options={more.map((c) => ({ id: c.id, label: tx(c.label) }))}
            onChange={(s) => s !== shape && commit({ shape: s })}
          />
        ) : null}
      </div>
      {fields.length ? (
        <FocusHelp fields={fields} also={shown.info ?? []}>
          <FieldLine style={{ marginTop: 14 }}>
            {fields.map((f) =>
              f.kind === "choice" ? (
                // the table's time unit (s, min, h, day): the service's own choice field beside the rows
                <FieldBox key={f.id} label={tx(f.label)} fieldId={f.id}>
                  <PillMenu
                    aria-label={tx(f.label)}
                    label={tx(f.choices?.find((c) => c.id === f.value)?.label ?? null) || String(f.value ?? "")}
                    value={typeof f.value === "string" ? f.value : null}
                    options={(f.choices ?? []).map((c) => ({ id: c.id, label: tx(c.label) }))}
                    onChange={(id) => id !== f.value && commit({ ...now, shape, [f.id]: id })}
                  />
                </FieldBox>
              ) : f.kind === "table" ? (
                <TableField key={f.id} field={f} onPreview={(p) => ask({ ...withoutTable(now), shape, ...p })} onCommit={(p) => commit({ ...withoutTable(now), shape, ...p })} onForget={forget} />
              ) : (
                <TimeNumber key={f.id} field={f} onPreview={(v) => ask({ ...now, shape, [f.id]: v })} onCommit={(v) => commit({ ...now, shape, [f.id]: v })} onForget={forget} />
              ),
            )}
          </FieldLine>
        </FocusHelp>
      ) : null}
      {preview?.refused ? (
        <p className="tc-refusal" role="status" style={{ margin: "10px 0 0" }}>
          {say(preview.refused)}
        </p>
      ) : null}
      {points.length > 1 ? (
        <MiniCurve
          points={points}
          startLabel="0"
          endLabel={endLabel}
          peakLabel={peak !== null && peak > 0 ? `${numText(+peak.toPrecision(4), locale)} ${fx.unit(curve!.unit)}` : undefined}
          label={section.label ? tx(section.label) : undefined}
        />
      ) : null}
      {totals?.line ? (
        <InfoLine>
          <Said t={totals.line} />
        </InfoLine>
      ) : null}
      {/* what the part receives with its other sources: their sum (S17) */}
      <Combined list={(shown?.combined ?? []) as unknown as CombinedEntry[]} />
    </div>
  );
}

const withoutTable = (tv: TimeValue): TimeValue => {
  const { points: _p, points_text: _t, ...rest } = tv;
  return rest as TimeValue;
};

/** the curve's end: its duration in its own time unit, in the window's language ("30 dk") */
function durationLabel(c: Curve, unit: (id: string) => string, locale: string): string {
  const u = c.t_unit && TIME_UNIT_S[c.t_unit] ? c.t_unit : "s";
  const n = +(c.duration_s / TIME_UNIT_S[u]).toPrecision(4);
  return `${numText(n, locale)} ${unit(u)}`;
}

/**
 * A time number (starts, lasts, every, before and after) with its unit: a typed unit of the field's
 * switches it ("2 min"). Every keystroke that reads as a number asks for the preview; Enter or
 * leaving the box writes it; Escape forgets it. While the box has focus a reply never rewrites it.
 */
function TimeNumber({
  field: f,
  onPreview,
  onCommit,
  onForget,
}: {
  field: FxField;
  onPreview(v: { value: number; unit: string | null }): void;
  onCommit(v: { value: number; unit: string | null }): void;
  onForget(): void;
}) {
  const { tx, locale } = useSettings();
  const units = f.units?.length ? f.units : f.unit ? [f.unit] : [];
  const shown = numText(valueOf(f.value) ?? undefined, locale);
  const [draft, setDraft] = useState(shown);
  const editing = useRef(false);
  const escaped = useRef(false);
  useEffect(() => {
    if (!editing.current) setDraft(shown);
  }, [shown]);
  const read = (text: string) => {
    const p = parseNumberWithUnit(text, units.map((u) => unitLabel(u, locale)));
    if (p.value === null) return null;
    if (typeof f.minimum === "number" && (f.minimum_exclusive ? p.value <= f.minimum : p.value < f.minimum)) return null;
    if (typeof f.maximum === "number" && p.value > f.maximum) return null;
    const u = units.find((x) => unitLabel(x) === p.unit || x === p.unit) ?? f.unit;
    return { value: p.value, unit: u };
  };
  const bad = draft.trim() !== "" && read(draft) === null;
  const send = () => {
    editing.current = false;
    if (draft === shown) return onForget();
    const v = read(draft);
    if (v) onCommit(v);
  };
  return (
    <FieldBox label={tx(f.label)} fieldId={f.id}>
      <NumberBox
        value={draft}
        unit={unitLabel(f.unit)}
        units={units.map((u) => unitLabel(u, locale))}
        invalid={bad}
        onText={(s) => {
          editing.current = true;
          setDraft(s);
          const v = read(s);
          if (v) onPreview(v);
        }}
        onFocus={() => {
          escaped.current = false;
        }}
        onKeyDown={(e: KeyboardEvent<HTMLInputElement>) => {
          if (e.key === "Escape") {
            escaped.current = true;
            editing.current = false;
            setDraft(shown);
            onForget();
          }
          if (e.key === "Enter") send();
        }}
        onBlur={() => {
          if (escaped.current) {
            escaped.current = false;
            return;
          }
          send();
        }}
      />
    </FieldBox>
  );
}

/**
 * A table of time and value: pasted or typed, one pair per line (a tab, a semicolon or spaces between
 * them; a comma too in English). Lines that read are sent as numbers; anything else is sent as the
 * text the person wrote, so the service's own refusal says which line does not read. Written on
 * leaving the box or Ctrl+Enter (Enter is a new line).
 */
function TableField({ field: f, onPreview, onCommit, onForget }: { field: FxField; onPreview(p: Record<string, Json>): void; onCommit(p: Record<string, Json>): void; onForget(): void }) {
  const { tx, t, locale } = useSettings();
  const sep = locale === "tr" ? "; " : ", ";
  const shown = asList<number[]>(f.value)
    .map((r) => r.map((x) => numText(x, locale)).join(sep))
    .join("\n");
  const [draft, setDraft] = useState(shown);
  const editing = useRef(false);
  useEffect(() => {
    if (!editing.current) setDraft(shown);
  }, [shown]);
  const asPoints = (text: string): Record<string, Json> => {
    const lines = text
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean);
    const rows: number[][] = [];
    for (const l of lines) {
      let cells = l.split(/\t|;|\s+/).filter(Boolean);
      if (cells.length !== 2 && locale !== "tr")
        cells = l
          .split(",")
          .map((c) => c.trim())
          .filter(Boolean);
      const nums = cells.map((c) => parseNumberWithUnit(c, []).value);
      if (nums.length !== 2 || nums.some((n) => n === null)) return { points_text: text };
      rows.push(nums as number[]);
    }
    return { points: rows };
  };
  const id = useId();
  return (
    <FieldBox label={tx(f.label)} fieldId={f.id} full>
      <textarea
        id={id}
        className="fx-table"
        spellCheck={false}
        value={draft}
        placeholder={t("thought.table.points")}
        rows={Math.min(8, Math.max(3, draft.split("\n").length))}
        onChange={(e) => {
          editing.current = true;
          setDraft(e.target.value);
          if (e.target.value.trim()) onPreview(asPoints(e.target.value));
        }}
        onKeyDown={(e) => {
          // Enter is a new line here, never the shell's Continue
          if (e.key === "Enter") e.stopPropagation();
          if (e.key === "Escape") {
            editing.current = false;
            setDraft(shown);
            onForget();
          } else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
            e.preventDefault();
            editing.current = false;
            if (draft !== shown && draft.trim()) onCommit(asPoints(draft));
          }
        }}
        onBlur={() => {
          if (!editing.current) return;
          editing.current = false;
          if (draft !== shown && draft.trim()) onCommit(asPoints(draft));
          else onForget();
        }}
      />
    </FieldBox>
  );
}

/* ---------------------------------------------------------------- the add line */

/**
 * "Add an effect" and one button per kind the service offers, then the rest under "Other effects".
 * A kind the service marks unavailable stays on the line, faint; focused or under the pointer, the
 * service's reason is said under the line (and a press says it, not adds it).
 */
function EffectsAddLine({ ctx }: { ctx: CardCtx }) {
  const { tx, t } = useSettings();
  const say = tx;
  const add = ctx.card.add;
  const main = add.filter((a) => a.group !== "other" && a.group !== "toggle");
  const others = add.filter((a) => a.group === "other");
  const toggle = add.find((a) => a.group === "toggle") ?? null;
  const [why, setWhy] = useState<AddEntry | null>(null);
  const whyId = useId();
  const off = (a: AddEntry) => a.available === false;
  const press = (a: AddEntry) => (off(a) ? setWhy(a) : addEffect(a, ctx));
  if (!add.length) return null;
  return (
    <>
      <AddLine label={t("thought.effects.add")}>
        {main.map((a) => (
          <button
            key={a.id}
            type="button"
            className={`tc-plus ${off(a) ? "fx-off" : ""}`}
            aria-disabled={off(a) || undefined}
            aria-describedby={off(a) && why?.id === a.id ? whyId : undefined}
            onClick={() => press(a)}
            onFocus={() => (off(a) ? setWhy(a) : afterPointer(() => setWhy(null)))}
            // after the press: the reason going away re-centres the card, and the button pressed next would
            // move from under the pointer between press and release (its click lost)
            onBlur={() => afterPointer(() => setWhy((w) => (w?.id === a.id ? null : w)))}
            onPointerEnter={() => off(a) && setWhy(a)}
            onPointerLeave={() => setWhy((w) => (w?.id === a.id && document.activeElement?.textContent !== tx(a.label) ? null : w))}
          >
            {tx(a.label)}
          </button>
        ))}
        {others.length ? (
          <PillMenu
            label={toggle ? tx(toggle.label) : t("thought.other")}
            value={null}
            options={others.map((a) => ({
              id: a.id,
              label: tx(a.label),
              detail: off(a) && a.why_not ? say(a.why_not) : undefined,
            }))}
            onChange={(id) => {
              const a = others.find((x) => x.id === id);
              if (a) press(a);
            }}
          />
        ) : null}
      </AddLine>
      {why?.why_not ? (
        <p className="tc-why" id={whyId} role="status">
          {tx(why.label)}: {say(why.why_not)}
        </p>
      ) : null}
    </>
  );
}

/**
 * What a part receives when several effects of one kind act on it, as the service combined them (one
 * table per part): its sentence (peak and total), and the summed curve where
 * the entry carries one (the open row's time section). Under the rows: the card's `combined`.
 */
function Combined({ list }: { list: CombinedEntry[] }) {
  const { tx, locale } = useSettings();
  const fx = { unit: (id: string) => unitText(id, locale) };
  if (!list.length) return null;
  return (
    <div className="fx-combined" data-section="combined">
      {list.map((c) => {
        const pts: CurvePoint[] = c.curve ? c.curve.t_s.map((tt, i) => ({ t: tt, v: c.curve!.value[i] ?? 0 })) : [];
        const peak = pts.length ? Math.max(...pts.map((p) => p.v)) : null;
        return (
          <div key={c.part} data-part={c.part}>
            {c.line ? (
              <InfoLine>
                <Said t={c.line} />
              </InfoLine>
            ) : null}
            {pts.length > 1 && c.curve ? (
              <MiniCurve
                points={pts}
                startLabel="0"
                endLabel={durationLabel(c.curve, fx.unit, locale)}
                peakLabel={peak !== null && peak > 0 ? `${numText(+peak.toPrecision(4), locale)} ${fx.unit(c.curve.unit)}` : undefined}
                label={c.line ? tx(c.line) : c.part}
              />
            ) : null}
          </div>
        );
      })}
    </div>
  );
}

/** a new effect: the service opens the new row whatever row was open (as part.add and goal.add) */
function addEffect(a: AddEntry, ctx: CardCtx) {
  void ctx.edit("effect.add", { kind: a.kind ?? a.id.replace(/^effect:/, "") });
}

/* ---------------------------------------------------------------- the card */

registerCard("effects", {
  built: true,
  bodies: { effect: EffectBody },
  // the closed line's numbers said white, as the mockup's ("500 W", "12 W/m²K")
  boldArgs: ["amount", "h", "flow"],
  onAdd: addEffect,
  // an effect on one face names its part in the where section's own pill, not in the parts list
  onPurpose: (row) => ((row.effect?.where as Where | undefined) && "face" in (row.effect!.where as Where) ? ["where.parts"] : []),
  below: (ctx) => <Combined list={ctx.card.combined ?? []} />,
  // heat a solver of the model gives a part: said here, changed on the Model card
  activate: (row, ctx) => (row.kind === "from_model" ? () => ctx.go("model") : null),
  closed: (row) => (row.kind === "from_model" ? { trailing: <FromModel /> } : null),
  addLine: (ctx) => <EffectsAddLine ctx={ctx} />,
});
