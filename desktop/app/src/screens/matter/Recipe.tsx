/**
 * A3 "Define it myself": a recipe. Rows of a substance (a name or a formula)
 * and an amount; the density (blank: worked out from the parts), the phase,
 * and "keep it in my catalogue" (which needs a name).
 *
 * Underneath, the live reading: a pause in typing asks matter.preview what
 * matter.set would make of the recipe, on a copy - nothing is written, not the
 * study, not the catalogue. The reading is shown in the basis typed in (mass %
 * or mole %) with the other beside it, each labelled, and the density marked
 * stated or worked out. A refusal is shown under the field it is about.
 * Continue writes the recipe (matter.set) with its name and the catalogue
 * switch; Esc leaves the part exactly as it was, "not answered" included.
 */
import { forwardRef, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import { api, Refused, type Flow, type Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { Switch } from "../../components";
import { fmt, substanceNames, type LibraryMaterial, type MatterChoice, type Materials } from "./materials";

/** matter.preview's reading (cards.schema.json `reading`) */
interface Reading {
  composition: { name: string; formula: string; molar_mass_g_mol: number; mole_percent: number; mass_percent: number }[];
  composition_labels: { mole_percent: Txt; mass_percent: Txt };
  density: { g_cm3: number | null; stated: boolean; words: Txt };
  phase?: string | null;
  describe_text?: Txt;
}
interface Preview {
  ok: boolean;
  refusal: Txt | null;
  code?: string | null;
  note: Txt | null;
  reading: Reading | null;
  empty: boolean;
}

/** service.settings: where the person's materials catalogue lives, and that the old app shares it */
interface CatalogPlace {
  path: string;
  shared_with_old_app: boolean;
  shared_words: Txt | null;
}
let catalogPlace: Promise<CatalogPlace | null> | null = null;
function useCatalogPlace(): CatalogPlace | null {
  const [c, setC] = useState<CatalogPlace | null>(null);
  useEffect(() => {
    catalogPlace ??= api.call<{ materials_catalog: CatalogPlace }>("service.settings").then(
      (r) => r.materials_catalog ?? null,
      () => {
        catalogPlace = null;
        return null;
      },
    );
    let live = true;
    void catalogPlace.then((v) => live && setC(v));
    return () => {
      live = false;
    };
  }, []);
  return c;
}

export interface RecipeHandle {
  submit(): void;
  cancel(): Promise<void>;
  addSubstance(name: string): void;
}

interface Props {
  /** the parts it fills; the first one carries the live reading */
  bodies: string[];
  /** the part's value when the recipe opened */
  initial: MatterChoice | null;
  /** the library material it starts from, when the part had one */
  fromLibrary: LibraryMaterial | null;
  materials: Materials | null;
  onNewSubstance(): void;
  onDone(choice: MatterChoice, label: string): void;
}

interface Row {
  id: number;
  name: string;
  amount: string;
}

type Field = string; // row:<id>:name | row:<id>:amount | total | density | phase | name | general
type Phase = "" | "solid" | "liquid" | "gas";

let rowSeq = 0;
const row = (name = "", amount = ""): Row => ({ id: ++rowSeq, name, amount });

function pct(x: number): string {
  return String(+x.toPrecision(5));
}

function start(initial: MatterChoice | null, lib: LibraryMaterial | null): { rows: Row[]; basis: "mass" | "mole"; density: string; from: string | null } {
  if (initial?.source === "custom" && initial.components?.length) {
    // the study keeps mole fractions of 1
    const sum = initial.components.reduce((s, [, x]) => s + x, 0) || 1;
    return {
      rows: initial.components.map(([n, x]) => row(n, pct((100 * x) / sum))),
      basis: "mole",
      density: initial.density ? String(initial.density) : "",
      from: null,
    };
  }
  if (lib) {
    // the library's parts as percentages, whatever they add up to (a pure substance is [[name, 1]])
    const sum = lib.components.reduce((s0, [, x]) => s0 + x, 0) || 1;
    return {
      rows: lib.components.map(([n, x]) => row(n, pct((100 * x) / sum))),
      basis: lib.basis,
      density: lib.density_stated && lib.density_g_cm3 ? String(lib.density_g_cm3) : "",
      from: lib.name,
    };
  }
  return { rows: [row(), row()], basis: "mass", density: "", from: null };
}

function num(s: string): number | string {
  const v = Number(s.replace(/%/g, "").replace(",", ".").trim());
  return Number.isFinite(v) && s.trim() !== "" ? v : s.trim();
}

/** which field a refusal is about, from the service's own key or words */
function fieldOf(text: Txt, rows: Row[]): Field {
  switch (text.key) {
    case "matter.mix.total":
      return "total";
    case "matter.mix.density":
    case "matter.mix.density_zero":
      return "density";
    case "matter.mix.name_held":
    case "matter.mix.catalog_other":
      return "name";
    case "matter.mix.empty":
      return "general";
    default:
      break;
  }
  // "<name>: ..." - the row named first (an amount, or the core's lookup of a formula)
  const lead = text.text.split(":")[0]?.trim();
  const hit = rows.find((r) => r.name.trim() && r.name.trim() === lead);
  if (hit) return text.key === "matter.mix.amount" || text.key === "matter.mix.amount_zero" ? `row:${hit.id}:amount` : `row:${hit.id}:name`;
  if (text.from?.includes("state_phase")) return "phase";
  if (text.from?.startsWith("g4materials")) return "name";
  return "general";
}

export const Recipe = forwardRef<RecipeHandle, Props>(function Recipe({ bodies, initial, fromLibrary, materials, onNewSubstance, onDone }, ref) {
  const flow = useFlow();
  const { t, tx, locale } = useSettings();
  const first = useMemo(() => start(initial, fromLibrary), []); // eslint-disable-line react-hooks/exhaustive-deps
  const [rows, setRows] = useState<Row[]>(first.rows);
  const [basis, setBasis] = useState<"mass" | "mole">(first.basis);
  const [density, setDensity] = useState(first.density);
  const [phase, setPhase] = useState<Phase>("");
  const [name, setName] = useState("");
  const [keep, setKeep] = useState(false);
  const [refusal, setRefusal] = useState<{ field: Field; text: string } | null>(null);
  const [read, setRead] = useState<{ key: string; reading: Reading; note: Txt | null } | null>(null);
  const [sending, setSending] = useState(false);
  const sent = useRef<string | null>(null);
  const from = first.from;
  const target = bodies[0];
  const names = useMemo(() => substanceNames(materials), [materials]);
  const listId = `mt-subs-${target?.replace(/\W+/g, "-")}`;
  const place = useCatalogPlace();

  const build = (final: boolean): MatterChoice => {
    const c: MatterChoice = {
      source: "custom",
      components: rows.filter((r) => r.name.trim()).map((r) => [r.name.trim(), num(r.amount) as number]),
      basis,
      density: density.trim() ? (num(density) as number) : null,
    };
    if (phase) c.phase = phase;
    if (from) c.from = from;
    if (final && name.trim()) {
      c.name = name.trim();
      if (keep) c.keep_in_catalog = true;
    }
    return c;
  };
  const key = JSON.stringify(build(false));
  const total = rows.reduce((s, r) => {
    const v = num(r.amount);
    return typeof v === "number" ? s + v : s;
  }, 0);

  /* ---------------- live: a pause asks matter.preview; nothing is written while typing */
  const send = async (choice: MatterChoice, k: string) => {
    sent.current = k;
    setSending(true);
    try {
      const p = await api.call<Preview>("matter.preview", { body: target, choice });
      if (sent.current !== k) return;
      if (p.ok && p.reading) {
        setRead({ key: k, reading: p.reading, note: p.note ?? null });
        setRefusal(null);
      } else {
        setRead(null);
        if (p.refusal) setRefusal({ field: fieldOf(p.refusal, rows), text: tx(p.refusal) });
      }
    } catch (e) {
      if (sent.current === k) {
        setRead(null);
        if (e instanceof Refused) setRefusal({ field: fieldOf(e.text, rows), text: tx(e.text) });
      }
    } finally {
      if (sent.current === k) setSending(false);
    }
  };
  useEffect(() => {
    // a row still without its amount is not sent yet: the service would only say so
    if (!target || !rows.some((r) => r.name.trim()) || rows.some((r) => r.name.trim() && !r.amount.trim()) || key === sent.current) return;
    const id = window.setTimeout(() => void send(JSON.parse(key), key), 650);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, target]);

  const label = () => name.trim() || t("matter.own_mix");

  useImperativeHandle(ref, () => ({
    submit: async () => {
      if (flow.busy) return;
      const c = build(true);
      if (!c.components?.length) {
        setRefusal({ field: "general", text: t("matter.recipe.need_part") });
        return;
      }
      if (keep && !name.trim()) {
        setRefusal({ field: "name", text: t("matter.recipe.keep.needs_name") });
        document.getElementById("mt-name")?.focus();
        return;
      }
      const named = !!c.name;
      try {
        await flow.geometry(async () => {
          let r = await api.call<{ flow: Flow }>("matter.set", { body: bodies[0], choice: c });
          for (const b of bodies.slice(1)) r = await api.call<{ flow: Flow }>("matter.set", { body: b, choice: named ? { source: "mine", name: c.name } : c });
          return r;
        });
        onDone(named ? { ...c } : c, label());
      } catch (e) {
        if (e instanceof Refused) setRefusal({ field: fieldOf(e.text, rows), text: tx(e.text) });
      }
    },
    cancel: async () => {
      // nothing was written while typing (matter.preview): the part is exactly as it was
      sent.current = null;
    },
    addSubstance: (n: string) => {
      setRows((rs) => {
        const empty = rs.find((r) => !r.name.trim());
        const next = empty ? rs.map((r) => (r === empty ? { ...r, name: n } : r)) : [...rs, row(n, "")];
        const id = (empty ?? next[next.length - 1]).id;
        window.setTimeout(() => document.getElementById(`mt-amt-${id}`)?.focus(), 40);
        return next;
      });
    },
  }));

  const err = (f: Field) => (refusal && refusal.field === f ? refusal.text : null);
  const edit = (id: number, patch: Partial<Row>) => setRows((rs) => rs.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  const reading = read && read.key === key ? read.reading : null;
  // the basis typed in first, the other beside it
  const cols: ("mass_percent" | "mole_percent")[] = basis === "mass" ? ["mass_percent", "mole_percent"] : ["mole_percent", "mass_percent"];

  return (
    <div className="mt-recipe">
      <div className="mt-basis">
        <span className="mt-label">{t("matter.recipe.amounts")}</span>
        <div className="segmented" role="radiogroup" aria-label={t("matter.recipe.amounts")}>
          {(["mass", "mole"] as const).map((b) => (
            <button key={b} type="button" role="radio" aria-checked={basis === b} className={`seg ${basis === b ? "is-on" : ""}`} onClick={() => setBasis(b)}>
              {t(b === "mass" ? "matter.recipe.by_mass" : "matter.recipe.by_mole")}
            </button>
          ))}
        </div>
      </div>

      <datalist id={listId}>
        {names.map((n) => (
          <option key={n.name} value={n.name} label={[n.formula, n.density !== null ? `${fmt(n.density, locale)} g/cm³` : null, n.phase ? t(`matter.phase.${n.phase}` as "matter.phase.solid") : null].filter(Boolean).join(" · ")} />
        ))}
      </datalist>
      <ul className="mt-rows">
        {rows.map((r, i) => (
          <li key={r.id} className="mt-rrow">
            <div className={`mt-rfield ${err(`row:${r.id}:name`) ? "has-error" : ""}`}>
              <input
                id={`mt-sub-${r.id}`}
                className="text-input mt-sub"
                list={listId}
                value={r.name}
                placeholder={t("matter.recipe.substance")}
                aria-label={t("matter.recipe.substance_n", { n: i + 1 })}
                spellCheck={false}
                autoComplete="off"
                autoFocus={i === 0 && !r.name}
                aria-invalid={!!err(`row:${r.id}:name`) || undefined}
                onChange={(e) => edit(r.id, { name: e.target.value })}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    document.getElementById(`mt-amt-${r.id}`)?.focus();
                  }
                }}
              />
            </div>
            <div className={`mt-afield ${err(`row:${r.id}:amount`) ? "has-error" : ""}`}>
              <input
                id={`mt-amt-${r.id}`}
                className="text-input mt-amt num"
                inputMode="decimal"
                value={r.amount}
                aria-label={t("matter.recipe.amount_n", { n: i + 1 })}
                autoComplete="off"
                aria-invalid={!!err(`row:${r.id}:amount`) || undefined}
                onChange={(e) => edit(r.id, { amount: e.target.value })}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && i < rows.length - 1) {
                    e.preventDefault();
                    document.getElementById(`mt-sub-${rows[i + 1].id}`)?.focus();
                  }
                }}
              />
              <span className="mt-pct" aria-hidden="true">
                %
              </span>
            </div>
            <button type="button" className="mt-x" aria-label={t("matter.recipe.remove", { n: i + 1 })} onClick={() => setRows((rs) => (rs.length > 1 ? rs.filter((x) => x.id !== r.id) : [row()]))}>
              <svg width="10" height="10" viewBox="0 0 11 11" stroke="currentColor" strokeWidth="1.2" aria-hidden="true">
                <path d="M2 2 L9 9 M9 2 L2 9" strokeLinecap="round" />
              </svg>
            </button>
            {err(`row:${r.id}:name`) || err(`row:${r.id}:amount`) ? (
              <p className="refusal mt-rrow-err" role="alert">
                {err(`row:${r.id}:name`) ?? err(`row:${r.id}:amount`)}
              </p>
            ) : null}
          </li>
        ))}
      </ul>
      <div className="mt-rows-foot">
        <button
          type="button"
          className="mt-link"
          onClick={() => {
            const r = row();
            setRows((rs) => [...rs, r]);
            window.setTimeout(() => document.getElementById(`mt-sub-${r.id}`)?.focus(), 40);
          }}
        >
          + {t("matter.recipe.add_row")}
        </button>
        <button type="button" className="mt-link" onClick={onNewSubstance}>
          {t("matter.recipe.new_substance")}
        </button>
        <span className={`mt-total num ${Math.abs(total - 100) < 0.01 ? "is-whole" : ""}`}>{t("matter.recipe.total", { n: +total.toFixed(3) })}</span>
      </div>
      {err("total") ? (
        <p className="refusal" role="alert">
          {err("total")}
        </p>
      ) : null}

      <div className="mt-props">
        <div className={`mt-prop ${err("density") ? "has-error" : ""}`}>
          <label className="mt-label" htmlFor="mt-density">
            {t("matter.recipe.density")}
          </label>
          <div className="nu-box mt-density-box">
            <input id="mt-density" className="nu-input num" inputMode="decimal" value={density} placeholder={t("matter.recipe.density_auto")} autoComplete="off" onChange={(e) => setDensity(e.target.value)} />
            <span className="nu-unit">g/cm³</span>
          </div>
          {err("density") ? (
            <p className="refusal" role="alert">
              {err("density")}
            </p>
          ) : null}
        </div>
        <div className={`mt-prop ${err("phase") ? "has-error" : ""}`}>
          <span className="mt-label">{t("matter.recipe.phase")}</span>
          <div className="segmented" role="radiogroup" aria-label={t("matter.recipe.phase")}>
            {(["", "solid", "liquid", "gas"] as Phase[]).map((p) => (
              <button key={p || "auto"} type="button" role="radio" aria-checked={phase === p} className={`seg ${phase === p ? "is-on" : ""}`} onClick={() => setPhase(p)}>
                {t(p ? (`matter.phase.${p}` as const) : "matter.phase.auto")}
              </button>
            ))}
          </div>
          {err("phase") ? (
            <p className="refusal" role="alert">
              {err("phase")}
            </p>
          ) : null}
        </div>
      </div>

      <div className="mt-reading" aria-live="polite">
        <span className="mt-label">{t("matter.recipe.reads_as")}</span>
        {reading ? (
          <>
            <table className="mt-read-table">
              <thead>
                <tr>
                  <th scope="col">
                    <span className="sr-only">{t("matter.recipe.substance")}</span>
                  </th>
                  {cols.map((c, i) => (
                    <th key={c} scope="col" className={i ? "is-other" : "is-typed"}>
                      {tx(reading.composition_labels[c])}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {reading.composition.map((p) => (
                  <tr key={p.name}>
                    <th scope="row">
                      {p.name}
                      {p.formula && p.formula !== p.name ? <span className="mt-read-f"> {p.formula}</span> : null}
                    </th>
                    {cols.map((c, i) => (
                      <td key={c} className={`num ${i ? "is-other" : "is-typed"}`}>
                        {fmt(p[c], locale, 4)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-read-density">
              <span className="num">{reading.density.g_cm3 !== null ? `${fmt(reading.density.g_cm3, locale, 4)} g/cm³` : "–"}</span>
              <span className={`mt-read-tag ${reading.density.stated ? "is-stated" : ""}`}>{tx(reading.density.words)}</span>
            </p>
            {read?.note ? <p className="mt-read-note">{tx(read.note)}</p> : null}
          </>
        ) : refusal ? (
          <span className="mt-reading-none">{t("matter.recipe.reads_not")}</span>
        ) : sending || (rows.some((r) => r.name.trim()) && key !== sent.current) ? (
          <span className="mt-reading-none">{t("matter.recipe.reading")}</span>
        ) : (
          <span className="mt-reading-none">{t("matter.recipe.reads_empty")}</span>
        )}
      </div>
      {err("general") ? (
        <p className="refusal" role="alert">
          {err("general")}
        </p>
      ) : null}

      <div className="mt-keep">
        <Switch
          id="mt-keep"
          checked={keep}
          onChange={(v) => {
            setKeep(v);
            if (v) window.setTimeout(() => document.getElementById("mt-name")?.focus(), 40);
          }}
          label={t("matter.recipe.keep")}
          hint={keep || name ? undefined : t("matter.recipe.keep.hint")}
        />
        {place?.shared_with_old_app ? (
          <p className="mt-keep-shared" title={[place.shared_words ? tx(place.shared_words) : "", place.path].filter(Boolean).join("\n")}>
            {t("matter.recipe.keep.shared", { file: place.path })}
          </p>
        ) : null}
        {keep || name ? (
          <div className={`field ${err("name") ? "has-error" : ""}`}>
            <label htmlFor="mt-name" className="sr-only">
              {t("matter.recipe.name")}
            </label>
            <input id="mt-name" className="text-input mt-name" value={name} placeholder={t("matter.recipe.name")} autoComplete="off" spellCheck={false} maxLength={60} onChange={(e) => setName(e.target.value)} />
            {err("name") ? (
              <p className="refusal" role="alert">
                {err("name")}
              </p>
            ) : keep && !name.trim() ? (
              <p className="nu-hint">{t("matter.recipe.keep.needs_name")}</p>
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
});
