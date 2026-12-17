/**
 * Card 1, "Not in the list: describe your own": A3's recipe in place, inside the open part (one
 * sub-section; the part's other fields stay). Rows of a substance (a name or a formula, the catalogue's
 * substances offered as it is typed) and its amount in percent, by mass or by count; the density
 * (blank: worked out) and the phase; the live reading (matter.preview on a copy: nothing is written while
 * typing); a name and "keep it in my catalogue". "Use it" writes it (part.material {parts, choice});
 * a refusal stands under the field it is about. "+ a substance of my own" adds one to the study
 * (matter.new_substance) and puts it in a row. The logic and the calls are screens/matter's (Recipe,
 * NewSubstance); the look is the thought cards' (fields, pills, one line of help).
 */
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { api, Refused, type Txt } from "../../../api";
import { useSettings } from "../../../app/settings";
import { AddButton, Field as FieldBox, FieldLine, InfoLine, InfoLink, NumberBox, Pill, Segmented, TextBox } from "../../../ui/thought";
import { fmt, substanceNames, useMaterials, type LibraryMaterial, type MatterChoice } from "../../matter/materials";
import { materialName, substanceId, substanceName } from "../../../i18n/materials";
import type { CardCtx } from "../cards";

interface Reading {
  composition: { id?: string; name: string; formula: string; mole_percent: number; mass_percent: number }[];
  density: { g_cm3: number | null; stated: boolean; words: Txt };
}
interface Preview {
  ok: boolean;
  refusal: Txt | null;
  note: Txt | null;
  reading: Reading | null;
}
interface Row {
  id: number;
  name: string;
  amount: string;
}
type Phase = "" | "solid" | "liquid" | "gas";

let seq = 0;
const blank = (name = "", amount = ""): Row => ({ id: ++seq, name, amount });
const num = (s: string): number | string => {
  const v = Number(s.replace(/%/g, "").replace(",", ".").trim());
  return Number.isFinite(v) && s.trim() !== "" ? v : s.trim();
};

/** which field a refusal is about, from the service's own key or words (Recipe's rule) */
function fieldOf(text: Txt, rows: Row[]): string {
  switch (text.key) {
    case "matter.mix.total":
    case "matter.mix.empty":
      return "rows";
    case "matter.mix.density":
    case "matter.mix.density_zero":
      return "density";
    case "matter.mix.name_held":
    case "matter.mix.catalog_other":
      return "name";
    default:
      break;
  }
  const lead = text.text.split(":")[0]?.trim();
  const hit = rows.find((r) => r.name.trim() && r.name.trim() === lead);
  if (hit) return `row:${hit.id}`;
  if (text.from?.includes("state_phase")) return "phase";
  if (text.from?.startsWith("g4materials")) return "name";
  return "rows";
}

export function OwnMaterial({ part, ctx, first, from, onClose }: { part: string; ctx: CardCtx; first: string; from?: string | null; onClose(): void }) {
  const { t, tx, locale } = useSettings();
  const [mats, reload] = useMaterials();
  const names = useMemo(() => substanceNames(mats.status === "ready" ? mats.data : null), [mats]);
  const [rows, setRows] = useState<Row[]>(() => [blank(first), blank()]);
  const [basis, setBasis] = useState<"mass" | "mole">("mass");
  const [density, setDensity] = useState("");
  const [phase, setPhase] = useState<Phase>("");
  const [name, setName] = useState("");
  const [keep, setKeep] = useState(false);
  const [refusal, setRefusal] = useState<{ field: string; text: string } | null>(null);
  const [read, setRead] = useState<{ key: string; reading: Reading; note: Txt | null } | null>(null);
  const [newSub, setNewSub] = useState(false);
  const sent = useRef<string | null>(null);
  const listId = `tc-subs-${part.replace(/\W+/g, "-")}`;
  // "Start from <the chosen material>'s recipe": the part's catalogue material, its parts as rows to edit
  // as a copy (Recipe's start from a library material; the copy keeps `from`)
  const lib = mats.status === "ready" && from ? (mats.data.library.find((m) => (m.id ?? m.name) === from || m.name === from) ?? null) : null;
  const [startedFrom, setStartedFrom] = useState<string | null>(null);
  const startFrom = (m: LibraryMaterial) => {
    const sum = m.components.reduce((s0, [, x]) => s0 + x, 0) || 1;
    setRows(m.components.map(([n, x], i) => blank(substanceName(m.component_ids?.[i] ?? n, n, locale), String(+((100 * x) / sum).toPrecision(5)))));
    setBasis(m.basis);
    setDensity(m.density_stated && m.density_g_cm3 ? String(m.density_g_cm3) : "");
    setStartedFrom(m.name);
  };

  const build = (final: boolean): MatterChoice => {
    const c: MatterChoice = {
      source: "custom",
      components: rows.filter((r) => r.name.trim()).map((r) => [substanceId(r.name, locale), num(r.amount) as number]),
      basis,
      density: density.trim() ? (num(density) as number) : null,
    };
    if (phase) c.phase = phase;
    if (startedFrom) c.from = startedFrom;
    if (final && name.trim()) {
      c.name = name.trim();
      if (keep) c.keep_in_catalog = true;
    }
    return c;
  };
  const key = JSON.stringify(build(false));
  const total = rows.reduce((s, r) => (typeof num(r.amount) === "number" ? s + (num(r.amount) as number) : s), 0);

  // a pause in typing asks matter.preview on a copy; a row still without its amount is not sent
  useEffect(() => {
    if (!rows.some((r) => r.name.trim()) || rows.some((r) => r.name.trim() && !r.amount.trim()) || key === sent.current) return;
    const id = window.setTimeout(async () => {
      sent.current = key;
      try {
        const p = await api.call<Preview>("matter.preview", { body: part, choice: JSON.parse(key) });
        if (sent.current !== key) return;
        if (p.ok && p.reading) {
          setRead({ key, reading: p.reading, note: p.note ?? null });
          setRefusal(null);
        } else {
          setRead(null);
          if (p.refusal) setRefusal({ field: fieldOf(p.refusal, rows), text: tx(p.refusal) });
        }
      } catch (e) {
        if (sent.current === key && e instanceof Refused) setRefusal({ field: fieldOf(e.text, rows), text: tx(e.text) });
      }
    }, 650);
    return () => window.clearTimeout(id);
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps

  const use = async () => {
    const c = build(true);
    if (!c.components?.length) return setRefusal({ field: "rows", text: t("matter.recipe.need_part") });
    if (keep && !name.trim()) return setRefusal({ field: "name", text: t("matter.recipe.keep.needs_name") });
    const r = await ctx.edit("part.material", { parts: [part], choice: c });
    if (r?.refused) return setRefusal({ field: fieldOf(r.refused.text, rows), text: tx(r.refused.text) });
    if (r && keep) reload();
    if (r) onClose();
  };
  // Escape leaves the part as it was (nothing was written while typing); Enter in a box reads, not uses
  const keys = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      if (newSub) setNewSub(false);
      else onClose();
    } else if (e.key === "Enter" && (e.target as HTMLElement).tagName === "INPUT") {
      e.preventDefault();
      e.stopPropagation();
    }
  };
  const err = (f: string) =>
    refusal?.field === f ? (
      <p className="tc-refusal" role="alert">
        {refusal.text}
      </p>
    ) : null;
  const edit = (id: number, patch: Partial<Row>) => setRows((rs) => rs.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  const reading = read && read.key === key ? read.reading : null;
  const typed = basis === "mass" ? "mass_percent" : "mole_percent";

  return (
    <div className="tc-own" data-section="own" onKeyDown={keys}>
      <InfoLine style={{ marginTop: 0 }}>
        {t("matter.recipe.why")}
        {lib && startedFrom !== lib.name ? (
          <>
            {" "}
            <InfoLink onClick={() => startFrom(lib)}>{t("thought.material.start_from", { name: materialName(lib.id ?? lib.name, lib.name, locale) })}</InfoLink>
          </>
        ) : null}
      </InfoLine>
      <FieldLine>
        <FieldBox label={t("matter.recipe.amounts")} fieldId="basis">
          <Segmented options={[{ id: "mass", label: t("matter.recipe.by_mass") }, { id: "mole", label: t("matter.recipe.by_mole") }]} value={basis} onChange={setBasis} />
        </FieldBox>
      </FieldLine>
      <datalist id={listId}>
        {names.map((n) => (
          <option key={n.name} value={substanceName(n.name, n.name, locale)} label={[n.formula, n.density !== null ? `${fmt(n.density, locale)} g/cm³` : null].filter(Boolean).join(" · ")} />
        ))}
      </datalist>
      {rows.map((r, i) => (
        <span key={r.id} style={{ display: "contents" }}>
          <FieldLine>
            <FieldBox label={i ? "" : t("matter.recipe.substance")} grow fieldId={`row:${i}`}>
              <TextBox value={r.name} list={listId} autoFocus={i === 0 && !first} label={t("matter.recipe.substance_n", { n: i + 1 })} onChange={(s) => edit(r.id, { name: s })} />
            </FieldBox>
            <FieldBox label={i ? "" : "%"} fieldId={`amount:${i}`}>
              <NumberBox short value={r.amount} unit="%" label={t("matter.recipe.amount_n", { n: i + 1 })} autoFocus={i === 0 && !!first} onText={(s) => edit(r.id, { amount: s })} />
            </FieldBox>
            <FieldBox label="" fieldId={`remove:${i}`}>
              <Pill plain aria-label={t("matter.recipe.remove", { n: i + 1 })} onClick={() => setRows((rs) => (rs.length > 1 ? rs.filter((x) => x.id !== r.id) : [blank()]))}>
                ×
              </Pill>
            </FieldBox>
          </FieldLine>
          {err(`row:${r.id}`)}
        </span>
      ))}
      <FieldLine>
        <AddButton onClick={() => setRows((rs) => [...rs, blank()])}>{t("matter.recipe.add_row")}</AddButton>
        <AddButton onClick={() => setNewSub((x) => !x)}>{t("matter.recipe.new_substance")}</AddButton>
        <span className={`tc-dim tc-own-total ${Math.abs(total - 100) < 0.01 ? "is-whole" : ""}`}>{t("matter.recipe.total", { n: +total.toFixed(3) })}</span>
      </FieldLine>
      {err("rows")}
      {newSub ? (
        <NewSubstanceLine
          onCreated={(n) => {
            setNewSub(false);
            reload();
            setRows((rs) => {
              const empty = rs.find((x) => !x.name.trim());
              return empty ? rs.map((x) => (x === empty ? { ...x, name: n } : x)) : [...rs, blank(n)];
            });
          }}
        />
      ) : null}
      <FieldLine>
        <FieldBox label={t("matter.recipe.density")} fieldId="density">
          <NumberBox value={density} unit="g/cm³" placeholder={t("matter.recipe.density_auto")} onText={(s) => setDensity(s)} />
        </FieldBox>
        <FieldBox label={t("matter.recipe.phase")} fieldId="phase">
          <Segmented
            options={(["", "solid", "liquid", "gas"] as const).map((p) => ({ id: p || "auto", label: t(p ? (`matter.phase.${p}` as const) : "matter.phase.auto") }))}
            value={phase || "auto"}
            onChange={(id) => setPhase(id === "auto" ? "" : (id as Phase))}
          />
        </FieldBox>
      </FieldLine>
      {err("density")}
      {err("phase")}
      <InfoLine aria-live="polite">
        {t("matter.recipe.reads_as")}:{" "}
        {reading
          ? `${reading.composition.map((c) => `${substanceName(c.id, c.name, locale)} ${fmt(c[typed], locale, 3)} %`).join(" · ")}; ${reading.density.g_cm3 !== null ? `${fmt(reading.density.g_cm3, locale, 4)} g/cm³` : "–"} (${tx(reading.density.words)})`
          : refusal
            ? t("matter.recipe.reads_not")
            : rows.some((r) => r.name.trim())
              ? t("matter.recipe.reading")
              : t("matter.recipe.reads_empty")}
      </InfoLine>
      {read?.note && reading ? <InfoLine>{tx(read.note)}</InfoLine> : null}
      <FieldLine>
        <FieldBox label={t("matter.recipe.name")} grow fieldId="name">
          <TextBox value={name} placeholder={t("matter.own_mix")} onChange={setName} />
        </FieldBox>
        <FieldBox label="" fieldId="keep">
          <Pill plain pressed={keep} onClick={() => setKeep((k) => !k)}>
            {t("matter.recipe.keep")}
          </Pill>
        </FieldBox>
      </FieldLine>
      {err("name")}
      {keep && !name.trim() ? <InfoLine>{t("matter.recipe.keep.needs_name")}</InfoLine> : !keep ? <InfoLine>{t("matter.recipe.keep.hint")}</InfoLine> : null}
      <FieldLine>
        <AddButton onClick={() => void use()}>{t("matter.recipe.use")}</AddButton>
        <InfoLink onClick={onClose}>{t("matter.sub.cancel")}</InfoLink>
      </FieldLine>
    </div>
  );
}

/** "+ a substance of my own": name, formula, density, phase in one line (matter.new_substance) */
function NewSubstanceLine({ onCreated }: { onCreated(name: string): void }) {
  const { t, tx } = useSettings();
  const [name, setName] = useState("");
  const [formula, setFormula] = useState("");
  const [density, setDensity] = useState("");
  const [phase, setPhase] = useState<"solid" | "liquid" | "gas">("solid");
  // the isotopes: natural until opened ("El-A = percent", one per line), as NewSubstance had them
  const [iso, setIso] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const create = async () => {
    setRefusal(null);
    const d = Number(density.replace(",", "."));
    try {
      const r = await api.call<{ substance: { name: string } }>("matter.new_substance", {
        name: name.trim(),
        formula: formula.trim(),
        density: density.trim() && Number.isFinite(d) ? d : density.trim(),
        phase,
        ...(iso && iso.trim() ? { enrichment: iso } : {}),
      });
      onCreated(r.substance.name);
    } catch (e) {
      if (e instanceof Refused) setRefusal(tx(e.text));
      else setRefusal(e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <div data-section="new-substance">
      <InfoLine>{t("matter.sub.why")}</InfoLine>
      <FieldLine>
        <FieldBox label={t("matter.sub.name")} fieldId="sub:name">
          <TextBox value={name} placeholder={t("matter.sub.name.ph")} autoFocus onChange={setName} />
        </FieldBox>
        <FieldBox label={t("matter.sub.formula")} fieldId="sub:formula">
          <TextBox value={formula} placeholder="UO2" onChange={setFormula} />
        </FieldBox>
        <FieldBox label={t("matter.sub.density")} fieldId="sub:density">
          <NumberBox short value={density} unit="g/cm³" onText={(s) => setDensity(s)} />
        </FieldBox>
        <FieldBox label={t("matter.recipe.phase")} fieldId="sub:phase">
          <Segmented options={(["solid", "liquid", "gas"] as const).map((p) => ({ id: p, label: t(`matter.phase.${p}` as const) }))} value={phase} onChange={setPhase} />
        </FieldBox>
        <FieldBox label="" fieldId="sub:create">
          <AddButton onClick={() => void create()}>{t("matter.sub.create")}</AddButton>
        </FieldBox>
      </FieldLine>
      <InfoLine>
        {t("matter.sub.isotopes")}: {iso === null ? t("matter.sub.natural") : null}{" "}
        <InfoLink onClick={() => setIso((x) => (x === null ? "" : null))}>{iso === null ? t("matter.sub.isotopes.open") : t("matter.sub.natural")}</InfoLink>
      </InfoLine>
      {iso !== null ? (
        <>
          <textarea className="fx-table tc-iso" spellCheck={false} rows={3} value={iso} placeholder="U-235 = 4.95" aria-label={t("matter.sub.isotopes")} onChange={(e) => setIso(e.target.value)} />
          <InfoLine>{t("matter.sub.isotopes.hint")}</InfoLine>
        </>
      ) : null}
      {refusal ? (
        <p className="tc-refusal" role="alert">
          {refusal}
        </p>
      ) : null}
    </div>
  );
}
