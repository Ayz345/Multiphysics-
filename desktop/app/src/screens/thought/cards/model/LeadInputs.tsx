/**
 * The rest of an open phenomenon (model2.html ?seviye under the levels; model.html ?uzman):
 *
 *   PartsPick   "which parts" as toggle pills, when the phenomenon can live on some parts only;
 *               a part it is not on reads "<part> · none", faint
 *   LeadInputs  the 2-4 lead inputs as fields, a default said as an assumption in its label
 *               ("Specific heat (from the material)"), the service's sentence on what they decide,
 *               and "Other n settings" as an in-place link that shows the rest under them
 */
import { useState } from "react";
import type { Json, Txt } from "../../../../api/types";
import { useSettings } from "../../../../app/settings";
import { localeNumber, unitText } from "../../../../i18n/text";
import { Field as FieldBox, FieldLine, InfoLine, InfoLink, Pill, PillSet } from "../../../../ui/thought";
import { FieldControl, SectionView } from "../../FieldControl";
import type { Field } from "../../types";
import "./model.css";

export interface PartsPickProps {
  /** every part it could live on, in the system's order */
  parts: string[];
  /** the parts it is on now */
  on: string[];
  onChange(next: string[]): void;
  /** the label over the pills (the service's words); default "Which parts" */
  label?: string;
}

export function PartsPick({ parts, on, onChange, label }: PartsPickProps) {
  const { t } = useSettings();
  const set = new Set(on);
  return (
    <FieldLine>
      <FieldBox label={label ?? t("thought.model.parts")} full fieldId="parts">
        <PillSet>
          {parts.map((p) => {
            const lit = set.has(p);
            return (
              <Pill
                key={p}
                plain
                pressed={lit}
                muted={!lit}
                // the last part stays: a phenomenon on no part is removed from its row, not here
                onClick={() => (lit ? set.size > 1 && onChange(on.filter((x) => x !== p)) : onChange(parts.filter((x) => x === p || set.has(x))))}
              >
                {lit ? p : t("thought.model.parts.off", { part: p })}
              </Pill>
            );
          })}
        </PillSet>
      </FieldBox>
    </FieldLine>
  );
}

type PerPart = Record<string, { value: number; unit: string } | null>;
/** a lead input this card shows but does not change (a material's property: the System card's) */
const readOnly = (f: Field) => f.kind === ("per_part" as Field["kind"]) || (f as { editable?: boolean }).editable === false;

/**
 * A value shown, not edited: the box's look without its input. A property that differs between the
 * parts shows one box per value, each with the parts it holds for.
 */
function ReadOnlyField({ field, label }: { field: Field; label: string }) {
  const { locale } = useSettings();
  const per = ((field as { per_part?: PerPart }).per_part ?? null) as PerPart | null;
  const groups: { text: string; unit: string; parts: string[] }[] = [];
  if (per) {
    for (const [part, v] of Object.entries(per)) {
      if (!v || typeof v.value !== "number") continue;
      const text = localeNumber(v.value, locale);
      const g = groups.find((x) => x.text === text && x.unit === v.unit);
      if (g) g.parts.push(part);
      else groups.push({ text, unit: v.unit, parts: [part] });
    }
  } else if (typeof field.value === "number") groups.push({ text: localeNumber(field.value, locale), unit: field.unit ?? "", parts: [] });
  if (!groups.length) return null;
  return (
    <FieldBox label={label} fieldId={field.id}>
      <span className="tc-m-readonly-set">
        {groups.map((g, i) => (
          <span key={i} className="tc-m-readonly-one">
            <span className="tc-box tc-box--num tc-m-readonly" role="text" aria-label={`${label}: ${g.text} ${unitText(g.unit, locale)}${groups.length > 1 ? `, ${g.parts.join(", ")}` : ""}`}>
              {g.text}
              {g.unit ? <em className="tc-box-unit">{unitText(g.unit, locale)}</em> : null}
            </span>
            {groups.length > 1 ? <small className="tc-m-readonly-parts">{g.parts.join(", ")}</small> : null}
          </span>
        ))}
      </span>
    </FieldBox>
  );
}

export interface LeadInputsProps {
  /** the 2-4 lead inputs */
  lead: Field[];
  /** the other settings, shown in place on "Other n settings" */
  others: Field[];
  /** how many other settings there are, as the service counts them; true: some, count not said */
  more?: number | true;
  /** the service's counted words for them ("6 other settings"); its count wins */
  moreText?: Txt | null;
  /** the service's sentence on what these inputs decide */
  note?: Txt | null;
  onCommit(field: Field, value: Json, unit?: string | null): void;
  /** "Other n settings" asked: the card may read the rest (a `section: "other"` read) */
  onMore?(): void;
  /** "Change it on the System card": the material's numbers are the System card's (that part, open) */
  onMaterial?(part: string): void;
  autoFocus?: string;
}

export function LeadInputs({ lead, others, more, moreText, note, onCommit, onMore, onMaterial, autoFocus }: LeadInputsProps) {
  const { t, tx, locale } = useSettings();
  // how heat passes between touching parts: computed, said one line per contact
  const contacts = lead.filter((f) => Array.isArray((f as { per_contact?: unknown }).per_contact));
  // the material's numbers, shown for information: one plain line, not boxes (A9)
  const shown = lead.filter((f) => readOnly(f) && !contacts.includes(f));
  const typed = lead.filter((f) => !readOnly(f));
  const matterWords = (f: Field, i: number) => {
    const per = ((f as { per_part?: PerPart }).per_part ?? null) as PerPart | null;
    const groups: { text: string; parts: string[] }[] = [];
    for (const [part, v] of per ? Object.entries(per) : [["", typeof f.value === "number" ? { value: f.value, unit: f.unit ?? "" } : null] as const]) {
      if (!v || typeof v.value !== "number") continue;
      const text = `${localeNumber(v.value, locale)}${v.unit ? ` ${unitText(v.unit, locale)}` : ""}`;
      const g = groups.find((x) => x.text === text);
      if (g) g.parts.push(part);
      else groups.push({ text, parts: [part] });
    }
    const name = tx(f.label);
    const label = i ? name.toLocaleLowerCase(locale === "tr" ? "tr-TR" : "en-US") : name;
    return `${label} ${groups.map((g) => (groups.length > 1 ? `${g.text} (${g.parts.join(", ")})` : g.text)).join(" / ")}`;
  };
  const firstPart = (() => {
    for (const f of shown) {
      const per = (f as { per_part?: PerPart }).per_part;
      if (per) return Object.keys(per)[0] ?? null;
    }
    return null;
  })();
  const [all, setAll] = useState(false);
  // the service's own count ("{count} other settings") wins over the fields it has sent so far
  const said = typeof moreText?.args?.count === "number" ? moreText.args.count : null;
  const count = said ?? (typeof more === "number" ? more : others.length);
  const any = count > 0 || more === true;
  // where a value the person did not give comes from, said in its label (a material's is always its material's)
  const from = (f: Field): string | null =>
    f.from === "material" ? t("thought.model.lead.from.material") : !f.assumed ? null : f.from === "catalogue" ? t("thought.model.lead.from.catalogue") : f.from === "default" ? t("thought.model.lead.from.default") : null;
  const labelOf = (f: Field) => {
    const w = from(f);
    return w ? `${tx(f.label)} (${w})` : tx(f.label);
  };
  const words = all ? t("thought.model.lead.fewer") : moreText ? tx(moreText) : !count ? t("thought.model.lead.more") : count === 1 ? t("thought.model.lead.more.one") : t("thought.model.lead.more.other", { count });
  // a link only when there is something to show in place; the service's count alone is said, quietly
  const link = !any ? null : others.length || onMore ? (
    <InfoLink
      onClick={() => {
        if (!all) onMore?.();
        setAll((x) => !x);
      }}
    >
      {words}
    </InfoLink>
  ) : (
    <span className="tc-dim">{words}</span>
  );
  const control = (f: Field, focus?: boolean) =>
    readOnly(f) ? <ReadOnlyField key={f.id} field={f} label={labelOf(f)} /> : <FieldControl key={f.id} field={f} label={labelOf(f)} onCommit={(v, u) => onCommit(f, v, u)} autoFocus={focus} />;
  // SectionView: one line of fields, and a field's help (the core's Param.help) beside it while it has focus
  const draw = (f: Field) => control(f, autoFocus === f.id);
  return (
    <div>
      {typed.length ? <SectionView section={{ id: "lead", fields: typed }} onCommit={onCommit} render={draw} /> : null}
      {shown.length ? (
        <InfoLine className="tc-m-material">
          {shown.map(matterWords).join(", ")} · {t("thought.model.lead.from.material")}
          {onMaterial && firstPart ? (
            <>
              {" · "}
              <InfoLink onClick={() => onMaterial(firstPart)}>{t("thought.model.lead.change")}</InfoLink>
            </>
          ) : null}
        </InfoLine>
      ) : null}
      {contacts.map((f) => {
        const per = ((f as { per_contact?: { between: string[]; line?: Txt | null }[] }).per_contact ?? []).filter((c) => c.line);
        const head = (f as { line?: Txt | null }).line ?? null;
        return (
          <div key={f.id} data-field={f.id} className="tc-m-contacts">
            <InfoLine>
              {tx(f.label)}
              {head ? <> · {tx(head)}</> : null}
            </InfoLine>
            {per.map((c, k) => (
              <InfoLine key={k} className="tc-m-contact">
                {tx(c.line)}
              </InfoLine>
            ))}
          </div>
        );
      })}
      {(note && !shown.length) || link ? (
        <InfoLine>
          {note && !shown.length ? tx(note) : null}
          {note && !shown.length && link ? " " : null}
          {link}
        </InfoLine>
      ) : null}
      {all && others.length ? (
        <FieldLine className="tc-m-others">{others.map((f) => control(f))}</FieldLine>
      ) : null}
    </div>
  );
}
