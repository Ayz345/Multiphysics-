/**
 * Card 1, "What is it made of?" (PROTOCOL.md "Card 1: system").
 * Rows: one part:<name> per part, then contacts. The open part, from its form's sections:
 *
 *   shape     the first moment (one part): the shape tiles over the size (unit as a segment) and
 *             "at the start"; afterwards one line: shape pill, size (unit on the last box), start
 *   material  the material search and "same material as" on one line; the real-properties line with
 *             "replace a property with your own measurement", which opens in place together with the
 *             study material's sentence (a value given here changes every part that uses it)
 *   place     closed by default (decided 1 Dec): one line of quiet pills (centre, inside, turn,
 *             repeat, hollow); a pill opens just its fields under the line, one at a time. Not in the
 *             first moment, which the mockup keeps to shape, size, material and start.
 *   foot      "Remove this part": the service's dry run says what else goes, then Remove / Keep
 *
 * The open part's name is renamed in place (a click on it, or F2). Edits: part.edit {part, changes},
 * part.material {parts, choice}, part.property {part, name, value}, part.remove {part}, contact.set
 * {between, resistance}, part.add {shape, size, unit}. One "+ Part" (layered is a shape). A new
 * part takes the service's defaults (part.add with no size). A layered part's open row lists its layers
 * from the inside out (thickness, material, start), each edited on its own name (<prefix>_L1 ...).
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { api } from "../../../api";
import type { Json, Locale, Txt } from "../../../api/types";
import { useSettings } from "../../../app/settings";
import { localeNumber, unitText } from "../../../i18n/text";
import { parseNumberWithUnit } from "../../../system/units";
import { AddButton, Assumption, Divider, Field as FieldBox, FieldLine, InfoLine, InfoLink, NumberBox, Pill, type TileShape } from "../../../ui/thought";
import { registerCard, type CardCtx, type RowBodyProps } from "../cards";
import type { MessageKey } from "../../../i18n";
import { FieldControl, numText, SectionView, unitLabel } from "../FieldControl";
import { Said } from "../text";
import type { Field, Row, Section } from "../types";
import { OwnMaterial } from "./ownMaterial";
import { usePartStage } from "./partStage";
import { stage } from "../../../stage/Stage";
import { useFlow } from "../../../app/flow";
import { Icon } from "../../parts/icons";
import { openPartScreen } from "../../parts/store";

const TILE: Record<string, TileShape> = { box: "box", tube: "cylinder", sphere: "sphere", layered: "layered" };
const SHAPES = ["box", "tube", "sphere", "layered"] as const;
type Shape = (typeof SHAPES)[number];
const nameKey = (shape: string) => `thought.part.name.${SHAPES.includes(shape as Shape) ? shape : "box"}` as `thought.part.name.${Shape}`;

/** the parts' names on the card (a layered part's layers stand under its prefix) */
const takenNames = (ctx: CardCtx): string[] => ctx.card.rows.filter((r) => r.kind === "part").map(partOf);

/** a new part's name by its shape, in the window's language, unique in the study ("Kutu 1", "Box 2") */
function defaultName(shape: string, taken: string[], t: (k: `thought.part.name.${Shape}`, v: { n: number }) => string): string {
  let n = 1;
  while (taken.includes(t(nameKey(shape), { n }))) n++;
  return t(nameKey(shape), { n });
}

/** a name the app gave by shape, in either language: renamed with the shape, a person's own never */
function isDefaultName(name: string): boolean {
  return /^(Box|Cylinder|Sphere|Layered|Kutu|Silindir|Küre|Katmanlı) \d+$/.test(name);
}
const partOf = (row: Row) => row.id.slice("part:".length);
const fieldIn = (s: Section | null, id: string) => s?.fields?.find((f) => f.id === id) ?? null;

function PartBody({ row, ctx }: RowBodyProps) {
  const part = partOf(row);
  const sections = row.form?.sections ?? [];
  const sec = (id: string) => sections.find((s) => s.id === id) ?? null;
  const shape = sec("shape");
  const material = sec("material");
  const place = sec("place");
  const first = ctx.firstMoment;

  const { t, locale } = useSettings();
  // "Not in the list: describe your own": the recipe in place (the words typed go into its first row)
  const [own, setOwn] = useState<string | null>(null);
  const change = (changes: Record<string, Json>) => void ctx.edit("part.edit", { part, changes });
  const commit = (f: Field, v: Json, unit?: string | null) => {
    switch (f.id) {
      case "shape":
        // a name the app gave by shape follows the shape ("Kutu 1" made a cylinder is "Silindir 1")
        return change(typeof v === "string" && isDefaultName(part) ? { shape: v, name: defaultName(v, takenNames(ctx).filter((x) => x !== part), t) } : { shape: v });
      case "size":
        return change(unit ? { size: v, unit } : { size: v });
      case "temperature":
        return change({ temperature: v });
      case "position":
        return change(unit ? { position: v, pos_unit: unit } : { position: v });
      case "mother":
        return change({ mother: v });
      case "turn":
        return change({ turn: v });
      case "repeat":
        return change({ repeat: v });
      case "inner":
        // a hollow part's bore as {value, unit}; 0 makes it solid (PROTOCOL part.edit `inner`)
        return change({ inner: v && typeof v === "object" && !Array.isArray(v) ? v : { value: v, unit: unit ?? f.unit } });
      case "material":
        if (v && typeof v === "object" && !Array.isArray(v) && (v as { source?: Json }).source === "own") return void setOwn(String((v as { name?: Json }).name ?? ""));
        return void ctx.edit("part.material", { parts: [part], choice: v });
      case "same_as": {
        // several parts given one choice share one named study material (PROTOCOL.md part.material)
        // the material field's value {id, label, named_material, source} as a choice part.material reads
        const m = (fieldIn(material, "material")?.value ?? {}) as { id?: Json; named_material?: Json; label?: Json; source?: Json; name?: Json };
        const choice = m.named_material ? { source: "mine", name: m.named_material } : { source: m.source ?? "library", name: m.id ?? m.name ?? m.label ?? null };
        return void ctx.edit("part.material", { parts: [part, ...((v as string[]) ?? [])], choice });
      }
      case "density":
        // a recipe's density (a starter leaves it waiting): stated as the recipe's own property
        return void ctx.edit("part.property", { part, name: "density", value: typeof v === "object" && v && !Array.isArray(v) ? ((v as { value?: Json }).value ?? null) : v });
      default:
        return change({ [f.id]: v });
    }
  };

  const layers = sec("layers");
  // the part on the stage: dragged while its row is open, its turn / repeat / layers as ghosts
  const posField = fieldIn(place, "position");
  const st = usePartStage(part, posField ? { value: posField.value, unit: posField.unit ?? null } : null, (pos, unit) => change({ position: pos, pos_unit: unit }));
  // no dimension lines left behind when the row closes
  useEffect(() => () => stage.setDimensions(null), []);
  const removeWords = (row.form as { remove?: Txt } | null)?.remove ?? null;
  const shapeField = fieldIn(shape, "shape");
  const sizeField = fieldIn(shape, "size");
  const startField = fieldIn(shape, "temperature");
  const sameField = fieldIn(material, "same_as");
  const matArgs = (row.line?.args ?? {}) as Record<string, Json>;
  const bare = !matArgs.material || matArgs.material_key === "part.material.none";
  const focusId = row.form?.focus ?? null;
  // a box, a tube, a sphere, a part made of others or a file's part opens on the part screen (one solid of a file
  // of several is refused there in the service's words)
  const onScreen = ["box", "tube", "sphere", "cad"].includes(String(shapeField?.value ?? "")) || !!fieldIn(shape, "part_recipe");

  if (layers)
    return (
      <>
        <Layers section={layers} ctx={ctx} onLayer={st.layer} />
        {row.can_remove ? (
          <div className="tc-row-foot">
            <RemovePart part={part} ctx={ctx} words={removeWords} />
          </div>
        ) : null}
      </>
    );
  // (c) the size's dimension lines on the stage while one of its boxes has focus (as the old A2 drew them)
  const sizing = (e: { target: EventTarget | null }, on: boolean) => {
    const el = e.target as HTMLElement | null;
    const box = el?.closest<HTMLElement>('[data-field="size"]');
    const id = st.bodyId;
    if (!on || !box || !sizeField || !id) return void stage.setDimensions(null);
    const v = (sizeField.value && typeof sizeField.value === "object" && !Array.isArray(sizeField.value) ? sizeField.value : {}) as Record<string, Json>;
    const keys = Object.keys(v);
    const at = [...box.querySelectorAll("input")].indexOf(el as HTMLInputElement);
    stage.setDimensions({ bodyId: id, items: keys.map((k, i) => ({ key: k, text: typeof v[k] === "number" ? numText(v[k] as number, locale) : "–", unit: unitLabel(sizeField.unit), active: i === at })) });
  };
  return (
    <div style={{ display: "contents" }} onFocus={(e) => sizing(e, true)} onBlur={(e) => sizing(e, !!(e.relatedTarget as HTMLElement | null)?.closest('[data-field="size"]') && false)}>
      {first ? (
        <div data-section="shape">
          {shapeField ? <FieldControl field={shapeField} as="tiles" tileShape={(id) => TILE[id] ?? null} onCommit={(v) => commit(shapeField, v)} /> : null}
          <FieldLine>{sizeField ? <FieldControl field={sizeField} unitSegment onCommit={(v, u) => commit(sizeField, v, u)} autoFocus={focusId === "size"} /> : null}</FieldLine>
        </div>
      ) : shape ? (
        <SectionView section={shape} onCommit={commit} skip={["name"]} />
      ) : null}
      {!first && onScreen ? <OpenOnScreen part={part} /> : null}

      {material ? (
        <SectionView
          section={material}
          onCommit={commit}
          render={(x) => (x.id === "same_as" && bare === false ? <AlsoFor field={x} onSet={(parts) => commit(x, parts)} /> : undefined)}
          skip={sameField && (!(sameField.choices ?? []).length || bare) ? ["same_as"] : []}
          end={first && startField ? <FieldControl field={startField} onCommit={(v) => commit(startField, v)} /> : undefined}
        />
      ) : null}
      {own !== null ? <OwnMaterial part={part} ctx={ctx} first={own} from={libraryOf(fieldIn(material, "material"))} onClose={() => setOwn(null)} /> : null}
      {material && own === null ? <Properties part={part} section={material} ctx={ctx} /> : null}

      {place && !first ? (
        <>
          <Divider />
          <Placement
            section={place}
            onCommit={commit}
            live={st.dragging ? { position: st.dragging } : null}
            onPreview={st.preview}
            onAt={(at) => st.pickMother(at === "mother" ? (name) => commit(fieldIn(place, "mother")!, name) : null)}
            end={row.can_remove ? <RemovePart part={part} ctx={ctx} words={removeWords} /> : null}
          />
        </>
      ) : !first && row.can_remove ? (
        <div className="tc-row-foot">
          <RemovePart part={part} ctx={ctx} words={removeWords} />
        </div>
      ) : null}
    </div>
  );
}

/** the part's catalogue material, by id, when it has one (a recipe can start from it) */
function libraryOf(f: Field | null): string | null {
  const v = (f?.value && typeof f.value === "object" && !Array.isArray(f.value) ? f.value : {}) as { id?: Json; source?: Json; name?: Json };
  return v.source === "library" ? String(v.id ?? v.name ?? "") || null : null;
}

/**
 * (b) "Also for": the other parts as toggle pills beside the material ("Same material as: Hücre A,
 * Hücre C"); a part added takes this material in one part.material call with the ones already given it.
 * A part already sharing it stays lit (giving it another material is done on its own row).
 */
/**
 * "Also for: [Hücre B] [Hücre C]" (S21): the OTHER parts that take THIS part's material. Several are
 * picked (a click or Space each), and written in one part.material call when Enter is pressed on them
 * or the row closes; a part that already shares it is lit and stays so.
 */
function AlsoFor({ field, onSet }: { field: Field; onSet(parts: string[]): void }) {
  const { tx, t } = useSettings();
  const on = Array.isArray(field.value) ? (field.value as string[]) : [];
  const [picked, setPicked] = useState<string[]>([]);
  const latest = useRef({ picked, onSet });
  latest.current = { picked, onSet };
  const write = (also?: string) => {
    const { onSet: set } = latest.current;
    const ps = also && !on.includes(also) && !latest.current.picked.includes(also) ? [...latest.current.picked, also] : latest.current.picked;
    if (!ps.length) return;
    latest.current.picked = [];
    setPicked([]);
    set([...on, ...ps.filter((p) => !on.includes(p))]);
  };
  // the row closing writes what was picked
  useEffect(
    () => () => {
      const { picked: ps, onSet: set } = latest.current;
      if (ps.length) set([...on, ...ps.filter((p) => !on.includes(p))]);
    },
    [], // eslint-disable-line react-hooks/exhaustive-deps
  );
  return (
    <FieldBox label={t("thought.also_for")} fieldId={field.id}>
      <span
        className="tc-also"
        onKeyDown={(e) => {
          // Enter writes what is picked, the part under focus with it
          if (e.key !== "Enter") return;
          e.preventDefault();
          write((e.target as HTMLElement).closest<HTMLElement>("[data-part]")?.dataset.part);
        }}
      >
        {(field.choices ?? []).map((c) => {
          const lit = on.includes(c.id);
          const mine = picked.includes(c.id);
          return (
            <Pill
              key={c.id}
              plain
              data-part={c.id}
              pressed={lit || mine}
              aria-disabled={lit || undefined}
              onClick={() => (lit ? undefined : setPicked((xs) => (xs.includes(c.id) ? xs.filter((x) => x !== c.id) : [...xs, c.id])))}
            >
              {tx(c.label)}
            </Pill>
          );
        })}
      </span>
    </FieldBox>
  );
}

/* ---------------------------------------------------------------- placement: closed pills */

/**
 * Where the part sits, closed: one line of quiet pills under the section's label ("Where it sits");
 * a pill opens its own fields under the line, one at a time, and closes them when pressed again.
 */
function Placement({
  section,
  onCommit,
  end,
  live,
  onPreview,
  onAt,
}: {
  section: Section;
  onCommit(f: Field, v: Json, unit?: string | null): void;
  end?: ReactNode;
  /** values the stage is moving right now (the position while the part is dragged) */
  live?: Record<string, Json> | null;
  /** the pill open (the stage's own reading of it: "inside" picks the containing part there) */
  onAt?(at: string | null): void;
  onPreview?(kind: "turn" | "repeat", v: Json | null, unit?: string | null): void;
}) {
  const { tx, t, locale } = useSettings();
  const [at, setAt] = useState<string | null>(null);
  const fields = section.fields ?? [];
  useEffect(() => onAt?.(at), [at]); // eslint-disable-line react-hooks/exhaustive-deps
  // a pill closed: its ghost goes
  useEffect(() => {
    if (at !== "turn") onPreview?.("turn", null);
    if (at !== "repeat") onPreview?.("repeat", null);
  }, [at]); // eslint-disable-line react-hooks/exhaustive-deps
  const words = (f: Field): string => {
    const v = live && f.id in live ? live[f.id] : f.value;
    switch (f.kind) {
      case "position": {
        // a part that leans on another: the service's placement line, not the raw centre
        const leans = fields.find((x) => x.id === "place") ?? null;
        if (leans?.display) return tx(leans.display);
        if (f.display) return tx(f.display);
        const p = (v && typeof v === "object" && !Array.isArray(v) ? v : {}) as Record<string, Json>;
        return `${["x", "y", "z"].map((k) => (typeof p[k] === "number" ? localeNumber(p[k] as number, locale) : "0")).join(" · ")} ${unitLabel(f.unit)}`;
      }
      case "choice":
        return tx(f.choices?.find((c) => c.id === v)?.label ?? null) || String(v ?? "");
      case "turn":
      case "repeat":
        return f.display ? tx(f.display) : t(f.kind === "turn" ? "thought.turn.off" : "thought.repeat.off");
      default: {
        // the hollow part's bore, or "solid": the bore is {value, unit} (part.edit inner) and follows the
        // size's inner diameter (S6)
        const o = v && typeof v === "object" && !Array.isArray(v) ? (v as { value?: Json; unit?: Json }) : null;
        const n = typeof v === "number" ? v : typeof o?.value === "number" ? o.value : null;
        const u = typeof o?.unit === "string" ? o.unit : f.unit;
        return n !== null && n > 0 ? `${tx(f.label)} ${localeNumber(n, locale)} ${unitLabel(u)}` : t("thought.place.solid");
      }
    }
  };
  const open = fields.find((f) => f.id === at) ?? null;
  return (
    <div data-section={section.id}>
      {section.label ? <span className="tc-field-label tc-place-label">{tx(section.label)}</span> : null}
      <div className="tc-place-pills">
        {/* the relation itself (kind "place") is said by the position's pill: one line, not two */}
        {fields.filter((f) => f.kind !== "place").map((f) => (
          <span key={f.id} className="tc-field" data-field={f.id}>
            <Pill
              plain
              muted={f.available === false}
              selected={at === f.id}
              aria-expanded={at === f.id}
              aria-label={`${tx(f.label)}: ${words(f)}`}
              onClick={() => setAt((x) => (x === f.id ? null : f.id))}
            >
              {words(f)}
            </Pill>
            {/* the relation's own field (kind "place") is said by this pill's line: marked drawn here */}
            {f.kind === "position" && fields.some((x) => x.kind === "place") ? <span data-field="place" aria-hidden="true" /> : null}
          </span>
        ))}
      </div>
      {open ? (
        <div className="tc-place-open" data-place={open.id}>
          {open.available === false ? (
            <p className="tc-why">{tx(open.why_not ?? null)}</p>
          ) : (
            <FieldLine>
              <FieldControl
                field={live && open.id in live ? { ...open, value: live[open.id] } : open}
                open
                autoFocus={open.kind !== "turn" && open.kind !== "repeat" && open.kind !== "choice"}
                onCommit={(v, u) => onCommit(open, v, u)}
                onPreview={open.kind === "turn" || open.kind === "repeat" ? (v, u) => onPreview?.(open.kind as "turn" | "repeat", v, u) : undefined}
              />
            </FieldLine>
          )}
        </div>
      ) : null}
      {end ? <div className="tc-row-foot">{end}</div> : null}
    </div>
  );
}

/* ---------------------------------------------------------------- a layered part */

interface Layer {
  part: string;
  name: Txt;
  line: Txt | null;
  fields: Field[];
}

/**
 * A layered part's layers from the inside out, one line each: its name, thickness, material and start
 * temperature. A layer is a part of its own (<prefix>_L1 ...): edited through part.edit / part.material
 * on its own name.
 */
function Layers({ section, ctx, onLayer }: { section: Section; ctx: CardCtx; onLayer?(index: number, thickness: number | null, unit?: string | null): void }) {
  const { tx } = useSettings();
  const layers = ((section as { layers?: Layer[] }).layers ?? []) as Layer[];
  // "+ Layer": one more empty layer outside the last (part.add_layer; the reply opens the layered row)
  const add = ((section as { add?: { label: Txt; method: string; params?: Record<string, Json> } }).add ?? null) as { label: Txt; method: string; params?: Record<string, Json> } | null;
  return (
    <div data-section={section.id}>
      {layers.map((L, i) => {
        const commit = (f: Field, v: Json, unit?: string | null) => {
          if (f.id === "material") return void ctx.edit("part.material", { parts: [L.part], choice: v });
          if (f.id === "thickness") return void ctx.edit("part.edit", { part: L.part, changes: { thickness: v && typeof v === "object" ? v : { value: v, unit } } });
          return void ctx.edit("part.edit", { part: L.part, changes: { [f.id]: v } });
        };
        return (
          <FieldLine key={L.part} className="tc-layer">
            {L.fields.map((f, k) => (
              <FieldControl
                key={f.id}
                field={f}
                label={k === 0 ? `${tx(L.name)} · ${tx(f.label)}` : i === 0 ? undefined : ""}
                grow={f.kind === "material"}
                onCommit={(v, u) => commit(f, v, u)}
                onPreview={f.id === "thickness" ? (v, u) => onLayer?.(i, typeof v === "number" ? v : null, u) : undefined}
              />
            ))}
          </FieldLine>
        );
      })}
      {(section.info ?? []).map((x, i) => (
        <InfoLine key={i}>{tx(x)}</InfoLine>
      ))}
      {add ? (
        <FieldLine>
          <AddButton onClick={() => void ctx.edit(add.method, add.params ?? {})}>{tx(add.label)}</AddButton>
        </FieldLine>
      ) : null}
    </div>
  );
}

/* ---------------------------------------------------------------- the real properties */

/** a property as the list shows it: the Card 1 form's (Txt label) or matter.properties' (core label) */
interface PropView {
  name: string;
  label: string;
  value: number | null;
  unit: string;
  tier: string | null;
  source: Txt | null;
}
const PROP_NAMES = ["conductivity", "specific_heat", "density", "melting_point", "expansion", "youngs_modulus", "poisson_ratio", "yield_strength", "emissivity", "resistivity", "viscosity", "displacement_energy"];
const TIER_WORD: Record<string, "matter.tier.measured" | "matter.tier.derived" | "matter.tier.mixed" | "matter.tier.estimated" | "matter.tier.class" | "matter.tier.na"> = {
  measured: "matter.tier.measured",
  derived: "matter.tier.derived",
  mixed: "matter.tier.mixed",
  estimated: "matter.tier.estimated",
  class: "matter.tier.class",
  "n/a": "matter.tier.na",
};

/**
 * The material's properties with their sources, in place under the material line (MatterDetail's data):
 * "Replace a property with your own measurement" opens the properties the model reads (the form's own
 * list), "All properties" every one the core has for this part (matter.properties). Each row: its name,
 * its value in a box (Enter or leaving it states it: part.property), its unit, and where it comes from
 * (the catalogue's tier word; "yours" for a value the person gave, with "back to the catalogue's value").
 * The core's own source sentence is the row's title.
 */
function Properties({ part, section, ctx }: { part: string; section: Section; ctx: CardCtx }) {
  const { tx, t } = useSettings();
  const [open, setOpen] = useState(false);
  const [every, setEvery] = useState<PropView[] | "loading" | null>(null);
  const info = section.info ?? [];
  const line = info.find((x) => x.key === "part.properties.line");
  // "Replace a property with your own measurement": only once the part has a material (A5)
  const link = (section.properties ?? []).length ? info.find((x) => x.key === "part.property.own") : undefined;
  const rest = info.filter((x) => x !== line && x.key !== "part.property.own");
  const nameOf = (name: string, given: string) => (PROP_NAMES.includes(name) ? t(`thought.prop.${name}` as "thought.prop.density") : given);
  const short: PropView[] = (section.properties ?? []).map((p) => ({ name: p.name, label: nameOf(p.name, tx(p.label)), value: p.value, unit: p.unit, tier: p.tier, source: p.source }));
  const loadAll = async () => {
    setEvery((e) => (Array.isArray(e) ? e : "loading"));
    try {
      const r = await api.call<{ properties: { name: string; label?: string; value?: number | null; unit?: string; tier?: string | null; source?: Txt | null }[] }>("matter.properties", { body: part });
      setEvery(r.properties.map((p) => ({ name: p.name, label: nameOf(p.name, p.label ?? p.name), value: p.value ?? null, unit: p.unit ?? "", tier: p.tier ?? null, source: p.source ?? null })));
    } catch {
      setEvery(null);
    }
  };
  const send = async (name: string, value: number | null) => {
    await ctx.edit("part.property", { part, name, value });
    if (every) await loadAll();
  };
  const list = Array.isArray(every) ? every : short;
  return (
    <>
      {line || link ? (
        <InfoLine>
          {line ? <Said t={line} /> : null}{" "}
          {link ? (
            <InfoLink className="tc-props-open" onClick={() => setOpen((o) => !o)}>
              {tx(link)}
            </InfoLink>
          ) : null}
        </InfoLine>
      ) : null}
      {open ? (
        <div className="tc-props" data-section="properties">
          {list.map((p) => (
            <PropRow key={p.name} p={p} onSend={(v) => void send(p.name, v)} />
          ))}
          <InfoLine>
            {every === "loading" ? (
              t("thought.props.loading")
            ) : Array.isArray(every) ? (
              <InfoLink className="tc-props-fewer" onClick={() => setEvery(null)}>
                {t("thought.props.fewer")}
              </InfoLink>
            ) : (
              <InfoLink className="tc-props-all" onClick={() => void loadAll()}>
                {t("thought.props.all")}
              </InfoLink>
            )}
          </InfoLine>
          {rest.map((x, k) => (
            <InfoLine key={k}>
              <Said t={x} />
            </InfoLine>
          ))}
        </div>
      ) : null}
    </>
  );
}

/** one property: name, value (a box), unit, where it comes from; a person's own with the way back */
function PropRow({ p, onSend }: { p: PropView; onSend(v: number | null): void }) {
  const { t, tx, locale } = useSettings();
  const shown = p.value === null ? "" : numText(+p.value.toPrecision(5), locale);
  const [text, setText] = useState(shown);
  const editing = useRef(false);
  useEffect(() => {
    if (!editing.current) setText(shown);
  }, [shown]);
  const stated = p.tier === "stated";
  const send = () => {
    editing.current = false;
    if (text === shown) return;
    const v = parseNumberWithUnit(text, []).value;
    if (v !== null) onSend(v);
    else setText(shown);
  };
  return (
    <div className={`tc-prop ${stated ? "is-yours" : ""}`} data-prop={p.name}>
      <span className="tc-prop-name" title={p.source ? tx(p.source) : undefined}>
        {p.label}
      </span>
      <NumberBox
        value={text}
        unit={unitLabel(p.unit)}
        label={p.label}
        placeholder={p.value === null ? "–" : undefined}
        onText={(s) => {
          editing.current = true;
          setText(s);
        }}
        onBlur={send}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            e.stopPropagation();
            send();
          } else if (e.key === "Escape") {
            editing.current = false;
            setText(shown);
          }
        }}
      />
      <span className="tc-prop-from">{stated ? t("thought.props.yours") : p.tier && TIER_WORD[p.tier] ? t(TIER_WORD[p.tier]) : t("matter.tier.none")}</span>
      {stated ? (
        <InfoLink className="tc-props-back" onClick={() => onSend(null)}>
          {t("thought.props.back")}
        </InfoLink>
      ) : (
        <span />
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- remove */

/**
 * "Remove this part" (the form's own words), quiet at the end of the placement line. Pressed, it asks the
 * service what else the removal changes (part.remove {dry_run}: consequences {head, items}) and says it,
 * with Remove / Keep. A dry run that does not answer leaves the app's own question ("Remove Hücre B?").
 */
function RemovePart({ part, ctx, words }: { part: string; ctx: CardCtx; words: Txt | null }) {
  const { t, tx } = useSettings();
  const [asking, setAsking] = useState<{ head: Txt | null; items: Txt[] } | null>(null);
  const ask = async () => {
    // the dry run carries the open row like every edit (0793ed9): nothing is written, the row stays
    const r = (await ctx.ask("part.remove", { part, dry_run: true })) as { consequences?: { head?: Txt; items?: Txt[] } } | null;
    setAsking({ head: r?.consequences?.head ?? null, items: r?.consequences?.items ?? [] });
  };
  if (!asking)
    return (
      <span className="tc-line-end tc-remove">
        <InfoLink onClick={() => void ask()}>{words ? tx(words) : t("thought.remove.part")}</InfoLink>
      </span>
    );
  return (
    <p className="tc-foot tc-ask" role="alert">
      <span>
        {asking.head && asking.items.length ? (
          <>
            <Said t={asking.head} />{" "}
            {asking.items.map((x, i) => (
              <span key={i}>
                <Said t={x} />{" "}
              </span>
            ))}
          </>
        ) : asking.head ? (
          <Said t={asking.head} />
        ) : (
          t("thought.remove.ask", { name: part })
        )}
      </span>
      <Pill plain autoFocus onClick={() => void ctx.edit("part.remove", { part })}>
        {t("thought.remove.yes")}
      </Pill>
      <Pill
        plain
        onClick={(e) => {
          // Keep: back on the link that asked, so Escape still closes the row (not Back)
          const row = (e.currentTarget as HTMLElement).closest(".tc-item");
          setAsking(null);
          requestAnimationFrame(() => row?.querySelector<HTMLElement>(".tc-remove .tc-link")?.focus());
        }}
      >
        {t("thought.remove.keep")}
      </Pill>
    </p>
  );
}

/* ---------------------------------------------------------------- contacts */

interface ContactEntry {
  id: string;
  /** the service's line for it: the resistance that ACTS and who carries it (contact.line.carried / .follows / .none) */
  line: Txt | null;
  between: [string, string];
  /** cm² */
  area: number;
  /** m²K/W, null: perfect contact */
  value: number | null;
  unit: string;
  available: boolean;
  why_not: Txt | null;
  help: Txt | null;
}

/**
 * every contact: "Hücre A ↔ Bariyer AB", its area dim, its own resistance at the right (empty: none);
 * the sentences that bind every resistance under the list, and a field that cannot take one says why
 */
function ContactsBody({ row, ctx }: RowBodyProps) {
  const { tx } = useSettings();
  const section = row.form?.sections.find((s) => s.id === "contacts") ?? null;
  const entries: ContactEntry[] = section
    ? (section.fields ?? []).map((f) => {
        const x = f as Field & { between?: [string, string]; area?: { value: number; unit: string } };
        const acting = (row.contacts ?? []).find((c) => c.id === f.id);
        return { id: f.id, line: (acting?.line as Txt | undefined) ?? (f.label?.key?.startsWith("contact.line") ? f.label : null), between: x.between ?? ["", ""], area: x.area?.value ?? 0, value: typeof f.value === "number" ? f.value : null, unit: f.unit ?? "m2K/W", available: f.available !== false, why_not: f.why_not ?? null, help: f.help ?? null };
      })
    : (row.contacts ?? []).map((c) => ({ id: c.id, line: (c.line as Txt | undefined) ?? null, between: c.between, area: c.area_m2 * 1e4, value: c.resistance?.value ?? null, unit: "m2K/W", available: true, why_not: null, help: null }));
  const perPart = row.form?.sections.find((s) => s.id === "per_part") ?? null;
  return (
    <div className="tc-contacts" data-section="contacts">
      {entries.map((c) => (
        <Contact key={c.id} c={c} ctx={ctx} />
      ))}
      {(section?.info ?? []).map((x, i) => (
        <InfoLine key={i} className="tc-contacts-said">
          {tx(x)}
        </InfoLine>
      ))}
      {/* one value for all the contacts of a part (contact.set {part, resistance}) */}
      {perPart && (perPart.fields ?? []).length ? (
        <div data-section="per_part" className="tc-contacts-per">
          <Divider />
          {perPart.label ? <span className="tc-field-label">{tx(perPart.label)}</span> : null}
          {(perPart.fields ?? []).map((f) => (
            <PerPartContact key={f.id} field={f} ctx={ctx} />
          ))}
          {(perPart.info ?? []).map((x, i) => (
            <InfoLine key={i} className="tc-contacts-said">
              {tx(x)}
            </InfoLine>
          ))}
        </div>
      ) : null}
    </div>
  );
}

/** under a part's row: the parts it overlaps */
function OverlapLine({ parts }: { parts: string[] }) {
  const { t } = useSettings();
  return <p className="tc-why tc-row-said">{t("thought.part.overlaps", { parts: parts.join(", ") })}</p>;
}

/** one part's resistance for every contact it has (the per_part section) */
function PerPartContact({ field: f, ctx }: { field: Field; ctx: CardCtx }) {
  const { t, tx, locale } = useSettings();
  const part = String((f as Field & { part?: string }).part ?? f.id.replace(/^part:/, ""));
  const value = f.value && typeof f.value === "object" && !Array.isArray(f.value) ? (f.value as { value?: Json }).value : f.value;
  const shown = typeof value === "number" ? numText(value, locale) : "";
  const [text, setText] = useState(shown);
  useEffect(() => setText(shown), [shown]);
  const [escaped, setEscaped] = useState(false);
  const unit = f.unit ?? "m2K/W";
  const send = () => {
    if (text === shown) return;
    const v = parseNumberWithUnit(text, []).value;
    if (text.trim() && v === null) return;
    void ctx.edit("contact.set", { part, resistance: text.trim() ? { value: v, unit } : null });
  };
  return (
    <div className="tc-contact tc-contact-per" data-field={f.id} title={f.why_not ? tx(f.why_not) : undefined}>
      <span className="tc-contact-line-per">
        {tx(f.label)}
        {f.available === false && f.why_not ? <span className="tc-contact-why">{tx(f.why_not)}</span> : null}
      </span>
      <NumberBox
        value={text}
        placeholder={t("thought.contacts.none")}
        unit={unitText(unit, locale)}
        label={tx(f.label)}
        onText={(s) => setText(s)}
        onKeyDown={(e) => {
          if (e.key === "Escape") setEscaped(true);
          if (e.key === "Enter") send();
        }}
        onFocus={() => setEscaped(false)}
        onBlur={() => (escaped ? setText(shown) : send())}
      />
    </div>
  );
}

function Contact({ c, ctx }: { c: ContactEntry; ctx: CardCtx }) {
  const { t, tx, locale } = useSettings();
  const shown = c.value !== null ? numText(c.value, locale) : "";
  const [text, setText] = useState(shown);
  const [escaped, setEscaped] = useState(false);
  const pair = t("thought.contact.between", { a: c.between[0], b: c.between[1] });
  const send = () => {
    if (text === shown) return;
    const v = parseNumberWithUnit(text, []).value;
    if (text.trim() && v === null) return;
    void ctx.edit("contact.set", { between: c.between, resistance: text.trim() ? { value: v, unit: c.unit } : null });
  };
  return (
    <div className="tc-contact" title={c.why_not ? tx(c.why_not) : undefined}>
      <span className="tc-contact-line">
        {c.line ? (
          <Said t={c.line} />
        ) : (
          <>
            {pair}{" "}
            <span className="tc-contact-area">
              <span className="tc-num">{localeNumber(c.area, locale)}</span> {unitText("cm2", locale)}
            </span>
          </>
        )}
        {!c.available && c.why_not ? <span className="tc-contact-why">{tx(c.why_not)}</span> : null}
      </span>
      <NumberBox
        value={text}
        placeholder={t("thought.contacts.none")}
        unit={unitText(c.unit, locale)}
        label={`${t("thought.contacts.resistance")}: ${pair}`}
        onText={(s) => setText(s)}
        onKeyDown={(e) => {
          if (e.key === "Escape") setEscaped(true);
          if (e.key === "Enter") send();
        }}
        onFocus={() => setEscaped(false)}
        onBlur={() => (escaped ? setText(shown) : send())}
      />
    </div>
  );
}

/* ---------------------------------------------------------------- a part from a file */

interface PartFileLook {
  file: string;
  name: string;
  needs_unit: boolean;
  units: string[];
  unit: { declared: string | null; stated: string | null };
  solids: { name: string; size_mm: number[]; volume_cm3: number; faces: number }[];
  shared: { between: string[]; area_mm2: number }[];
  words?: Txt;
}

/** the file picked on "+ Part from a file", until it is added or let go: one at a time, the card's own */
let picked: { path: string } | null = null;
const pickedListeners = new Set<() => void>();
function setPicked(p: { path: string } | null) {
  picked = p;
  pickedListeners.forEach((f) => f());
}

async function pickPartFile(t: (key: MessageKey) => string) {
  const path = await api.transport.pickOpen({
    title: t("thought.part_file.pick"),
    name: t("thought.part_file.files"),
    extensions: ["step", "stp", "brep", "brp"],
  });
  if (path) setPicked({ path });
}

/**
 * What the picked file holds, before anything is added (geometry.part_file_look): each solid's size in mm
 * and volume as OpenCASCADE measured them, the unit the file declares (a BREP asks for one), the faces its
 * solids share. "Add" writes it (part.add_file); nothing is written by looking.
 */
/** "+ Part" pressed: which kind of part, until one is picked or it is let go */
let choosing = false;
const choosingListeners = new Set<() => void>();
function setChoosing(v: boolean) {
  choosing = v;
  choosingListeners.forEach((f) => f());
}

/** what kind of part: one shape, a part built on its own screen, a file */
function ChoosePart({ ctx }: { ctx: CardCtx }) {
  const { t } = useSettings();
  const flow = useFlow();
  const [on, setOn] = useState(choosing);
  useEffect(() => {
    const f = () => setOn(choosing);
    choosingListeners.add(f);
    return () => {
      choosingListeners.delete(f);
      choosing = false;
    };
  }, []);
  if (!on) return null;
  const pick = (f: () => void) => () => {
    setChoosing(false);
    f();
  };
  return (
    <div
      className="ps-choose"
      role="group"
      aria-label={t("part.choose.title")}
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        e.preventDefault();
        e.stopPropagation();
        setChoosing(false);
      }}
    >
      <InfoLine>{t("part.choose.title")}</InfoLine>
      <div className="ps-choose-tiles">
        <button type="button" data-choose="shape" autoFocus onClick={pick(() => void ctx.edit("part.add", { shape: "box", name: defaultName("box", takenNames(ctx), t) }))}>
          <Icon name="box" />
          <span>
            {t("part.choose.shape")}
            <br />
            <small>{t("part.choose.shape.note")}</small>
          </span>
        </button>
        <button type="button" data-choose="screen" onClick={pick(() => openPartScreen(flow, null))}>
          <Icon name="move" />
          <span>
            {t("part.screen.open")}
            <br />
            <small>{t("part.screen.open.note")}</small>
          </span>
        </button>
        <button type="button" data-choose="file" onClick={pick(() => void pickPartFile(t))}>
          <Icon name="file" />
          <span>
            {t("part.choose.file")}
            <br />
            <small>{t("part.choose.file.note")}</small>
          </span>
        </button>
      </div>
      <InfoLink onClick={() => setChoosing(false)}>{t("part.choose.close")}</InfoLink>
    </div>
  );
}

/** the open part on the part screen: a plain shape to build on, or a part made of steps */
function OpenOnScreen({ part }: { part: string }) {
  const { t } = useSettings();
  const flow = useFlow();
  return (
    <FieldLine className="tc-part-screen">
      <InfoLink onClick={() => openPartScreen(flow, part)}>{t("part.screen.edit")}</InfoLink>
    </FieldLine>
  );
}

function PartFilePanel({ ctx }: { ctx: CardCtx }) {
  const [file, setFile] = useState(picked);
  useEffect(() => {
    const f = () => setFile(picked);
    pickedListeners.add(f);
    return () => void pickedListeners.delete(f);
  }, []);
  // a new file is a new look: nothing chosen for one file (a BREP's unit) carries over to the next
  return file ? <PartFileLookView key={file.path} ctx={ctx} file={file} /> : null;
}

/** a BREP's unit: asked before anything is measured, and changeable after (the sizes follow it) */
function UnitPills({ look, unit, setUnit }: { look: PartFileLook; unit: string | null; setUnit: (u: string) => void }) {
  const { t } = useSettings();
  return (
    <FieldLine>
      <span>{t("thought.part_file.brep_unit")}</span>
      {look.units.map((u) => (
        <Pill key={u} plain pressed={unit === u} onClick={() => setUnit(u)}>
          {u}
        </Pill>
      ))}
    </FieldLine>
  );
}

function PartFileLookView({ ctx, file }: { ctx: CardCtx; file: { path: string } }) {
  const { t, tx, locale } = useSettings();
  const [unit, setUnit] = useState<string | null>(null);
  const [look, setLook] = useState<PartFileLook | null>(null);
  const [refusal, setRefusal] = useState<Txt | null>(null);
  useEffect(() => {
    setLook(null);
    setRefusal(null);
    if (!file) return;
    let live = true;
    api
      .call<PartFileLook>("geometry.part_file_look", { path: file.path, ...(unit ? { unit } : {}) })
      .then((r) => live && setLook(r))
      .catch((e: unknown) => {
        const said = (e as { data?: { text?: Txt } } | null)?.data?.text ?? null;
        if (live) setRefusal(said ?? ({ key: null, text: String((e as Error)?.message ?? e), source: "app" } as unknown as Txt));
      });
    return () => {
      live = false;
    };
  }, [file, unit]);
  if (!file) return null;
  // four figures: OpenCASCADE's box carries a tolerance in its last digits (60.0002 mm for a 60 mm edge)
  const n = (v: number) => localeNumber(Number(v.toPrecision(4)), locale as Locale);
  const one = look && look.solids.length === 1 ? look.solids[0] : null;
  return (
    <div className="tc-part-file" role="group" aria-label={t("thought.part_file.add")}>
      <InfoLine>{file.path}</InfoLine>
      {refusal ? (
        <p className="tc-refusal" role="alert">
          {tx(refusal)}
        </p>
      ) : !look ? (
        <InfoLine>{t("thought.part_file.reading")}</InfoLine>
      ) : look.needs_unit ? (
        <UnitPills look={look} unit={unit} setUnit={setUnit} />
      ) : (
        <>
          {look.units.length ? <UnitPills look={look} unit={unit} setUnit={setUnit} /> : null}
          {one ? (
            <InfoLine>
              {t("thought.part_file.one", {
                x: n(one.size_mm[0]),
                y: n(one.size_mm[1]),
                z: n(one.size_mm[2]),
                volume: n(one.volume_cm3),
                faces: one.faces,
              })}
            </InfoLine>
          ) : (
            <InfoLine>{t("thought.part_file.several", { count: look.solids.length, names: look.solids.map((s) => s.name).join(", ") })}</InfoLine>
          )}
          {look.unit.declared ? <InfoLine>{t("thought.part_file.declared", { unit: look.unit.declared })}</InfoLine> : null}
          {look.solids.length > 1
            ? look.shared.length
              ? look.shared.map((s) => <InfoLine key={s.between.join("|")}>{t("thought.part_file.shared", { between: s.between.join(" – "), area: n(s.area_mm2) })}</InfoLine>)
              : <InfoLine>{t("thought.part_file.none_shared")}</InfoLine>
            : null}
          {look.words ? <Assumption><Said t={look.words} /></Assumption> : null}
        </>
      )}
      <FieldLine>
        <AddButton
          onClick={() => {
            if (!look || look.needs_unit) return;
            const path = file.path;
            setPicked(null);
            void ctx.edit("part.add_file", { path, ...(unit ? { unit } : {}) });
          }}
          why={!look || look.needs_unit ? t("thought.part_file.reading") : undefined}
        >
          {t("thought.part_file.confirm")}
        </AddButton>
        <InfoLink onClick={() => setPicked(null)}>{t("thought.part_file.cancel")}</InfoLink>
      </FieldLine>
    </div>
  );
}

registerCard("system", {
  built: true,
  bodies: { part: PartBody, contacts: ContactsBody },
  // the contacts row opens only when parts touch
  opens: (row) => row.kind !== "contacts" || (row.contacts ?? []).length > 0,
  boldArgs: ["material"],
  dividerBefore: (row) => row.kind === "contacts",
  // one "+ Part": layered is a shape of the part, not a second button (decided 1 Dec)
  addFilter: (entry) => entry.id === "part",
  rename: (row, ctx) =>
    row.kind === "part"
      ? {
          text: partOf(row),
          label: "",
          commit: (name) => void ctx.edit("part.edit", { part: partOf(row), changes: { name } }, { open: { row: `part:${name}`, section: null } }),
        }
      : null,
  // left out on purpose: the name is the open head's (F2); the first moment keeps to shape, size, material
  // and start (the mockup), the placement comes after; a part with no material yet shares none
  onPurpose: (row, ctx) => {
    const args = (row.line?.args ?? {}) as Record<string, Json>;
    const bare = !args.material || args.material_key === "part.material.none";
    return ["shape.name", ...(ctx.firstMoment ? ["place"] : []), ...(bare ? ["material.same_as"] : [])];
  },
  // what the service found in the geometry (parts that overlap), said as the card's own lines
  below: (ctx) => (
    <>
      {(ctx.card.findings ?? []).map((f) => (
        <Assumption key={f.id}>
          <Said t={f.text} />
        </Assumption>
      ))}
      <PartFilePanel ctx={ctx} />
      <ChoosePart ctx={ctx} />
    </>
  ),
  under: (row) => (row.kind === "part" && row.overlaps?.length ? <OverlapLine parts={row.overlaps} /> : null),
  // + Part: which kind. One shape is a box with the service's defaults (part.add with no size), its shape
  // changed in the row; a file is picked here, and what it holds is shown under the rows before "Add"
  onAdd: () => setChoosing(true),
  // the first moment: one part, no material yet, never closed (a one-part study has every placement pill)
  firstMoment: (card, closed) => {
    const parts = card.rows.filter((r) => r.kind === "part");
    const p = parts[0];
    const args = (p?.line?.args ?? {}) as Record<string, Json>;
    // no material: the line says "no material yet" by its key (part.material.none)
    const bare = !args.material || args.material_key === "part.material.none";
    return parts.length === 1 && !closed.has(p.id) && bare;
  },
  // a new study opens on its first part: a 10 cm box named in the window's language, its row open
  firstEdit: (r, say) => {
    const sys = r.flow.cards.find((c) => c.id === "system");
    if (r.flow.opened_as !== "new" || sys?.reached || r.card.rows.some((x) => x.kind === "part")) return null;
    return { method: "part.add", params: { shape: "box", name: say.t("thought.part.name.box", { n: 1 }) } };
  },
});
