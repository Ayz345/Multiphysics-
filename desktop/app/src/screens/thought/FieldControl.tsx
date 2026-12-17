/**
 * One control for every Field.kind of the thought cards (cards.schema.json thought_field), drawn
 * with src/ui/thought. A field says its label, value, unit(s), whether its value is assumed, its
 * help and the catalogue's hint, its range and its choices; the control commits a value through
 * `onCommit(value, unit?)` and the card body turns that into the edit (part.edit, effect.set, ...).
 *
 *   number_unit  NumberBox, the unit after it (a typed unit of `units` switches it)  {value, unit}
 *   number, int  NumberBox, no unit                                                    number
 *   choice       PillMenu (as="segment": Segmented; as="tiles": shape Tiles)           id
 *   checklist    toggle pills (PillSet)                                                [ids]
 *   parts        PillChecks naming the chosen parts                                    [names]
 *   face         ChoiceGrid of the faces; one that is not available says why           id
 *   material     a text box that searches catalog.materials, the list under it         {source, name}
 *   text         TextBox                                                               string
 *   bool         Segmented yes / no                                                    boolean
 *   size         the shape's lengths as boxes with ×, the unit on the last (or a       {x, y, z, ...}, unit
 *                segment after them: unitSegment)
 *   position     x, y, z boxes, the unit on the last                                   {x, y, z}, unit
 *   duration     NumberBox with its unit as a segment                                  {value, unit}
 *   quantity     PillMenu of the field's choices                                       id
 *   MINIMAL (a later card shapes them): turn (axis + angle, or none), repeat (copies + step along an
 *   axis, or none), limit (none / not above / not below + value), table (pasted "t, v" lines).
 *
 * Numbers commit on Enter or on leaving the box, never after Escape (Escape closes the row without
 * a half-typed value). A value outside minimum / maximum is marked and not sent. `assumed` is said
 * to a screen reader (the card says the assumption out loud in its sentences); help, hint and the
 * range show under the field's line while it has focus (<SectionView>).
 */
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
/**
 * how long a field's help waits to come and to go after its focus does: the card is centred in height,
 * so a line that comes or goes moves everything under the pointer between a press and its release
 */
export const HELP_LINGER_MS = 250;
import type { Json, Txt } from "../../api/types";
import { useSettings } from "../../app/settings";
import { convertUnit, parseNumberWithUnit, unreadable } from "../../system/units";
import { unitText } from "../../i18n/text";
import type { MessageKey } from "../../i18n";
import { materialName } from "../../i18n/materials";
import type { Locale } from "../../api/types";
import {
  ChoiceGrid,
  Field as FieldBox,
  FieldLine,
  NumberBox,
  Pill,
  PillChecks,
  PillMenu,
  PillSet,
  Segmented,
  TextBox,
  Tiles,
  Times,
  type TileShape,
} from "../../ui/thought";
import { useSearch, type LibraryMaterial, type MineMaterial } from "../matter/materials";
import type { Field, Section } from "./types";
import { FieldSource } from "../../assistant";
import { PartRecipeView } from "./cards/partRecipe";
import { createPortal } from "react-dom";

/* ---------------------------------------------------------------- units and numbers */

/** a service unit id as the card shows it (the shared rule, i18n/text.ts unitText): C -> °C, cm2 -> cm² */
export function unitLabel(u: string | null | undefined, locale: Locale = "en"): string {
  return unitText(u, locale);
}
/** a card unit back to the service's */
function unitOf(label: string | null | undefined, units: string[]): string | null {
  if (!label) return null;
  return units.find((u) => unitLabel(u) === label || u === label) ?? null;
}

/** a number as the person reads it in the window's language (the service sends plain numbers) */
export function numText(v: Json | undefined, locale: string): string {
  if (typeof v !== "number" || !Number.isFinite(v)) return "";
  const s = String(+v.toPrecision(10));
  return locale === "tr" ? s.replace(".", ",") : s;
}
const parsed = (text: string) => {
  const p = parseNumberWithUnit(text, []);
  return p.value;
};

function outOfRange(v: number | null, f: Field): boolean {
  if (v === null) return false;
  if (typeof f.minimum === "number" && (f.minimum_exclusive ? v <= f.minimum : v < f.minimum)) return true;
  if (typeof f.maximum === "number" && v > f.maximum) return true;
  return false;
}

/**
 * A number typed in a box, committed on Enter or blur; Escape forgets it. `draft` follows the
 * service's value whenever that changes (a reply rebuilt the field).
 */
function useDraft(shown: string, commit: (text: string) => void, reads?: (text: string) => boolean) {
  const [draft, setDraft] = useState(shown);
  const escaped = useRef(false);
  useEffect(() => setDraft(shown), [shown]);
  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Escape") escaped.current = true;
    if (e.key === "Enter" && draft !== shown) commit(draft);
  };
  const onBlur = () => {
    if (escaped.current) {
      escaped.current = false;
      setDraft(shown);
      return;
    }
    if (draft !== shown) commit(draft);
    // words that are not a number ("PTFE" in a temperature) are not kept in the box
    if (reads && !reads(draft)) setDraft(shown);
  };
  const onFocus = () => {
    escaped.current = false;
  };
  return { draft, setDraft, onKeyDown, onBlur, onFocus };
}

/* ---------------------------------------------------------------- the control */

export interface FieldControlProps {
  field: Field;
  onCommit(value: Json, unit?: string | null): void;
  /** how a choice is drawn: a menu pill (default), a segment, or shape tiles */
  as?: "menu" | "segment" | "tiles";
  /** a tiles choice: the drawing of each choice id */
  tileShape?(id: string): TileShape | null;
  /** size / position: the unit as a segment after the boxes (the first moment) */
  unitSegment?: boolean;
  /** take the rest of the line (a material, a sentence) */
  grow?: boolean;
  autoFocus?: boolean;
  /** turn, repeat: start with their fields shown (a placement pill asked for them) */
  open?: boolean;
  /** a label other than the field's own ("" keeps the line level with no words) */
  label?: string;
  /** the value as typed, before it is written (the stage's ghosts); null when the typing ends */
  onPreview?(value: Json | null, unit?: string | null): void;
}

const sizeKeys = (v: Json): string[] => (v && typeof v === "object" && !Array.isArray(v) ? Object.keys(v) : ["x", "y", "z"]);
/** a round shape's lengths by name (the service's size keys) */
const SIZE_WORD: Record<string, MessageKey> = {
  outer_diameter: "thought.size.outer_diameter",
  inner_diameter: "thought.size.inner_diameter",
  length: "thought.size.length",
  diameter: "thought.size.diameter",
};

/** a value with no control of its own, read: a list joined, a map as "name = value" pairs, numbers in the window's format */
function plainValue(v: Json | undefined, locale: string): string {
  if (v === null || v === undefined) return "";
  if (typeof v === "number") return numText(v, locale);
  if (Array.isArray(v)) return v.map((x) => plainValue(x, locale)).join(", ");
  if (typeof v === "object") return Object.entries(v).map(([k, x]) => `${k} = ${plainValue(x, locale)}`).join("; ");
  return String(v);
}

export function FieldControl(p: FieldControlProps): ReactNode {
  const { field: f } = p;
  const { tx, t, locale } = useSettings();
  const label = p.label ?? tx(f.label);
  // a setting the catalogue has no words for (raw_id: true): its id, in the mono face, dim
  const raw = !!(f as Field & { raw_id?: boolean }).raw_id || !!(f.label as Txt & { raw?: boolean } | null)?.raw;
  const labelNode = raw ? <span className="tc-raw-id">{label}</span> : label;
  const assumed = f.assumed ? t("thought.assumed") : undefined;

  // a field that cannot be used here: a faint pill; asked, it says why (SectionView shows it)
  if (f.available === false) {
    return (
      <FieldBox label="" fieldId={f.id}>
        <Pill muted plain onClick={() => undefined} aria-describedby={undefined} title={tx(f.why_not ?? null)} data-why={f.id}>
          {label}
        </Pill>
      </FieldBox>
    );
  }

  switch (f.kind) {
    case "number_unit":
    case "number":
    case "int":
      return (
        <FieldBox label={labelNode} fieldId={f.id}>
          <NumberField {...p} assumed={assumed} />
        </FieldBox>
      );
    case "duration":
      return (
        <FieldBox label={labelNode} fieldId={f.id}>
          <NumberField {...p} assumed={assumed} unitSegment />
        </FieldBox>
      );
    case "size":
    case "position":
      return <Lengths {...p} label={label} />;
    case "choice":
    case "quantity":
      return <Choice {...p} label={label} />;
    case "bool":
      return (
        <FieldBox label={labelNode} fieldId={f.id}>
          <Segmented
            options={[
              { id: "yes", label: t("thought.yes") },
              { id: "no", label: t("thought.no") },
            ]}
            value={f.value === true ? "yes" : f.value === false ? "no" : null}
            onChange={(v) => p.onCommit(v === "yes")}
          />
        </FieldBox>
      );
    case "checklist": {
      const on = new Set(Array.isArray(f.value) ? (f.value as string[]) : []);
      return (
        <FieldBox label={labelNode} fieldId={f.id} full>
          {/* nothing to tick yet (its choices follow from a field above): said, not an empty line */}
          {!(f.choices ?? []).length ? <span className="tc-why">{t("thought.choose.first")}</span> : null}
          <PillSet>
            {(f.choices ?? []).map((c) => (
              <Pill
                key={c.id}
                plain
                pressed={on.has(c.id)}
                muted={c.available === false}
                disabled={c.available === false}
                title={c.why_not ? tx(c.why_not) : undefined}
                onClick={() => p.onCommit((f.choices ?? []).filter((x) => (x.id === c.id ? !on.has(c.id) : on.has(x.id))).map((x) => x.id))}
              >
                {tx(c.label)}
              </Pill>
            ))}
          </PillSet>
        </FieldBox>
      );
    }
    case "parts":
      return (
        <FieldBox label={labelNode} fieldId={f.id}>
          <PillChecks
            values={Array.isArray(f.value) ? (f.value as string[]) : []}
            options={(f.choices ?? []).map((c) => ({ id: c.id, label: tx(c.label) }))}
            onChange={(v) => p.onCommit(v)}
            empty={t("thought.parts.none")}
          />
        </FieldBox>
      );
    case "face":
      return (
        <FieldBox label={labelNode} fieldId={f.id} full>
          <ChoiceGrid
            items={(f.choices ?? []).map((c) => ({ id: c.id, label: tx(c.label) }))}
            value={typeof f.value === "string" ? f.value : null}
            onChange={(v) => {
              const c = f.choices?.find((x) => x.id === v);
              if (c?.available !== false) p.onCommit(v);
            }}
          />
        </FieldBox>
      );
    case "material":
      return (
        <FieldBox label={labelNode} fieldId={f.id} grow={p.grow ?? true}>
          <MaterialBox field={f} onCommit={p.onCommit} autoFocus={p.autoFocus} />
        </FieldBox>
      );
    case "text":
      return (
        <FieldBox label={labelNode} fieldId={f.id} grow={p.grow}>
          <TextField {...p} />
        </FieldBox>
      );
    case "turn":
      return <Turn {...p} label={label} />;
    case "repeat":
      return <Repeat {...p} label={label} />;
    case "limit":
      return <Limit {...p} label={label} />;
    case "table":
      return (
        <FieldBox label={labelNode} fieldId={f.id} grow>
          <TableText {...p} />
        </FieldBox>
      );
    case "part_recipe":
      // a part made of others: its pieces and the one operation
      return (
        <FieldBox label={labelNode} fieldId={f.id} full>
          <PartRecipeView field={f} />
        </FieldBox>
      );
    case "part_file": {
      // a part from a STEP / BREP file: read, not edited; the service's own sentence
      const display = (f as Field & { display?: Txt | null }).display ?? null;
      return (
        <FieldBox label={labelNode} fieldId={f.id} full>
          <span className="tc-file-line">{display ? tx(display) : plainValue(f.value, locale)}</span>
        </FieldBox>
      );
    }
    default:
      // a kind this app has no control for (a stated stand-in's own settings, kind json): its value read
      return (
        <FieldBox label={labelNode} fieldId={f.id}>
          <Pill plain>{plainValue(f.value, locale)}</Pill>
        </FieldBox>
      );
  }
}

/* ---------------------------------------------------------------- numbers */

function NumberField({ field: f, onCommit, autoFocus, unitSegment, assumed, onPreview }: FieldControlProps & { assumed?: string }) {
  const { locale } = useSettings();
  const units = f.units?.length ? f.units : f.unit ? [f.unit] : [];
  const [unit, setUnit] = useState(f.unit);
  useEffect(() => setUnit(f.unit), [f.unit]);
  const val = f.value && typeof f.value === "object" && !Array.isArray(f.value) ? (f.value as { value?: Json }).value : f.value;
  const shown = numText(val as Json, locale);
  const send = (text: string) => {
    const pr = parseNumberWithUnit(text, units.map((u) => unitLabel(u)));
    if (pr.value === null || outOfRange(pr.value, f)) return;
    if (f.kind === "int" && !Number.isInteger(pr.value)) return;
    const u = unitOf(pr.unit, units) ?? unit;
    if (f.kind === "number" || f.kind === "int") onCommit(pr.value);
    else onCommit({ value: pr.value, unit: u }, u);
  };
  const labels = units.map((u) => unitLabel(u));
  const d = useDraft(shown, send, (text) => !unreadable(text, labels));
  const bad = outOfRange(parsed(d.draft), f) || unreadable(d.draft, labels);
  const box = (
    <span title={assumed} aria-description={assumed} style={{ display: "contents" }}>
      <NumberBox
        value={d.draft}
        onText={(s) => {
          d.setDraft(s);
          if (onPreview) {
            const pr = parseNumberWithUnit(s, units.map((u) => unitLabel(u)));
            onPreview(pr.value, unitOf(pr.unit, units) ?? unit);
          }
        }}
        unit={unitSegment ? undefined : unitLabel(unit, locale)}
        units={units.map((u) => unitLabel(u))}
        invalid={bad}
        autoFocus={autoFocus}
        onKeyDown={d.onKeyDown}
        onBlur={() => {
          d.onBlur();
          onPreview?.(null);
        }}
        onFocus={d.onFocus}
      />
    </span>
  );
  if (!unitSegment || units.length < 2) return box;
  return (
    <span style={{ display: "inline-flex", gap: 8, alignItems: "center" }}>
      {box}
      <Segmented
        options={units.map((u) => ({ id: u, label: unitLabel(u, locale) }))}
        value={unit}
        onChange={(u) => {
          // the quantity stays: the number is said in the new unit (1 h -> 60 min, S4)
          const v = parsed(d.draft);
          const c = v === null ? null : convertUnit(v, unit, u);
          setUnit(u);
          if (v === null) return;
          if (c === null) return void onCommit({ value: v, unit: u }, u);
          d.setDraft(numText(c, locale));
          onCommit({ value: c, unit: u }, u);
        }}
      />
    </span>
  );
}

/** size or position: one box per length, "×" between (size), the unit on the last or as a segment */
function Lengths({ field: f, onCommit, unitSegment, autoFocus, label }: FieldControlProps & { label: string }) {
  const { locale, t } = useSettings();
  const keys = sizeKeys(f.value);
  // a round shape's lengths are named, each over its own box (S6): outer diameter, inner diameter and
  // length for a tube, diameter and inner diameter for a sphere; a box keeps "Size" and its ×
  const named = f.kind === "size" && keys.length > 0 && keys.every((k) => k in SIZE_WORD);
  const word = (k: string) => t(k === "outer_diameter" && !keys.includes("length") ? "thought.size.diameter" : SIZE_WORD[k]);
  const values = (f.value && typeof f.value === "object" && !Array.isArray(f.value) ? f.value : {}) as Record<string, Json>;
  const units = f.units?.length ? f.units : f.unit ? [f.unit] : [];
  const [unit, setUnit] = useState(f.unit);
  useEffect(() => setUnit(f.unit), [f.unit]);
  const send = (k: string, text: string) => {
    const pr = parseNumberWithUnit(text, units.map((u) => unitLabel(u)));
    if (pr.value === null || outOfRange(pr.value, f)) return;
    const u = unitOf(pr.unit, units) ?? unit;
    onCommit({ ...values, [k]: pr.value }, u);
  };
  const boxes = keys.map((k, i) => {
    const last = i === keys.length - 1;
    return (
      <LengthBox
        key={k}
        shown={numText(values[k], locale)}
        send={(text) => send(k, text)}
        unit={last && !unitSegment ? unitLabel(unit) : undefined}
        units={units.map((u) => unitLabel(u))}
        aria={named || i === 0 ? undefined : `${label}, ${k}`}
        autoFocus={i === 0 && autoFocus}
        f={f}
      />
    );
  });
  const sep = f.kind === "size" ? <Times /> : null;
  return (
    <>
      {named ? (
        keys.map((k, i) => (
          <FieldBox key={k} label={word(k)} fieldId={f.id}>
            {boxes[i]}
          </FieldBox>
        ))
      ) : (
        <>
          <FieldBox label={label} fieldId={f.id}>
            {boxes[0]}
          </FieldBox>
          {boxes.slice(1).map((b, i) => (
            <span key={i} style={{ display: "contents" }}>
              {sep}
              {b}
            </span>
          ))}
        </>
      )}
      {unitSegment && units.length > 1 ? (
        <Segmented
          label={label}
          options={units.map((u) => ({ id: u, label: unitLabel(u) }))}
          value={unit}
          onChange={(u) => {
            // the lengths stay: each number said in the new unit (10 cm -> 100 mm, S4)
            const next = Object.fromEntries(Object.entries(values).map(([k, x]) => [k, typeof x === "number" ? (convertUnit(x, unit, u) ?? x) : x]));
            setUnit(u);
            onCommit(next, u);
          }}
        />
      ) : null}
    </>
  );
}

function LengthBox({ shown, send, unit, units, aria, autoFocus, f }: { shown: string; send(text: string): void; unit?: string; units: string[]; aria?: string; autoFocus?: boolean; f: Field }) {
  const d = useDraft(shown, send);
  return (
    <NumberBox
      value={d.draft}
      onText={(s) => d.setDraft(s)}
      unit={unit}
      units={units}
      label={aria}
      invalid={outOfRange(parsed(d.draft), f)}
      autoFocus={autoFocus}
      onKeyDown={d.onKeyDown}
      onBlur={d.onBlur}
      onFocus={d.onFocus}
    />
  );
}

/* ---------------------------------------------------------------- choices */

function Choice({ field: f, onCommit, as = "menu", tileShape, label }: FieldControlProps & { label: string }) {
  const { tx, t } = useSettings();
  const choices = f.choices ?? [];
  const value = typeof f.value === "string" ? f.value : (choices.find((c) => c.chosen)?.id ?? null);
  if (as === "tiles" && tileShape) {
    return (
      <div data-field={f.id} style={{ width: "100%" }}>
        <Tiles
          label={label}
          items={choices.map((c) => ({ id: c.id, label: tx(c.label), shape: tileShape(c.id) ?? "box" }))}
          value={value}
          onChange={(v) => onCommit(v)}
        />
      </div>
    );
  }
  if (as === "segment")
    return (
      <FieldBox label={label} fieldId={f.id}>
        <Segmented options={choices.map((c) => ({ id: c.id, label: tx(c.label) }))} value={value} onChange={(v) => onCommit(v)} />
      </FieldBox>
    );
  return (
    <FieldBox label={label} fieldId={f.id}>
      <PillMenu
        selected={f.from === "you" && choices.length > 1}
        value={value}
        // nothing chosen yet: the pill says so, never a bare chevron
        label={value === null ? t("thought.choose") : undefined}
        options={choices.filter((c) => c.available !== false).map((c) => ({ id: c.id, label: tx(c.label), detail: c.help ? tx(c.help) : undefined }))}
        onChange={(v) => onCommit(v)}
      />
    </FieldBox>
  );
}

/* ---------------------------------------------------------------- text */

function TextField({ field: f, onCommit, autoFocus }: FieldControlProps) {
  const shown = typeof f.value === "string" ? f.value : "";
  const d = useDraft(shown, (s) => onCommit(s));
  return <TextBox value={d.draft} onChange={d.setDraft} autoFocus={autoFocus} onKeyDown={d.onKeyDown} onBlur={d.onBlur} onFocus={d.onFocus} />;
}

/** MINIMAL: a table as pasted text, one "time, value" per line (points_text) */
function TableText({ field: f, onCommit }: FieldControlProps) {
  const { t } = useSettings();
  const pts = Array.isArray(f.value) ? (f.value as Json[]).map((r) => (Array.isArray(r) ? r.join(", ") : String(r))).join("; ") : "";
  const d = useDraft(pts, (s) => onCommit({ points_text: s.split(";").join("\n") }));
  return <TextBox value={d.draft} onChange={d.setDraft} placeholder={t("thought.table.points")} onKeyDown={d.onKeyDown} onBlur={d.onBlur} onFocus={d.onFocus} />;
}

/* ---------------------------------------------------------------- the material search */

interface Hit {
  source: "library" | "mine";
  /** the catalogue's own name (what is sent) */
  name: string;
  /** as the window says it */
  said: string;
  detail: string;
}

function MaterialBox({ field: f, onCommit, autoFocus }: { field: Field; onCommit(v: Json): void; autoFocus?: boolean }) {
  const { tx, t, locale } = useSettings();
  const v = (f.value && typeof f.value === "object" && !Array.isArray(f.value) ? f.value : {}) as { id?: Json; name?: Json; named_material?: Json; label?: Json };
  // a study's named mixture as it is named; a catalogue material in the window's language (by its id)
  const shown = f.display ? tx(f.display) : v.named_material ? String(v.named_material) : materialName(typeof v.id === "string" ? v.id : null, String(v.label ?? v.name ?? ""), locale);
  const [text, setText] = useState(shown);
  const [typing, setTyping] = useState(false);
  const [active, setActive] = useState(0);
  const escaped = useRef(false);
  const wrap = useRef<HTMLSpanElement>(null);
  useEffect(() => setText(shown), [shown]);
  const found = useSearch(typing ? text : "");
  const hits: Hit[] = useMemo(() => {
    if (!found || found.status !== "ready") return [];
    const mine = (found.data.mine ?? []).map((m: MineMaterial) => ({ source: "mine" as const, name: m.name, said: m.name, detail: t("thought.material.mine") }));
    const lib = found.data.library.map((m: LibraryMaterial) => ({ source: "library" as const, name: m.name, said: materialName(m.id ?? m.name, m.name, locale), detail: m.category }));
    return [...mine, ...lib].slice(0, 8);
  }, [found, t, locale]);
  const listOpen = typing && text.trim().length > 0 && found?.status === "ready";
  // the list ends with one quiet entry: a material of the person's own, described in place (the part's
  // own sub-section opens; the words typed go into its first row)
  const ownAt = hits.length;
  const own = () => {
    setTyping(false);
    setText(shown);
    onCommit({ source: "own", name: text.trim() });
  };
  const choose = (h: Hit) => {
    setTyping(false);
    setText(h.said);
    onCommit({ source: h.source, name: h.name });
  };
  const rect = listOpen ? wrap.current?.getBoundingClientRect() : null;
  return (
    <span ref={wrap} style={{ display: "contents" }}>
      <TextBox
        value={text}
        placeholder={t("thought.material.search")}
        autoFocus={autoFocus}
        onChange={(s) => {
          setText(s);
          setTyping(true);
          setActive(0);
        }}
        onFocus={() => {
          escaped.current = false;
        }}
        onBlur={() => {
          // a name typed and left: back to the material as it is (a material is chosen from the list)
          window.setTimeout(() => {
            setTyping(false);
            if (!escaped.current) setText(shown);
          }, 120);
        }}
        onKeyDown={(e) => {
          if (!listOpen) {
            if (e.key === "Escape") escaped.current = true;
            return;
          }
          if (e.key === "ArrowDown") setActive((a) => Math.min(ownAt, a + 1));
          else if (e.key === "ArrowUp") setActive((a) => Math.max(0, a - 1));
          else if (e.key === "Enter" && hits[active]) choose(hits[active]);
          else if (e.key === "Enter" && active === ownAt) own();
          else if (e.key === "Escape") {
            setTyping(false);
            setText(shown);
          } else return;
          // the list takes these keys: the row stays open, the shell does nothing
          e.preventDefault();
          e.stopPropagation();
        }}
      />
      {listOpen && rect
        ? createPortal(
            <ul className="tc-menu" role="listbox" style={{ left: rect.left, top: rect.bottom + 6, minWidth: Math.max(240, rect.width) }}>
              {hits.length ? (
                hits.map((h, i) => (
                  <li key={`${h.source}:${h.name}`} role="option" aria-selected={i === active} className={`tc-menu-item ${i === active ? "is-active" : ""} ${h.source === "mine" ? "is-mine" : ""}`} onPointerDown={(e) => e.preventDefault()} onClick={() => choose(h)}>
                    <span>{h.said}</span>
                    <small>{h.detail}</small>
                  </li>
                ))
              ) : (
                <li className="tc-menu-item">{t("thought.material.none")}</li>
              )}
              <li role="option" aria-selected={active === ownAt} className={`tc-menu-item is-quiet ${active === ownAt ? "is-active" : ""}`} data-own onPointerDown={(e) => e.preventDefault()} onClick={own}>
                <span>{t("thought.material.own")}</span>
              </li>
            </ul>,
            document.body,
          )
        : null}
    </span>
  );
}

/* ---------------------------------------------------------------- MINIMAL: turn, repeat, limit */

const AXES = ["x", "y", "z"] as const;

/** MINIMAL: the turn as its words; opened, an axis and an angle (or none) */
function Turn({ field: f, onCommit, label, open, onPreview }: FieldControlProps & { label: string }) {
  const { tx, t, locale } = useSettings();
  const v = (f.value ?? null) as { axis?: string | number[]; angle?: number } | null;
  const [editing, setEditing] = useState(!!open);
  // the service's turn is {axis: [x, y, z], angle} (0793ed9); the control picks one of the three axes
  const letter = (a: string | number[] | undefined) => (Array.isArray(a) ? (AXES[a.findIndex((x) => Math.abs(x) > 0.5)] ?? "z") : (a ?? "z"));
  const vector = (a: string) => [0, 1, 2].map((i) => (AXES[i] === a ? 1 : 0));
  const [axis, setAxis] = useState<string>(letter(v?.axis));
  const d = useDraft(numText(v?.angle ?? 90, locale), (s) => {
    const a = parsed(s);
    if (a !== null) onCommit({ axis: vector(axis), angle: a });
  });
  // the part turned as typed stands as a ghost on the stage (the pill open)
  const angle = parsed(d.draft);
  useEffect(() => {
    if (editing) onPreview?.(angle === null ? null : { axis: vector(axis), angle });
  }, [editing, axis, angle]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => onPreview?.(null), []); // eslint-disable-line react-hooks/exhaustive-deps
  if (!editing)
    return (
      <FieldBox label={label} fieldId={f.id}>
        <Pill onClick={() => setEditing(true)}>{f.display ? tx(f.display) : t("thought.turn.off")}</Pill>
      </FieldBox>
    );
  return (
    <>
      <FieldBox label={t("thought.turn.axis")} fieldId={f.id}>
        <Segmented options={AXES.map((a) => ({ id: a, label: a }))} value={axis} onChange={setAxis} />
      </FieldBox>
      <FieldBox label={t("thought.turn.angle")}>
        <NumberBox value={d.draft} onText={d.setDraft} unit="°" autoFocus={!open} onKeyDown={d.onKeyDown} onBlur={d.onBlur} onFocus={d.onFocus} />
      </FieldBox>
      <FieldBox label="">
        <Pill
          plain
          onClick={() => {
            setEditing(false);
            onCommit(null);
          }}
        >
          {t("thought.turn.off")}
        </Pill>
      </FieldBox>
    </>
  );
}

/** MINIMAL: the repeat as its words; opened, copies at a step along one axis (a grid rule), or none */
function Repeat({ field: f, onCommit, label, open, onPreview }: FieldControlProps & { label: string }) {
  const { tx, t, locale } = useSettings();
  const rule = (f.value ?? null) as { kind?: string; counts?: number[]; pitch?: number[] } | null;
  const [editing, setEditing] = useState(!!open);
  const i0 = Math.max(0, rule?.counts?.findIndex((n) => n > 1) ?? 0);
  const [along, setAlong] = useState<string>(AXES[i0] ?? "x");
  const [count, setCount] = useState(numText(rule?.counts?.[i0] ?? 2, locale));
  const [step, setStep] = useState(numText(rule?.pitch?.[i0] ?? null, locale));
  // the copies as typed stand as ghosts on the stage (the pill open)
  useEffect(() => {
    if (!editing) return;
    const n = parsed(count);
    const s = parsed(step);
    if (n === null || s === null || n < 1) return onPreview?.(null);
    const i = AXES.indexOf(along as (typeof AXES)[number]);
    const counts = [1, 1, 1];
    const pitch = [0, 0, 0];
    counts[i] = Math.round(n);
    pitch[i] = s;
    onPreview?.({ kind: "grid", counts, pitch }, f.unit);
  }, [editing, count, step, along]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => onPreview?.(null), []); // eslint-disable-line react-hooks/exhaustive-deps
  const send = () => {
    const n = parsed(count);
    const s = parsed(step);
    if (n === null || s === null || n < 1) return;
    const i = AXES.indexOf(along as (typeof AXES)[number]);
    const counts = [1, 1, 1];
    const pitch = [0, 0, 0];
    counts[i] = Math.round(n);
    pitch[i] = s;
    onCommit({ kind: "grid", counts, pitch });
  };
  const keys = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") send();
  };
  if (!editing)
    return (
      <FieldBox label={label} fieldId={f.id}>
        <Pill onClick={() => setEditing(true)}>{f.display ? tx(f.display) : t("thought.repeat.off")}</Pill>
      </FieldBox>
    );
  return (
    <>
      <FieldBox label={t("thought.repeat.count")} fieldId={f.id}>
        <NumberBox value={count} onText={setCount} short autoFocus onKeyDown={keys} onBlur={send} />
      </FieldBox>
      <FieldBox label={t("thought.repeat.step")}>
        <NumberBox value={step} onText={setStep} unit={unitLabel(f.unit)} onKeyDown={keys} onBlur={send} />
      </FieldBox>
      <FieldBox label={t("thought.repeat.along")}>
        <Segmented options={AXES.map((a) => ({ id: a, label: a }))} value={along} onChange={setAlong} />
      </FieldBox>
      <FieldBox label="">
        <Pill
          plain
          onClick={() => {
            setEditing(false);
            onCommit(null);
          }}
        >
          {t("thought.repeat.off")}
        </Pill>
      </FieldBox>
    </>
  );
}

/** MINIMAL: a limit as none / not above / not below and a value with its unit */
function Limit({ field: f, onCommit, label }: FieldControlProps & { label: string }) {
  const { t, locale } = useSettings();
  const v = (f.value ?? null) as { sense?: string; value?: number; unit?: string } | null;
  const sense = v?.sense ?? "none";
  const unit = v?.unit ?? f.unit ?? null;
  const d = useDraft(numText(v?.value, locale), (s) => {
    const n = parsed(s);
    if (n !== null && sense !== "none") onCommit({ sense, value: n, unit });
  });
  return (
    <>
      <FieldBox label={label} fieldId={f.id}>
        <Segmented
          options={[
            { id: "none", label: t("thought.limit.none") },
            { id: "not_above", label: t("thought.limit.above") },
            { id: "not_below", label: t("thought.limit.below") },
          ]}
          value={sense}
          onChange={(s) => onCommit(s === "none" ? { sense: "none" } : { sense: s, value: parsed(d.draft), unit })}
        />
      </FieldBox>
      {sense !== "none" ? (
        <FieldBox label="">
          <NumberBox value={d.draft} onText={d.setDraft} unit={unitLabel(unit)} onKeyDown={d.onKeyDown} onBlur={d.onBlur} onFocus={d.onFocus} />
        </FieldBox>
      ) : null}
    </>
  );
}

/* ---------------------------------------------------------------- a section */

export interface SectionViewProps {
  section: Section;
  /** one field's commit */
  onCommit(field: Field, value: Json, unit?: string | null): void;
  /** a field drawn another way (or left out: return null) */
  render?(field: Field): ReactNode | undefined;
  /** fields left out of the line */
  skip?: string[];
  /** extra things at the line's end */
  end?: ReactNode;
  autoFocusField?: string | null;
}

/**
 * A form section as one wrap-line of its fields (data-section for a pill's "opens"), and under it,
 * while a field has focus, that field's help, the catalogue's hint and its range; a field that
 * cannot be used says why once pressed.
 */
export function SectionView({ section, onCommit, render, skip, end, autoFocusField }: SectionViewProps) {
  const { tx, t, locale } = useSettings();
  const [focused, setFocused] = useState<string | null>(null);
  const [why, setWhy] = useState<string | null>(null);
  const leave = useRef<number | null>(null);
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // a field focused as the section mounts (autoFocus) gives no onFocus: React holds events back
    // while it commits. Its help is said all the same, after the same linger.
    const a = document.activeElement as HTMLElement | null;
    if (root.current && a && root.current.contains(a)) {
      const id = a.closest<HTMLElement>("[data-field]")?.dataset.field ?? null;
      leave.current = window.setTimeout(() => setFocused(id), HELP_LINGER_MS);
    }
    return () => window.clearTimeout(leave.current ?? undefined);
  }, []);
  const fields = (section.fields ?? []).filter((f) => !skip?.includes(f.id));
  const f = fields.find((x) => x.id === focused) ?? null;
  const range = f && (typeof f.minimum === "number" || typeof f.maximum === "number") && f.kind !== "size" && f.kind !== "position" ? rangeText(f, t, locale) : null;
  const whyField = fields.find((x) => x.id === why) ?? null;
  return (
    <div
      ref={root}
      data-section={section.id}
      onFocus={(e) => {
        window.clearTimeout(leave.current ?? undefined);
        const id = (e.target as HTMLElement).closest<HTMLElement>("[data-field]")?.dataset.field ?? null;
        leave.current = window.setTimeout(() => setFocused(id), HELP_LINGER_MS);
      }}
      onBlur={(e) => {
        if (e.currentTarget.contains(e.relatedTarget as Node)) return;
        window.clearTimeout(leave.current ?? undefined);
        leave.current = window.setTimeout(() => setFocused(null), HELP_LINGER_MS);
      }}
      onClick={(e) => {
        const w = (e.target as HTMLElement).closest<HTMLElement>("[data-why]")?.dataset.why;
        setWhy(w && w !== why ? w : null);
      }}
    >
      <FieldLine>
        {fields.map((x) => {
          const own = render?.(x);
          // the field's source beside it (the assistant's lock 2): proposed, waiting, catalogue, default …
          if (own !== undefined)
            return (
              <span key={x.id} style={{ display: "contents" }}>
                {own}
                <FieldSource source={x.source} />
              </span>
            );
          return (
            <span key={x.id} style={{ display: "contents" }}>
              <FieldControl field={x} onCommit={(v, u) => onCommit(x, v, u)} autoFocus={autoFocusField === x.id} />
              <FieldSource source={x.source} />
            </span>
          );
        })}
        {end}
        {(f && (f.help || range)) || fields.some((x) => x.hint) ? (
          // the catalogue's hints are said all the time; a field's help and range join while it has focus (S2)
          <span className="tc-help tc-help-end" role="note">
            {[...(f ? [f.help ? tx(f.help) : null, range] : []), ...fields.filter((x) => x.hint).map((x) => tx(x.hint))].filter(Boolean).join(" ")}
          </span>
        ) : null}
      </FieldLine>
      {whyField?.why_not ? <p className="tc-why">{tx(whyField.why_not)}</p> : null}
    </div>
  );
}

function rangeText(f: Field, t: (k: "thought.range.between" | "thought.range.min" | "thought.range.max" | "thought.range.above" | "thought.range.above_to", v?: Record<string, string | number>) => string, locale: string): string | null {
  const u = unitLabel(f.unit);
  const w = (n: number) => `${numText(n, locale)}${u ? ` ${u}` : ""}`;
  // an exclusive minimum is said as "above" (more than 0 cm), never "at least"
  if (typeof f.minimum === "number" && typeof f.maximum === "number") return t(f.minimum_exclusive ? "thought.range.above_to" : "thought.range.between", { min: w(f.minimum), max: w(f.maximum) });
  if (typeof f.minimum === "number") return t(f.minimum_exclusive ? "thought.range.above" : "thought.range.min", { min: w(f.minimum) });
  if (typeof f.maximum === "number") return t("thought.range.max", { max: w(f.maximum) });
  return null;
}

export type { Txt };
