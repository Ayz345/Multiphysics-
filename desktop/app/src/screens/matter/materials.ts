/**
 * What the matter screens read from the service: the material library and
 * "my materials" (catalog.materials), and the matter of each body as
 * geometry.scene gives it. Everything shown is the service's; the only
 * app-side choices are the order of the six most likely materials and the
 * one-word class of a library category.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { materialName } from "../../i18n/materials";
import type { Locale } from "../../api/types";
import { api, type Json, type SceneBody, type Txt } from "../../api";
import type { MessageKey } from "../../i18n";

export interface LibraryMaterial {
  /** the catalogue id (0793ed9): the name a part.material choice takes */
  id?: string;
  name: string;
  category: string;
  phase: string | null;
  density_g_cm3: number | null;
  density_stated: boolean;
  basis: "mass" | "mole";
  components: [string, number][];
  /** the components' substance ids, in order (ca23999) */
  component_ids?: string[];
  note: Txt | null;
  measured: { name: string; value: number; unit: string }[];
}

export interface MineMaterial {
  name: string;
  where: "catalog" | "study" | "both";
  colour: string | null;
  digest: string | null;
  used_by: string[];
  differs: boolean;
  /* since fc30808 */
  density_g_cm3?: number | null;
  density_stated?: boolean;
  phase?: string | null;
}

/** catalog.materials substances_library: the core's molecule library a recipe row can name */
export interface LibrarySubstance {
  name: string;
  formula: string;
  phase: string | null;
  density_g_cm3: number | null;
  molar_mass_g_mol: number | null;
  enriched: boolean;
  enrichment: string | null;
  note: Txt | null;
}

export interface Substance {
  name: string;
  formula: string;
  density_g_cm3: number;
  phase: string;
}

export interface Materials {
  library: LibraryMaterial[];
  categories: string[];
  substances: Substance[];
  mine: MineMaterial[];
  catalog: { path: string | null; found: boolean; problem: Txt | null };
  substances_library?: LibrarySubstance[];
}

/** A matter choice as matter.set and the A3 cards carry it (cards.schema.json matter_choice). */
export interface MatterChoice {
  source: "library" | "substance" | "mine" | "custom" | "empty";
  name?: string;
  components?: [string, number][];
  density?: number | null;
  basis?: "mole" | "mass";
  phase?: "solid" | "liquid" | "gas" | null;
  keep_in_catalog?: boolean;
  colour?: string | null;
  from?: string | null;
}

/** geometry.scene body.matter */
export interface BodyMatter {
  label: string | null;
  named_material: string | null;
  components: [string, number][];
  density_g_cm3: number | null;
  density_stated: boolean;
  phase: string | null;
  describe: string;
  stated: Record<string, { value: Json; source: string }>;
}

export function matterOf(b: SceneBody | null | undefined): BodyMatter | null {
  return (b?.matter as unknown as BodyMatter | null) ?? null;
}

/** One row of the picker: a library material or one of mine. */
export interface Pick {
  kind: "library" | "mine";
  name: string;
  /** the catalogue id where the service gives one */
  id?: string;
  density: number | null;
  /** one-word class key */
  cls: MessageKey;
  colour?: string | null;
  phase?: string | null;
}

const CLASS_OF_CATEGORY: Record<string, MessageKey> = {
  "Water and coolants": "matter.class.coolant",
  Fuels: "matter.class.fuel",
  Structural: "matter.class.structural",
  "Moderators and reflectors": "matter.class.moderator",
  "Absorbers and shielding": "matter.class.shielding",
  Gases: "matter.class.gas",
  "Organics and detectors": "matter.class.detector",
};

export function classOf(m: LibraryMaterial): MessageKey {
  return CLASS_OF_CATEGORY[m.category] ?? (m.phase === "gas" ? "matter.class.gas" : m.phase === "liquid" ? "matter.class.liquid" : "matter.class.solid");
}

export function libraryPick(m: LibraryMaterial): Pick {
  return { kind: "library", name: m.name, id: m.id, density: m.density_g_cm3, cls: classOf(m) };
}

export function minePick(m: MineMaterial): Pick {
  // my materials carry their density and phase now; the one word says it is mine
  return { kind: "mine", name: m.name, density: m.density_g_cm3 ?? null, cls: "matter.class.mine", colour: m.colour, phase: m.phase ?? null };
}

/** what the picker would choose for a row */
export function choiceOf(p: Pick): MatterChoice {
  return p.kind === "mine" ? { source: "mine", name: p.name } : { source: "library", name: p.name };
}

/** the common ones, when nothing in the study says otherwise */
const COMMON = ["316 stainless steel", "Aluminium 6061", "Copper", "Carbon steel", "Light water", "Air"];

/**
 * The six most likely materials for a part: what the part's own name finds in
 * the library ("Water", "Graphite", "Fuel"), what this study already uses,
 * my materials, then the common ones.
 */
export function likely(all: Materials, bodies: SceneBody[], byName: LibraryMaterial[], n = 6): Pick[] {
  const out: Pick[] = [];
  const seen = new Set<string>();
  const lib = new Map(all.library.map((m) => [m.name, m]));
  const mine = new Map(all.mine.map((m) => [m.name, m]));
  const add = (p: Pick | null) => {
    if (!p || seen.has(p.kind + p.name) || out.length >= n) return;
    seen.add(p.kind + p.name);
    out.push(p);
  };
  for (const m of byName.slice(0, 3)) add(libraryPick(m));
  for (const b of bodies) {
    const mt = matterOf(b);
    if (!mt) continue;
    if (mt.named_material && mine.has(mt.named_material)) add(minePick(mine.get(mt.named_material)!));
    else if (mt.label && lib.has(mt.label)) add(libraryPick(lib.get(mt.label)!));
  }
  for (const m of all.mine) add(minePick(m));
  for (const name of COMMON) if (lib.has(name)) add(libraryPick(lib.get(name)!));
  for (const m of all.library) add(libraryPick(m));
  return out;
}

/**
 * What a recipe row can name: the core's substance library (catalog.materials
 * substances_library: name, formula, phase, density), the study's own
 * substances, and the parts of the library materials. The library's first.
 */
export interface SubstanceHint {
  name: string;
  formula: string | null;
  density: number | null;
  phase: string | null;
}
export function substanceNames(all: Materials | null): SubstanceHint[] {
  if (!all) return [];
  const out = new Map<string, SubstanceHint>();
  for (const m of all.substances_library ?? []) out.set(m.name, { name: m.name, formula: m.formula || null, density: m.density_g_cm3, phase: m.phase });
  for (const m of all.substances) if (!out.has(m.name)) out.set(m.name, { name: m.name, formula: m.formula || null, density: m.density_g_cm3, phase: m.phase });
  const rest: string[] = [];
  for (const m of all.library) for (const [c] of m.components) if (!out.has(c)) rest.push(c);
  const lib = [...out.values()].sort((a, b) => a.name.localeCompare(b.name));
  return [...lib, ...[...new Set(rest)].sort((a, b) => a.localeCompare(b)).map((name) => ({ name, formula: null, density: null, phase: null }))];
}

/* ------------------------------------------------------------ the catalog, read once per screen */

type Load<T> = { status: "loading" } | { status: "ready"; data: T } | { status: "error"; message: string };

export function useMaterials(): [Load<Materials>, () => void] {
  const [s, setS] = useState<Load<Materials>>({ status: "loading" });
  const load = useCallback(async () => {
    // read again quietly when there is a list already (after a mix was kept)
    setS((p) => (p.status === "ready" ? p : { status: "loading" }));
    try {
      const data = await api.call<Materials>("catalog.materials", {});
      setS({ status: "ready", data });
    } catch (e) {
      setS({ status: "error", message: e instanceof Error ? e.message : String(e) });
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);
  return [s, load];
}

/** catalog.materials with a query (the service searches as the old panel did); debounced */
export function useSearch(query: string): Load<Materials> | null {
  const [s, setS] = useState<Load<Materials> | null>(null);
  const seq = useRef(0);
  useEffect(() => {
    const q = query.trim();
    if (!q) {
      setS(null);
      return;
    }
    const n = ++seq.current;
    const id = window.setTimeout(async () => {
      try {
        const data = await api.call<Materials>("catalog.materials", { query: q });
        if (n === seq.current) setS({ status: "ready", data });
      } catch (e) {
        if (n === seq.current) setS({ status: "error", message: e instanceof Error ? e.message : String(e) });
      }
    }, 140);
    return () => window.clearTimeout(id);
  }, [query]);
  return s;
}

/** the library entries a part's name finds ("Water" finds water), or none */
export function useNameHits(body: string | null): LibraryMaterial[] {
  const [hits, setHits] = useState<LibraryMaterial[]>([]);
  useEffect(() => {
    setHits([]);
    if (!body) return;
    const word = body.replace(/[\d_\-]+/g, " ").trim();
    if (word.length < 3) return;
    let live = true;
    void api.call<Materials>("catalog.materials", { query: word }).then(
      (r) => {
        // a query that filters nothing says nothing about the part
        if (live && r.library.length && r.library.length < 12) setHits(r.library);
      },
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [body]);
  return hits;
}

/* ------------------------------------------------------------ numbers */

export function fmt(n: number | null | undefined, locale: string, digits = 3): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return "–";
  const a = Math.abs(n);
  const loc = locale === "tr" ? "tr-TR" : "en-US";
  if (a !== 0 && (a < 0.001 || a >= 1e6)) {
    const [m, e] = n.toExponential(Math.max(0, digits - 1)).split("e");
    return `${new Intl.NumberFormat(loc, { maximumSignificantDigits: digits }).format(Number(m))}e${Number(e)}`;
  }
  return new Intl.NumberFormat(loc, { maximumSignificantDigits: Math.max(digits, a >= 100 ? 4 : digits) }).format(n);
}

/** what a part is made of, in a few words, from its current card value and the scene (a catalogue material in the window's language) */
export function shortMatter(value: MatterChoice | null, b: SceneBody | null, locale: Locale = "en"): { label: string | null; own: boolean; empty: boolean } {
  if (!value) return { label: null, own: false, empty: false };
  if (value.source === "empty") return { label: null, own: false, empty: true };
  if (value.name) return { label: value.source === "library" ? materialName(value.name, value.name, locale) : value.name, own: value.source === "mine", empty: false };
  const mt = matterOf(b);
  return { label: mt?.label ?? null, own: true, empty: false };
}
