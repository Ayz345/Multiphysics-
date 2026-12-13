/**
 * Card 2 on the in-memory mock (?api=mock): its edits answered over the fixtures
 * (thought_<story>_2_effects*.json), so the card can be walked and shot without the service. Not
 * product data and not the service's rules: a small state machine that moves values into rows.
 *
 *   effect.add      a row of that kind (the fixtures' own when they have one), its amounts empty and
 *                   waiting ("Say how much."), open on its amount
 *   effect.set      amounts, where (parts, or a face: refused with the face's own reason when the
 *                   fixture marks it unavailable), time (shape and numbers; a table checked for two
 *                   rows at one time); with dry_run only the reply changes
 *   effect.remove   the row; with none left, the "nothing acts on it" assumption
 *
 * The curve and totals are the fixture's only while the time is the fixture's: the mock computes no
 * profile (the service does), so after a time edit the curve is left out.
 */
import type { Json, Txt } from "../../../api/types";
import { registerMockEdit, registerMockForm, type MockEditCtx, type MockFixture } from "../mock";
import type { Assumption, Field, Form, Row, Section, ThoughtCard } from "../types";

const clone = <T>(x: T): T => JSON.parse(JSON.stringify(x)) as T;
const story = () => {
  const s = new URLSearchParams(location.search).get("story");
  return s === "B" || s === "C" ? "B" : "A";
};
/** a keyed sentence with its English words (the service's, as the live service said them on 1 Dec) */
const txt = (key: string, text: string, args?: Record<string, Json>): Txt => {
  const filled = args ? text.replace(/\{(\w+)\}/g, (w, n: string) => (n in args ? String(args[n]) : w)) : text;
  return args ? { key, text: filled, source: "app", args } : { key, text: filled, source: "app" };
};
const fmt = (v: number) => String(+v.toPrecision(6));
const UNIT_WORDS: Record<string, string> = {
  C: "°C",
  "W/m2/K": "W/m²K",
  "n/cm2/s": "n/cm²/s",
};
/** a number as the service sends it (PROTOCOL "Numbers and words in args"): raw, its unit id beside it */
const raw = (name: string, v: { value: number; unit: string } | null | undefined): Record<string, Json> =>
  v ? { [name]: +v.value.toPrecision(12), [`${name}_unit`]: v.unit } : { [name]: "?", [`${name}_unit`]: "" };
/** the English rendering of a line (the reply's `text`), from its raw args */
const en = (tpl: string, args: Record<string, Json>) =>
  tpl
    .replace(/\{(\w+)\}/g, (w, n: string) => (n in args ? (n.endsWith("_unit") ? (UNIT_WORDS[String(args[n])] ?? String(args[n])) : String(args[n])) : w))
    .replace(/ +/g, " ")
    .trim();
const line = (key: string, tpl: string, args: Record<string, Json>): Txt => ({
  key,
  text: en(tpl, args),
  source: "app",
  args,
});

const base = new WeakMap<ThoughtCard, Assumption[]>();
const fixtureTime = new Map<string, { time: string; curve: Json; totals: Json }>();
/** a part's face list as a fixture gave it (story B: Hücre C's), for a row that names that part */
const facesByPart = new Map<string, Json>();

/* ---------------------------------------------------------------- fields a kind's amount has */

const num = (id: string, key: string, en: string, unit: string, units: string[], required = true): Field => ({
  id,
  label: txt(key, en),
  kind: "number_unit",
  value: null,
  unit,
  units,
  default: null,
  required,
  assumed: false,
  from: "you",
  hint: null,
  help: null,
  minimum: null,
  maximum: null,
  choices: null,
});
const AMOUNTS: Record<string, () => Field[]> = {
  heating: () => [num("power", "effect.amount.heating", "Heating power", "W", ["W", "kW"])],
  heat_loss: () => [
    num("surroundings", "effect.amount.surroundings", "Surroundings at", "C", ["C", "K"]),
    num("h", "effect.amount.h", "How strongly it exchanges heat (film coefficient)", "W/m2/K", ["W/m2/K"]),
  ],
  held: () => [num("temperature", "effect.amount.held", "Held at", "C", ["C", "K"])],
  mechanical: () => [num("stress", "effect.amount.mechanical", "How much", "MPa", ["Pa", "MPa"])],
  pressure: () => [num("pressure", "effect.amount.pressure", "Pressure", "atm", ["Pa", "bar", "atm"])],
  dose: () => [num("rate", "effect.amount.dose", "Dose rate", "Gy/s", ["Gy/s"])],
  neutron_flux: () => [num("flux", "effect.amount.neutron_flux", "Neutron flux", "n/cm2/s", ["n/cm2/s"])],
  lattice_damage: () => [num("rate", "effect.amount.lattice_damage", "Displacement dose rate", "Gy/s", ["Gy/s"])],
  current: () => [num("current", "effect.amount.current", "Current", "A", ["A"])],
};
const TIMED = new Set(["heating", "fluid_cooling", "dose", "neutron_flux", "current"]);
const FACED = new Set(["heat_loss", "fluid_cooling", "held"]);

/** the time fields a shape takes (the contract's table), their words as the service says them */
function timeFields(shape: string, valueUnit: string, tv: Record<string, Json>): Field[] {
  const t = (id: string, key: string, en: string) => {
    const f = num(id, key, en, "s", ["s", "min", "h", "day"]);
    const v = tv[id] as { value: number; unit: string } | undefined;
    if (v) {
      f.value = v.value;
      f.unit = v.unit;
    }
    f.minimum = 0;
    return f;
  };
  const outside = () => {
    const f = num("outside", "time.field.outside", "Before and after", valueUnit, [valueUnit], false);
    f.value = (tv.outside as { value: number } | undefined)?.value ?? 0;
    return f;
  };
  const start = () => t("start", "time.field.start", "Starts");
  const lasts = () => t("lasts", "time.field.lasts", "Lasts");
  switch (shape) {
    case "pulse":
    case "ramp":
      return [start(), lasts(), outside()];
    case "step":
      return [start(), outside()];
    case "repeat":
      return [start(), lasts(), t("every", "time.field.every", "Every"), outside()];
    case "decay":
      return [start(), t("tau", "time.field.tau", "Falls to a third in")];
    case "table": {
      const f = num("points", "time.field.table", "Time and value, one pair per line", valueUnit, [valueUnit], false);
      f.kind = "table";
      f.value = (tv.points as Json) ?? [];
      return [f];
    }
    default:
      return [];
  }
}

/* ---------------------------------------------------------------- the row's own words */

/** whole part, and one face where the kind takes a face */
const whereChoices = (kind: string): Json =>
  [
    {
      id: "whole",
      label: txt("effect.where.choice.whole", "The whole part"),
      chosen: true,
    },
    ...(FACED.has(kind)
      ? [
          {
            id: "face",
            label: txt("effect.where.choice.face", "One face"),
            chosen: false,
          },
        ]
      : []),
  ] as unknown as Json;
const sec = (f: Form | null, id: string): Section | null => f?.sections.find((s) => s.id === id) ?? null;

function lineOf(row: Row) {
  const e = row.effect!;
  const a = e.amounts;
  const key = row.line?.key ?? `effect.line.${e.kind}`;
  if (e.kind === "heat_loss")
    row.line = line(key, "To surroundings at {t} {t_unit}, {h} {h_unit}", {
      ...raw("t", a.surroundings),
      ...raw("h", a.h),
    });
  else if (e.kind === "fluid_cooling")
    row.line = line(key, "Fluid at {t} {t_unit}, {flow} {flow_unit}", {
      ...raw("t", a.inlet),
      ...raw("flow", a.flow),
    });
  else if (e.kind === "held") row.line = line(key, "Held at {t} {t_unit}", raw("t", a.temperature));
  else row.line = line(key.startsWith("effect.line.") ? key : "effect.line.amount", "{amount} {amount_unit}", raw("amount", Object.values(a)[0] ?? null));
}

function statusOf(row: Row, form: Form | null) {
  const e = row.effect!;
  const where = e.where as { choose?: boolean };
  const missing = (sec(form, "amount")?.fields ?? []).find((f) => f.required && !e.amounts[f.id]);
  if (where.choose) {
    row.status = "needs";
    row.refusal = txt("effects.needs.where", "Say which part.");
  } else if (missing) {
    row.status = "needs";
    row.refusal = txt("effects.needs.amount", "Say how much.");
  } else if (e.kind === "fluid_cooling" && !e.amounts.h && !(sec(form, "channel")?.fields ?? []).some((f) => f.value !== null)) {
    row.status = "needs";
    row.refusal = txt("effects.fluid.needs_h", "Say how strongly it exchanges heat (a film coefficient), or describe the channel so it can be worked out from the flow.");
  } else {
    row.status = "ok";
    row.refusal = null;
  }
}

function wherePill(row: Row) {
  const e = row.effect!;
  const w = e.where as {
    parts?: string[];
    part?: string;
    face?: string;
    choose?: boolean;
  };
  const p = row.pills.find((x) => x.id === "where");
  if (!p) return;
  if (w.choose)
    Object.assign(p, {
      text: txt("effect.where.choose", "Which part?"),
      tone: "warn",
    });
  else if (w.face)
    Object.assign(p, {
      text: txt("effect.where.face", "The {face} of {part}", {
        face: faceWord(w.face),
        face_key: `face.${w.face}`,
        part: w.part!,
      }),
      tone: "chosen",
    });
  else if (w.parts?.length === 1)
    Object.assign(p, {
      text: txt("effect.where.whole", "The whole of {part}", {
        part: w.parts[0],
      }),
      tone: "plain",
    });
  else
    Object.assign(p, {
      text: txt("effect.where.parts", "{parts}", {
        parts: (w.parts ?? []).join(", "),
        bodies: w.parts ?? [],
      }),
      tone: "plain",
    });
}
const FACE_EN: Record<string, string> = {
  "x-": "left face",
  "x+": "right face",
  "y-": "front face",
  "y+": "back face",
  "z-": "bottom face",
  "z+": "top face",
  outer: "outer face",
  inner: "inner face",
  "end-": "bottom end",
  "end+": "top end",
};
const faceWord = (id: string) => FACE_EN[id] ?? id;

function timePill(row: Row) {
  const e = row.effect!;
  const tv = e.time as Record<string, Json> & { shape: string };
  const p = row.pills.find((x) => x.id === "time");
  if (!p || !p.opens) return;
  const s = tv.start as { value: number; unit: string } | undefined;
  const l = tv.lasts as { value: number; unit: string } | undefined;
  if (tv.shape === "constant") Object.assign(p, { text: txt("time.constant", "Constant"), tone: "plain" });
  else if (tv.shape === "pulse" && s && l && s.unit === l.unit)
    Object.assign(p, {
      text: line("time.pulse.line", "Pulse, {from} to {to} {to_unit}", {
        ...raw("from", s),
        ...raw("to", { value: s.value + l.value, unit: l.unit }),
      }),
      tone: "chosen",
    });
  else {
    const words: Record<string, string> = {
      pulse: "Pulse",
      ramp: "Ramp",
      step: "Step",
      table: "Table",
      repeat: "Repeating pulse",
      decay: "Decay",
    };
    Object.assign(p, {
      text: txt(`time.${tv.shape}`, words[tv.shape] ?? tv.shape),
      tone: "chosen",
    });
  }
}

/* ---------------------------------------------------------------- the edits */

async function template(kind: string, c: ThoughtCard, m: MockEditCtx): Promise<{ row: Row; form: Form | null } | null> {
  const here = c.rows.find((r) => r.effect?.kind === kind);
  if (here) return { row: clone(here), form: clone(m.form(here.id)) };
  const S = story();
  for (const name of [`thought_${S}_2_effects_open_time`, `thought_B_2_effects_open_face`, `thought_B_2_effects_open_time`, `thought_A_2_effects_open_time`]) {
    let f: MockFixture;
    try {
      f = await m.file(name);
    } catch {
      continue;
    }
    const row = f.result.card.rows.find((r) => r.effect?.kind === kind);
    if (row) return { row: clone(row), form: row.form ? clone(row.form) : null };
  }
  return null;
}

async function add(c: ThoughtCard, p: Record<string, unknown>, m: MockEditCtx) {
  const kind = String(p.kind ?? "");
  const entry = c.add.find((a) => a.kind === kind);
  if (!entry)
    return {
      refused: {
        row: "",
        code: "refused",
        text: txt("effects.refusal.kind", "{kind} is not an effect here.", {
          kind,
        }),
      },
    };
  const both = await lossAndFluid(c, kind, (p.parts as string[] | undefined) ?? [], "add_effect", m);
  if (both) return both;
  const n = Math.max(1, ...c.rows.map((r) => Number(r.effect?.id.slice(1)) || 0), 1) + 1;
  const id = `e${n}`;
  const t = await template(kind, c, m);
  const tw = t?.row.effect?.where as { part?: string; parts?: string[] } | undefined;
  const tfaces = t?.form ? sec(t.form, "where")?.faces : undefined;
  const tpart = tw?.part ?? (tw?.parts?.length === 1 ? tw.parts[0] : undefined);
  if (tfaces && tpart && !facesByPart.has(tpart)) facesByPart.set(tpart, clone(tfaces as Json));
  const parts = (p.parts as string[] | undefined) ?? entry.applies_to ?? [];
  const where = kind === "heat_loss" || kind === "pressure" ? { parts } : parts.length === 1 ? { parts } : { choose: true as const };
  const row: Row = t?.row ?? {
    id: "",
    kind: "effect",
    name: entry.label,
    line: null,
    pills: [
      { id: "where", text: entry.label, opens: "where", tone: "plain" },
      {
        id: "time",
        text: txt("time.constant", "Constant"),
        opens: TIMED.has(kind) ? "time" : null,
        tone: TIMED.has(kind) ? "plain" : "muted",
      },
    ],
    status: "needs",
    refusal: null,
    highlight: { parts: [], face: null },
    can_remove: true,
    form: null,
  };
  row.id = `effect:${id}`;
  row.form = null;
  row.effect = {
    id,
    kind: kind as never,
    amounts: {},
    where: where as never,
    time: { shape: "constant" },
  };
  row.highlight = { parts: "parts" in where ? parts : [], face: null };
  const form = t?.form ?? makeForm(row, c, []);
  if (form) {
    for (const f of sec(form, "amount")?.fields ?? []) if (!f.assumed) f.value = null;
    for (const f of sec(form, "channel")?.fields ?? []) f.value = null;
    const w = sec(form, "where");
    if (w) {
      const pf = w.fields?.find((f) => f.kind === "parts");
      if (pf) pf.value = "parts" in where ? parts : [];
      w.choices = whereChoices(kind);
      w.info = [];
      if (!(parts.length === 1 && (w.faces as { id: string }[] | undefined)?.length)) delete w.faces;
      else for (const f of w.faces as { chosen?: boolean }[]) f.chosen = false;
    }
    const tm = sec(form, "time");
    if (tm) {
      tm.fields = [];
      for (const ch of (tm.choices as { id: string; chosen?: boolean }[]) ?? []) ch.chosen = ch.id === "constant";
      delete tm.curve;
      delete tm.totals;
      tm.info = [];
    }
    form.focus = sec(form, "amount")?.fields?.[0]?.id ?? null;
  }
  wherePill(row);
  timePill(row);
  lineOf(row);
  statusOf(row, form);
  m.setForm(row.id, form);
  if (!c.rows.length && base.has(c)) c.assumptions = clone(base.get(c)!);
  c.rows.push(row);
  return { open: { row: row.id, section: null } };
}

/**
 * A heat loss and a fluid cooling over the whole of one part are refused: the refusal
 * the contract's fixture holds (thought_B_2_effects_open_face: a fluid added on Hücre C beside its heat
 * loss), on the row that asked; null when the two do not meet.
 */
async function lossAndFluid(c: ThoughtCard, kind: string, parts: string[], rowId: string, m: MockEditCtx, self?: string) {
  const other = kind === "fluid_cooling" ? "heat_loss" : kind === "heat_loss" ? "fluid_cooling" : null;
  if (!other || !parts.length) return null;
  const meets = c.rows.some((r) => {
    const e = r.effect;
    if (!e || e.kind !== other || e.id === self) return false;
    const w = e.where as { parts?: string[]; face?: string } | undefined;
    return !w?.face && (w?.parts ?? []).some((x) => parts.includes(x));
  });
  if (!meets) return null;
  try {
    const f = await m.file("thought_B_2_effects_open_face");
    const r = (f.result as { refused?: { code: string; text: Txt } }).refused;
    if (r) return { refused: { row: rowId, code: r.code, text: r.text } };
  } catch {
    /* no fixture: said in the app's own words */
  }
  return { refused: { row: rowId, code: "refused", text: txt("effects.refusal.loss_and_fluid", "A heat loss and a fluid cooling over the whole part would both act on the same free faces.") } };
}

async function setEffect(c0: ThoughtCard, p: Record<string, unknown>, m: MockEditCtx) {
  const dry = p.dry_run === true;
  const c = dry ? clone(c0) : c0;
  const row = c.rows.find((r) => r.effect?.id === p.effect);
  if (!row?.effect)
    return {
      refused: {
        row: "",
        code: "no_such_effect",
        text: txt("thought.no_such_effect", "There is no effect {effect}.", {
          effect: String(p.effect),
        }),
      },
    };
  const e = row.effect;
  const form = dry ? clone(m.form(row.id)) : m.form(row.id);
  const refuse = (text: Txt) => ({
    refused: { row: row.id, code: "refused", text },
  });
  const wantParts = (p.where as { parts?: string[] } | undefined)?.parts;
  if (wantParts) {
    const both = await lossAndFluid(c, e.kind, wantParts, row.id, m, e.id);
    if (both) return both;
  }

  if (p.amounts && typeof p.amounts === "object") {
    for (const [k, v] of Object.entries(p.amounts as Record<string, { value: number; unit: string } | null>)) {
      const all = [...(sec(form, "amount")?.fields ?? []), ...(sec(form, "channel")?.fields ?? [])];
      const f = all.find((x) => x.id === k);
      if (f?.id === "flow" && v && v.value <= 0)
        return refuse({
          key: null,
          text: "a stopped pump is not a coolant held at its inlet",
          source: "core",
        });
      if (v) e.amounts[k] = v;
      else delete e.amounts[k];
      if (f) {
        f.value = v ? v.value : null;
        if (v) f.unit = v.unit;
        f.from = "you";
        f.assumed = false;
      }
    }
    lineOf(row);
  }
  if (p.where && typeof p.where === "object") {
    const w = p.where as { parts?: string[]; part?: string; face?: string };
    const ws = sec(form, "where");
    const one = w.part ?? (w.parts?.length === 1 ? w.parts[0] : null);
    if (ws && one && facesByPart.has(one)) ws.faces = clone(facesByPart.get(one)!);
    else if (ws && !one) delete ws.faces;
    const faces =
      (ws?.faces as
        | {
            id: string;
            available?: boolean;
            why_not?: Txt | null;
            chosen?: boolean;
          }[]
        | undefined) ?? [];
    lossRule(c, faces);
    if (w.face) {
      const f = faces.find((x) => x.id === w.face);
      if (!f)
        return refuse(
          txt("effects.refusal.face", "{part} has no face {face}.", {
            part: String(w.part),
            face: w.face,
          }),
        );
      if (f.available === false && f.why_not) return refuse(f.why_not);
      e.where = { part: w.part!, face: w.face };
      for (const x of faces) x.chosen = x.id === w.face;
      row.highlight = {
        parts: [w.part!],
        face: { part: w.part!, face: w.face },
      };
      if (ws) {
        for (const ch of (ws.choices as { id: string; chosen?: boolean }[]) ?? []) ch.chosen = ch.id === "face";
        ws.info =
          e.kind === "heat_loss"
            ? []
            : [
                txt(
                  "effects.face.requires.profile",
                  "Cooling or holding one face solves every part through its thickness instead of as one temperature: {part} along {axis}. You will see it on the Model card.",
                  { part: w.part!, axis: "x" },
                ),
              ];
      }
    } else if (w.parts?.length) {
      e.where = { parts: w.parts };
      row.highlight = { parts: w.parts, face: null };
      if (ws) {
        const pf = ws.fields?.find((f) => f.kind === "parts");
        if (pf) pf.value = w.parts;
        for (const ch of (ws.choices as { id: string; chosen?: boolean }[]) ?? []) ch.chosen = ch.id === "whole";
        for (const x of faces) x.chosen = false;
        ws.info = [];
      }
    }
    wherePill(row);
  }
  if (p.time && typeof p.time === "object") {
    const tv = clone(p.time) as Record<string, Json> & { shape: string };
    if (tv.shape === "table") {
      if (typeof tv.points_text === "string") {
        const rows = tv.points_text.split(/\n/).filter((l) => l.trim());
        const pts: number[][] = [];
        for (let i = 0; i < rows.length; i++) {
          const cells = rows[i]
            .split(/[,\s;\t]+/)
            .filter(Boolean)
            .map(Number);
          if (cells.length !== 2 || cells.some((x) => !Number.isFinite(x)))
            return refuse(
              txt("time.table.unreadable", "The table does not read: {why}.", {
                why: `line ${i + 1} is not a time and a value`,
              }),
            );
          pts.push(cells);
        }
        tv.points = pts;
        delete tv.points_text;
      }
      const pts = (tv.points as number[][] | undefined) ?? [];
      for (let i = 1; i < pts.length; i++)
        if (pts[i][0] === pts[i - 1][0])
          return refuse(txt("time.table.same_time", "Two rows at {time}: the table is read as straight lines between rows, so a sudden jump needs two rows a little apart.", { time: fmt(pts[i][0]) }));
    }
    e.time = tv as never;
    const tm = sec(form, "time");
    if (tm) {
      const key = `${row.id}`;
      if (!fixtureTime.has(key))
        fixtureTime.set(key, {
          time: JSON.stringify(clone(c0.rows.find((r) => r.id === row.id)?.effect?.time)),
          curve: (tm.curve as unknown as Json) ?? null,
          totals: (tm.totals as Json) ?? null,
        });
      const keep = fixtureTime.get(key)!;
      for (const ch of (tm.choices as { id: string; chosen?: boolean }[]) ?? []) ch.chosen = ch.id === tv.shape;
      const vu = Object.values(e.amounts)[0]?.unit ?? "W";
      tm.fields = timeFields(tv.shape, vu, tv);
      if (JSON.stringify(tv) === keep.time && keep.curve) {
        tm.curve = keep.curve as unknown as Section["curve"];
        tm.totals = keep.totals;
      } else {
        delete tm.curve;
        delete tm.totals;
      }
    }
    timePill(row);
  }
  statusOf(row, form);
  return dry ? { card: c } : {};
}

/** the one rule the mock follows: with no heat loss left, "take the heat loss off first" no longer holds */
function lossRule(c: ThoughtCard, faces: { available?: boolean; why_not?: Txt | null }[]) {
  if (c.rows.some((r) => r.effect?.kind === "heat_loss")) return;
  for (const f of faces)
    if (f.why_not?.key === "effects.face.loss_not_on_profile") {
      f.available = true;
      f.why_not = null;
    }
}

function remove(c: ThoughtCard, p: Record<string, unknown>, m: MockEditCtx) {
  const i = c.rows.findIndex((r) => r.effect?.id === p.effect);
  if (i < 0)
    return {
      refused: {
        row: "",
        code: "no_such_effect",
        text: txt("thought.no_such_effect", "There is no effect {effect}.", {
          effect: String(p.effect),
        }),
      },
    };
  m.setForm(c.rows[i].id, null);
  c.rows.splice(i, 1);
  for (const r of c.rows) lossRule(c, (sec(m.form(r.id), "where")?.faces as { available?: boolean; why_not?: Txt | null }[] | undefined) ?? []);
  for (const f of facesByPart.values()) lossRule(c, f as { available?: boolean; why_not?: Txt | null }[]);
  if (!c.rows.length) {
    const was = c.assumptions.find((a) => a.id === "pressure")?.text.args ?? {
      pressure: 1,
      pressure_unit: "atm",
    };
    const args = {
      pressure: was.pressure ?? 1,
      pressure_unit: was.pressure_unit ?? "atm",
    };
    c.assumptions = [
      {
        id: "nothing",
        text: line("effects.assume.nothing", "Nothing acts on it: it is not heated, it is insulated from its surroundings, and it stands in {pressure} {pressure_unit}.", args),
        about: { parts: [] },
      },
    ];
  }
  return { open: null };
}

registerMockEdit("effects", async (c, method, p, m) => {
  if (!base.has(c)) base.set(c, clone(c.assumptions));
  if (method === "effect.add") return add(c, p, m);
  if (method === "effect.set") return setEffect(c, p, m);
  if (method === "effect.remove") return remove(c, p, m);
});

/** a form for an effect row no fixture opens (story B's heat loss): its amounts, where, and time */
function makeForm(row: Row, _card: ThoughtCard, known: Form[]): Form | null {
  const e = row.effect;
  if (!e) return null;
  const fields = (AMOUNTS[e.kind] ?? (() => []))();
  for (const f of fields) {
    const v = e.amounts[f.id];
    if (v) {
      f.value = v.value;
      f.unit = v.unit;
    }
  }
  const whereKnown = known.map((f) => sec(f, "where")).find(Boolean);
  const timeKnown = known.map((f) => sec(f, "time")).find(Boolean);
  const parts = "parts" in e.where ? e.where.parts : "part" in e.where ? [e.where.part] : [];
  const sections: Section[] = [
    {
      id: "amount",
      label: txt("effect.section.amount", "How much"),
      fields,
      info: [txt("effect.amount.per_part", "The amount goes into each part named, not shared between them.")],
    },
  ];
  if (whereKnown) {
    const w = clone(whereKnown);
    const pf = w.fields?.find((f) => f.kind === "parts");
    if (pf) pf.value = parts;
    w.choices = whereChoices(e.kind);
    delete w.faces;
    w.info = [];
    sections.push(w);
  }
  if (TIMED.has(e.kind) && timeKnown) {
    const tm = clone(timeKnown);
    for (const ch of (tm.choices as { id: string; chosen?: boolean }[]) ?? []) ch.chosen = ch.id === e.time.shape;
    tm.fields = timeFields(e.time.shape, fields[0]?.unit ?? "W", e.time as Record<string, Json>);
    delete tm.curve;
    delete tm.totals;
    tm.info = [];
    sections.push(tm);
  }
  return { sections, focus: fields[0]?.id ?? null };
}
registerMockForm("effects", makeForm);
