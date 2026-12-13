/**
 * The thought cards on the in-memory mock (?api=mock): answered from the contract's fixtures,
 * protocol/fixtures/thought_*.json, read through the dev bridge (GET /fixtures/<file>, dev only).
 * A small state machine, not a service:
 *
 *   ?story=A (default) | B | C | K | P | Q   which story's fixtures (C coupled_study, K krusty_free_run,
 *                                   P 28_coupled_pin exist for the model card only; their other
 *                                   cards fall back to B)
 *   thought.card {card, open?}     the card's fixture; a row's form from the fixture that opens it.
 *                                  A part row no fixture opens borrows the open part's form, its
 *                                  values taken from the row's own line (system card only).
 *   an edit                        the card as it stands, with the few system edits a walk needs
 *                                  applied to the rows (size, start temperature, shape, material,
 *                                  a property, a contact's resistance, a part added or removed);
 *                                  every other edit returns the card unchanged, unless the card's
 *                                  own file answers its edits (registerMockEdit, registerMockForm:
 *                                  cards/effects.mock.ts).
 *
 * Nothing here is product data: it exists so the cards can be built and shot before the service
 * methods land. Lines are re-said from their English template (thoughtService.ts) with new args.
 */
import { api } from "../../api";
import { ServiceError, type Json, type Txt } from "../../api/types";
import { thoughtServiceEn } from "../../i18n/en/thoughtService";
import type { Contact, Field, Form, OpenRowRef, Row, ThoughtCard, ThoughtCardId, ThoughtFlow, ThoughtReply } from "./types";

type Story = "A" | "B" | "C" | "K" | "P" | "Q";
interface Fixture {
  _state?: string;
  request: { params: { card: ThoughtCardId; open?: OpenRowRef } };
  result: ThoughtReply;
}

const NUM: Record<ThoughtCardId, number> = { system: 1, effects: 2, question: 3, model: 4 };
/** the fixtures that open a row, per story and card (PROTOCOL.md "Thought cards") */
const OPENS: Record<string, string[]> = {
  A_1: ["system_open_part"],
  B_1: ["system_open_part", "system_open_contacts"],
  A_2: ["effects_open_time"],
  B_2: ["effects_open_time"],
  A_3: ["question_open_type"],
  B_3: ["question_open_goal", "question_open_type"],
  A_4: ["model_open_level"],
  // (thought_B_4_model_open_level was deleted on purpose in a service batch: not asked for)
  B_4: ["model_open_phenomenon"],
};
/** stories that exist for the model card only (shipped examples): its fixture, and those that open a row */
const MODEL_ONLY: Partial<Record<Story, { base: string; opens: string[] }>> = {
  C: { base: "thought_C_4_model_coupled", opens: ["thought_C_4_model_coupled_open_links"] },
  K: { base: "thought_K_4_model_krusty", opens: [] },
  P: { base: "thought_P_4_model_pin", opens: [] },
  // a question the model leaves open (the largest stress in a heated box): its fixture opens it
  Q: { base: "thought_Q_4_model_question", opens: ["thought_Q_4_model_question"] },
};

const clone = <T>(x: T): T => JSON.parse(JSON.stringify(x)) as T;

/** an English template filled from args, as the service would say it */
function say(key: string, args: Record<string, Json>): Txt {
  const tpl = thoughtServiceEn[key] ?? key;
  const text = tpl.replace(/\{(\w+)\}/g, (w, n: string) => (n in args ? (Array.isArray(args[n]) ? (args[n] as Json[]).join(", ") : String(args[n])) : w));
  return { key, text, source: "app", args };
}


class ThoughtMock {
  private story: Story;
  /** a part renamed by the last edit (its open row follows it) */
  private renamed: { from: string; to: string } | null = null;
  private files = new Map<string, Promise<Fixture>>();
  private cards = new Map<ThoughtCardId, ThoughtCard>();
  private forms = new Map<string, Form>();
  private flowNow: ThoughtFlow | null = null;
  private reached = new Set<ThoughtCardId>();

  constructor() {
    const s = new URLSearchParams(location.search).get("story");
    this.story = s === "B" || s === "C" || s === "K" || s === "P" || s === "Q" ? s : "A";
  }

  private file(name: string): Promise<Fixture> {
    let f = this.files.get(name);
    if (!f) {
      f = fetch(`/fixtures/${encodeURIComponent(name)}.json`).then((r) => {
        if (!r.ok) throw new ServiceError(`The mock has no fixture ${name} (thought cards are answered from fixtures in development only).`, "thought.card");
        return r.json() as Promise<Fixture>;
      });
      this.files.set(name, f);
    }
    return f;
  }

  private storyFor(_card: ThoughtCardId): "A" | "B" {
    return this.story === "A" ? "A" : "B";
  }

  private baseName(card: ThoughtCardId): string {
    const only = card === "model" ? MODEL_ONLY[this.story] : undefined;
    if (only) return only.base;
    return `thought_${this.storyFor(card)}_${NUM[card]}_${card}`;
  }

  /** the card as it stands in this mock study (its fixture the first time), and the forms its fixtures open */
  private async load(card: ThoughtCardId): Promise<ThoughtCard> {
    const have = this.cards.get(card);
    if (have) return have;
    const base = await this.file(this.baseName(card));
    const c = clone(base.result.card);
    for (const r of [...c.rows, ...(c.pending ?? [])]) r.form = null;
    {
      const only = card === "model" ? MODEL_ONLY[this.story] : undefined;
      const names = only ? only.opens : (OPENS[`${this.storyFor(card)}_${NUM[card]}`] ?? []).map((o) => `thought_${this.storyFor(card)}_${NUM[card]}_${o}`);
      for (const name of names) {
        try {
          const f = await this.file(name);
          const row = [...f.result.card.rows, ...(f.result.card.pending ?? [])].find((r) => r.id === f.request.params.open?.row);
          if (row?.form) this.forms.set(`${card}|${row.id}`, row.form);
        } catch {
          /* a missing open fixture leaves that row without a form */
        }
      }
    }
    this.cards.set(card, c);
    this.flowNow ??= clone(base.result.flow);
    return c;
  }

  private flowFor(card: ThoughtCardId): ThoughtFlow {
    const f = clone(this.flowNow!);
    this.reached.add(card);
    f.current = card;
    for (const r of f.rail) r.state = r.id === card ? "here" : this.reached.has(r.id as ThoughtCardId) ? "done" : "later";
    for (const c of f.cards) c.reached = this.reached.has(c.id);
    return replyHooks.reduce((x, h) => (h.flow ? h.flow(x) : x), f);
  }

  /** the reply: the card with the open row's form, and the flow */
  private reply(card: ThoughtCardId, c: ThoughtCard, open: OpenRowRef | null, extra: Partial<ThoughtReply> = {}): ThoughtReply {
    const out = clone(c);
    // a removal whose `open` names the row it removed answers with no row open (as the service does)
    const all = [...out.rows, ...(out.pending ?? [])];
    const at = open && all.some((r) => r.id === open.row) ? open : null;
    out.open = at ? { row: at.row, section: at.section ?? null } : null;
    for (const r of all) r.form = at && r.id === at.row ? this.formOf(card, r) : null;
    return replyHooks.reduce((x, h) => (h.reply ? h.reply(card, x) : x), { card: out, flow: this.flowFor(card), ...extra } as ThoughtReply);
  }

  private formOf(card: ThoughtCardId, r: Row): Form | null {
    const own = this.forms.get(`${card}|${r.id}`);
    if (own) return clone(own);
    // a row no fixture opens: the card's own mock makes its form (registerMockForm)
    const made = mockForms.get(card)?.(r, this.cards.get(card)!, [...this.forms.entries()].filter(([k]) => k.startsWith(`${card}|`)).map(([, f]) => f));
    if (made) {
      this.forms.set(`${card}|${r.id}`, made);
      return clone(made);
    }
    // a goal no fixture opens borrows the opened goal's form, its values from the goal itself
    if (card === "question" && r.kind === "goal" && r.goal) {
      const any = [...this.forms.entries()].find(([k]) => k.startsWith("question|goal:"));
      if (any) {
        const f = clone(any[1]);
        const g = r.goal as unknown as { quantity: string; where: string[]; which: string | null; when: string; limit: { sense?: string; value?: number } | null; forms: string[] };
        for (const x of f.sections.flatMap((sec) => sec.fields ?? [])) {
          if (x.id === "quantity") x.value = g.quantity;
          else if (x.id === "where") x.value = g.where;
          else if (x.id === "which") x.value = g.which;
          else if (x.id === "when") x.value = g.when;
          else if (x.id === "forms") x.value = g.forms;
          else if (x.id === "limit") x.value = g.limit?.sense && typeof g.limit.value === "number" ? { sense: g.limit.sense, value: +(g.limit.value - 273.15).toPrecision(12), unit: "C" } : { sense: "none" };
        }
        this.forms.set(`${card}|${r.id}`, f);
        return clone(f);
      }
    }
    if (card === "system" && r.kind === "part") {
      const any = [...this.forms.entries()].find(([k]) => k.startsWith("system|part:"));
      if (any) {
        const f = clone(any[1]);
        partValuesFromLine(f, r, this.cards.get("system")!);
        this.forms.set(`${card}|${r.id}`, f);
        return clone(f);
      }
    }
    return null;
  }

  async flow(): Promise<ThoughtFlow> {
    await this.load("system");
    return this.flowFor(this.flowNow!.current ?? "system");
  }

  async card(card: ThoughtCardId, open: OpenRowRef | null): Promise<ThoughtReply> {
    await latency();
    const c = await this.load(card);
    return this.reply(card, c, open);
  }

  async stand(card: ThoughtCardId): Promise<{ reached: ThoughtCardId[] }> {
    this.reached.add(card);
    return { reached: [...this.reached] };
  }

  async edit(card: ThoughtCardId, method: string, p: Record<string, unknown>): Promise<ThoughtReply> {
    await latency();
    const c = await this.load(card);
    const open = (p.open as OpenRowRef | undefined) ?? null;
    const notes: Txt[] = [];
    // another card's edits, registered from its own file (registerMockEdit)
    const own = card !== "system" ? mockEdits.get(card) : undefined;
    if (own) {
      const said =
        (await own(c, method, p, {
          say,
          notes,
          file: (name) => this.file(name),
          form: (rowId) => this.forms.get(`${card}|${rowId}`) ?? null,
          setForm: (rowId, f) => (f ? this.forms.set(`${card}|${rowId}`, f) : this.forms.delete(`${card}|${rowId}`)),
        })) ?? {};
      const extra: Partial<ThoughtReply> = { ...(notes.length ? { notes } : {}), ...(said.refused ? { refused: said.refused } : {}) };
      return this.reply(card, said.card ?? c, said.open !== undefined ? said.open : open, extra);
    }
    this.renamed = null;
    if (card === "system") this.system(c, method, p, notes);
    // a renamed part keeps its row open under its new name (as the service's reply does)
    const ren = this.renamed as { from: string; to: string } | null;
    const openNow = ren && open?.row === ren.from ? { ...open, row: ren.to } : open;
    if (method === "part.remove" && p.dry_run) {
      const f = await this.file(`thought_B_1_system_remove_dry_run`).catch(() => null);
      return { ...this.reply(card, c, open), dry_run: true, consequences: f ? (f.result as ThoughtReply & { consequences?: unknown }).consequences : { head: say("part.remove.consequences", { part: String(p.part) }), items: [] } } as ThoughtReply;
    }
    const r = this.reply(card, c, openNow, notes.length ? { notes } : {});
    // an added part comes back open (as the service's part.add does)
    if (method === "part.add") {
      const last = [...r.card.rows].reverse().find((x) => x.kind === "part");
      if (last) return this.reply(card, c, { row: last.id, section: null });
    }
    return r;
  }

  /* ---------------------------------------------------------------- the system card's edits */

  private system(c: ThoughtCard, method: string, p: Record<string, unknown>, notes: Txt[]) {
    const part = (name: unknown) => c.rows.find((r) => r.id === `part:${String(name)}`);
    const form = (r: Row) => this.forms.get(`system|${r.id}`) ?? this.formOf("system", r);
    const field = (f: Form | null, id: string): Field | undefined => f?.sections.flatMap((s) => s.fields ?? []).find((x) => x.id === id);
    if (method === "part.edit") {
      const r = part(p.part);
      if (!r || !r.line?.args) return;
      const ch = (p.changes ?? {}) as Record<string, Json>;
      const f = form(r);
      const args = { ...r.line.args };
      if (ch.size && typeof ch.size === "object" && !Array.isArray(ch.size)) {
        const s = ch.size as Record<string, number>;
        for (const k of ["x", "y", "z"]) if (typeof s[k] === "number") args[k] = s[k];
        const sf = field(f, "size");
        if (sf) sf.value = { ...(sf.value as Record<string, Json>), ...s };
      }
      if (typeof ch.unit === "string") {
        for (const k of ["x_unit", "y_unit", "z_unit"]) args[k] = ch.unit;
        const sf = field(f, "size");
        if (sf) sf.unit = ch.unit;
      }
      if (ch.temperature && typeof ch.temperature === "object" && !Array.isArray(ch.temperature)) {
        const t = ch.temperature as { value: number; unit: string };
        args.temperature = +(t.unit === "K" ? t.value - 273.15 : t.value).toPrecision(12);
        args.temperature_unit = "C";
        const tf = field(f, "temperature");
        if (tf) {
          tf.value = t.value;
          tf.unit = t.unit;
          tf.assumed = false;
          tf.from = "you";
        }
      }
      if (typeof ch.shape === "string") {
        const sh = field(f, "shape");
        if (sh) {
          sh.value = ch.shape;
          for (const x of sh.choices ?? []) x.chosen = x.id === ch.shape;
        }
      }
      if (ch.position && typeof ch.position === "object") {
        const pf = field(f, "position");
        if (pf) pf.value = { ...(pf.value as Record<string, Json>), ...(ch.position as Record<string, Json>) };
      }
      if ("turn" in ch) {
        const tf = field(f, "turn");
        if (tf) {
          tf.value = ch.turn;
          const t = ch.turn as { axis: string; angle: number } | null;
          tf.display = t ? { key: null, text: `${t.angle}° about ${t.axis}`, source: "study" } : say("part.turn.none", {});
        }
      }
      if ("repeat" in ch) {
        const rf = field(f, "repeat");
        if (rf) {
          rf.value = ch.repeat;
          rf.display = ch.repeat ? { key: null, text: JSON.stringify(ch.repeat), source: "study" } : say("part.repeat.none", {});
        }
      }
      if (typeof ch.name === "string" && ch.name.trim()) {
        const name = ch.name.trim();
        const f0 = this.forms.get(`system|${r.id}`);
        this.forms.delete(`system|${r.id}`);
        this.renamed = { from: r.id, to: `part:${name}` };
        r.id = `part:${name}`;
        r.name = { key: null, text: name, source: "study" };
        r.highlight = { parts: [name], face: null };
        args.part = name;
        if (f0) this.forms.set(`system|${r.id}`, f0);
      }
      r.line = say(r.line.key ?? "part.line.box", args);
    } else if (method === "part.material") {
      const choice = (p.choice ?? {}) as { name?: string; source?: string };
      for (const name of (p.parts as string[]) ?? []) {
        const r = part(name);
        if (!r?.line?.args || !choice.name) continue;
        r.line = say(r.line.key ?? "part.line.box", { ...r.line.args, material: choice.name, material_id: choice.name });
        const mf = field(form(r), "material");
        if (mf) {
          mf.value = { id: choice.name, label: choice.name, named_material: null, source: choice.source ?? "library" };
        }
      }
    } else if (method === "part.property") {
      const r = part(p.part);
      const sec = r ? form(r)?.sections.find((s) => s.id === "material") : undefined;
      const prop = sec?.properties?.find((x) => x.name === p.name);
      if (prop && typeof p.value === "number") {
        prop.value = p.value;
        prop.tier = "stated";
        const line = sec?.info?.[0];
        if (line?.args) {
          const a = { ...line.args, [p.name === "conductivity" ? "k" : p.name === "specific_heat" ? "cp" : "rho"]: p.value };
          sec!.info![0] = say(line.key ?? "part.properties.line", a);
        }
      }
    } else if (method === "contact.set") {
      const row = c.rows.find((r) => r.kind === "contacts");
      const between = (p.between as string[]) ?? [];
      const k = row?.contacts?.find((x: Contact) => x.between[0] === between[0] && x.between[1] === between[1]);
      if (k) {
        const res = (p.resistance ?? null) as { value: number; unit: string } | null;
        k.resistance = res;
        const base = { a: k.between[0], b: k.between[1], area: +(k.area_m2 * 1e4).toPrecision(12), area_unit: "cm2" };
        k.line = res ? say("contact.line.resistance", { ...base, resistance: res.value, resistance_unit: res.unit }) : say("contact.line.none", base);
        const field = this.forms.get("system|contacts")?.sections[0]?.fields?.find((f) => f.id === k.id);
        if (field) {
          field.value = res ? res.value : null;
          field.label = k.line;
        }
        // the core keeps one resistance per part for all its contacts: said when two of a part's differ
        const shared = row!.contacts!.filter((x) => x.between.includes(between[0]) && x.id !== k.id);
        if (res && shared.length) notes.push(say("contact.resistance.shared", { part: between[0], contacts: shared.map((x) => x.between.join(" / ")).join(", ") }));
      }
    } else if (method === "part.add") {
      const parts = c.rows.filter((r) => r.kind === "part");
      const tpl = parts[parts.length - 1];
      if (!tpl) return;
      // the name the app sends (by shape and language, unique), else one of the mock's own
      let n = parts.length + 1;
      while (c.rows.some((r) => r.id === `part:Part ${n}`)) n++;
      const name = typeof p.name === "string" && p.name && !c.rows.some((r) => r.id === `part:${p.name}`) ? p.name : `Part ${n}`;
      const row = clone(tpl);
      row.id = `part:${name}`;
      row.name = { key: null, text: name, source: "study" };
      row.highlight = { parts: [name], face: null };
      const at = c.rows.findIndex((r) => r.kind !== "part");
      c.rows.splice(at < 0 ? c.rows.length : at, 0, row);
    } else if (method === "part.remove") {
      const i = c.rows.findIndex((r) => r.id === `part:${String(p.part)}`);
      if (i >= 0) c.rows.splice(i, 1);
    }
  }
}

/** a part row's form values from its own line (the mock has one captured form per story) */
function partValuesFromLine(f: Form, r: Row, card: ThoughtCard) {
  const a = (r.line?.args ?? {}) as Record<string, string | number>;
  const all = f.sections.flatMap((s) => s.fields ?? []);
  const get = (id: string) => all.find((x) => x.id === id);
  const size = get("size");
  if (size && a.x) size.value = { x: Number(a.x), y: Number(a.y), z: Number(a.z) };
  const mat = get("material");
  if (mat && a.material) {
    const m = String(a.material);
    mat.value = { id: String(a.material_id ?? m), label: m, named_material: null, source: "library" };
    mat.display = null;
  }
  const nm = get("name");
  if (nm) nm.value = r.name.text;
  const same = get("same_as");
  const me = r.name.text;
  if (same) {
    const others = card.rows.filter((x) => x.kind === "part" && x.id !== r.id);
    same.choices = others.map((x) => ({ id: x.name.text, label: x.name }));
    same.value = others.filter((x) => (x.line?.args as Record<string, unknown> | undefined)?.material === a.material).map((x) => x.name.text);
  }
  const pos = get("position");
  if (pos) pos.value = { x: packedCentre(card, me), y: 0, z: 0 };
  const mine = f.sections.find((s) => s.id === "material");
  if (mine?.info) mine.info = mine.info.filter((t) => t.key !== "part.property.shared" || (same?.value as string[] | undefined)?.length);
}

/**
 * Story B's parts stand edge to edge along x from x = 0 (the fixture: "five boxes placed along x";
 * Hücre B's centre 9.6 cm is the fixture's own). Story A's one box stands at 0.
 */
export function packedCentre(card: ThoughtCard, name: string): number {
  const parts = card.rows.filter((r) => r.kind === "part");
  if (parts.length === 1) return 0;
  let x = 0;
  for (const p of parts) {
    const w = Number((p.line?.args as Record<string, unknown> | undefined)?.x ?? 0);
    if (p.name.text === name) return +(x + w / 2).toFixed(4);
    x += w;
  }
  return 0;
}

/** what a card's own mock edits are handed (mock only) */
export interface MockEditCtx {
  say(key: string, args: Record<string, Json>): Txt;
  notes: Txt[];
  file(name: string): Promise<Fixture>;
  form(rowId: string): Form | null;
  setForm(rowId: string, form: Form | null): void;
}
/** a card's edits on the mock: change `c` in place (or answer with another card: a dry run), say what opens */
export type MockEdit = (
  c: ThoughtCard,
  method: string,
  p: Record<string, unknown>,
  m: MockEditCtx,
) => Promise<{ open?: OpenRowRef | null; refused?: ThoughtReply["refused"]; card?: ThoughtCard } | void>;
const mockEdits = new Map<ThoughtCardId, MockEdit>();
/** a card other than system answers its own edits on the mock (?api=mock), from its own file */
export function registerMockEdit(card: ThoughtCardId, fn: MockEdit) {
  mockEdits.set(card, fn);
}
/** a row's form when no fixture opens it: made from the row and the forms the fixtures gave (mock only) */
export type MockForm = (row: Row, card: ThoughtCard, known: Form[]) => Form | null;
const mockForms = new Map<ThoughtCardId, MockForm>();
export function registerMockForm(card: ThoughtCardId, fn: MockForm) {
  mockForms.set(card, fn);
}
/**
 * a reply or flow made over by another module before it is answered (the assistant's marks, sources and
 * pending counts on story B, ?assistant=…): mock only
 */
export interface MockReplyHook {
  reply?(card: ThoughtCardId, r: ThoughtReply): ThoughtReply;
  flow?(f: ThoughtFlow): ThoughtFlow;
}
const replyHooks: MockReplyHook[] = [];
export function registerMockReplyHook(h: MockReplyHook) {
  if (!replyHooks.includes(h)) replyHooks.push(h);
}
export type { Fixture as MockFixture };

const latency = () => new Promise((r) => setTimeout(r, Number(new URLSearchParams(location.search).get("latency") ?? 60)));

let one: ThoughtMock | null = null;
/** one mock per page, made on first use (only on ?api=mock) */
export function thoughtMock(): ThoughtMock {
  return (one ??= new ThoughtMock());
}

/**
 * The mock study's geometry for the stage: the system card's box parts added to the in-memory mock
 * (geometry.add_body), so the stage can light the open part. Mock only; the service has the scene.
 */
export async function seedMockScene(card: ThoughtCard): Promise<boolean> {
  const scene = await api.scene().catch(() => null);
  const have = new Set((scene?.bodies ?? []).map((b) => b.name));
  let added = false;
  for (const r of card.rows) {
    if (r.kind !== "part" || have.has(r.name.text)) continue;
    const a = (r.line?.args ?? {}) as Record<string, string>;
    if (!a.x || !a.y || !a.z) continue;
    const unit = a.x_unit || a.unit || "cm";
    await api.call("geometry.add_body", {
      shape: "box",
      name: r.name.text,
      size: { x: Number(a.x), y: Number(a.y), z: Number(a.z) },
      unit,
      position: { x: packedCentre(card, r.name.text), y: 0, z: 0 },
      pos_unit: unit,
    });
    added = true;
  }
  return added;
}
