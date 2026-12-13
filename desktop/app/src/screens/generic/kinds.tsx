/**
 * One body per card kind for the generic card (cards.schema.json). Each takes
 * the card, the draft value and onChange(value in the kind's answer shape).
 * These are acceptable fallbacks, not the designed screens.
 */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { api, type Card, type Json, type Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { useDigits } from "../../app/shell";
import {
  Button,
  Checklist,
  DurationInput,
  ExpandableOptionRow,
  GroupedSearchList,
  Ladder,
  LimitLine,
  NumberUnitInput,
  OptionList,
  OptionRow,
  Readout,
  SubOption,
  TextInput,
  toggleByDigit,
  type SearchGroup,
  type TimeUnit,
} from "../../components";
import { parseNumberWithUnit } from "../../system/units";
import { serviceEn } from "../../i18n/en/service";

interface KindProps {
  card: Card;
  value: Json;
  onChange(v: Json): void;
}

const isTxt = (x: unknown): x is Txt => !!x && typeof x === "object" && "text" in (x as object) && "source" in (x as object);

export function isReadOnly(card: Card): boolean {
  return !!card.read_only || card.kind === "info" || card.id === "C1.zeros" || (card.kind === "bodies" && card.id === "A2.parts");
}

export function KindBody(p: KindProps) {
  const { card } = p;
  switch (card.kind) {
    case "text":
      return <TextKind {...p} />;
    case "bodies":
      return card.id === "A2.parts" ? <PartsKind {...p} /> : <WhereKind {...p} />;
    case "material":
      return <MaterialKind {...p} />;
    case "list":
      return <ListKind {...p} />;
    case "number_unit":
      return card.id.startsWith("B2.at:") ? <AtKind {...p} /> : card.id === "A4.start_temperature" ? <TemperatureKind {...p} /> : <StateKind {...p} />;
    case "duration":
      return <DurationKind {...p} />;
    case "checklist":
      return card.id === "C1.zeros" ? <ZerosKind {...p} /> : <ChecklistKind {...p} />;
    case "choice":
      return card.id === "B1.type" ? <TypeKind {...p} /> : card.id === "B7.rigor" ? <RigorKind {...p} /> : card.id.startsWith("C1.open:") ? <OpenChoiceKind {...p} /> : <ChoiceKind {...p} />;
    case "quantity":
      return <QuantityKind {...p} />;
    case "reduce":
      return <ReduceKind {...p} />;
    case "limit":
      return <LimitKind {...p} />;
    case "loads":
      return <LoadsKind {...p} />;
    case "action":
      return <ActionKind {...p} />;
    case "number":
      return <NumberKind {...p} />;
    case "info":
      return <InfoKind {...p} />;
    default:
      return <InfoKind {...p} />;
  }
}

/* ------------------------------------------------------------ text, number */

function TextKind({ card, value, onChange }: KindProps) {
  const { tx } = useSettings();
  return <TextInput label={tx(card.prompt)} hideLabel size="l" value={typeof value === "string" ? value : ""} onChange={(e) => onChange(e.target.value)} autoFocus />;
}

function NumberKind({ card, value, onChange }: KindProps) {
  const { tx } = useSettings();
  const [text, setText] = useState(value === null || value === undefined ? "" : String(value));
  return (
    <NumberUnitInput
      id={`n-${card.id}`}
      label={tx(card.prompt)}
      text={text}
      unit=""
      units={[]}
      autoFocus
      onText={(s, p) => {
        setText(s);
        if (p.value !== null) onChange(Math.round(p.value));
      }}
    />
  );
}

/* ------------------------------------------------------------ bodies */

function PartsKind({ value }: KindProps) {
  const names = Array.isArray(value) ? (value as string[]) : [];
  return (
    <ul className="generic-list">
      {names.map((n) => (
        <li key={n}>{n}</li>
      ))}
    </ul>
  );
}

function WhereKind({ card, value, onChange }: KindProps) {
  const { tx } = useSettings();
  const bodies: string[] = card.options?.bodies ?? [];
  const v = Array.isArray(value) ? (value as string[]) : [];
  const items = bodies.map((b) => ({ id: b, label: b }));
  useDigits((n) => toggleByDigit(n, items, v, onChange as (x: string[]) => void, true));
  return <Checklist label={tx(card.prompt)} items={items} value={v} onChange={onChange as (x: string[]) => void} noneLabel={tx(card.options?.anywhere)} />;
}

/* ------------------------------------------------------------ material */

function MaterialKind({ card, value, onChange }: KindProps) {
  const { t, tx } = useSettings();
  const opts: { id: string; label: Txt }[] = card.options ?? [];
  const v = (value ?? null) as { source?: string; name?: string } | null;
  const pick = (id: string) => onChange(id === v?.source ? (v as Json) : ({ source: id } as Json));
  useDigits((n) => opts[n - 1] && pick(opts[n - 1].id));
  return (
    <>
      {v?.name ? (
        <p className="generic-now">
          <span className="generic-now-k">{t("generic.value")}</span> {v.name}
        </p>
      ) : null}
      <OptionList label={tx(card.prompt)}>
        {opts.map((o, i) => (
          <OptionRow key={o.id} index={i + 1} label={tx(o.label)} selected={v?.source === o.id} onSelect={() => pick(o.id)} />
        ))}
      </OptionList>
    </>
  );
}

/* ------------------------------------------------------------ list (B6.have, C2.vary, A3.matter) */

function summarize(x: any): string {
  if (x === null || x === undefined) return "";
  if (typeof x !== "object") return String(x);
  if (isTxt(x)) return x.text;
  if (Array.isArray(x)) return x.map(summarize).join(", ");
  return Object.entries(x)
    .filter(([, v]) => v !== null && v !== "" && !(Array.isArray(v) && !v.length) && typeof v !== "object")
    .map(([k, v]) => `${k}: ${v}`)
    .join(" · ");
}

function ListKind({ card, value }: KindProps) {
  const { t, tx } = useSettings();
  const items = Array.isArray(value) ? value : [];
  const kinds: any[] = card.options?.kinds ?? card.options?.targets ?? [];
  return (
    <>
      {items.length ? (
        <ul className="generic-list">
          {items.map((it, i) => (
            <li key={i}>{summarize(it)}</li>
          ))}
        </ul>
      ) : (
        <p className="state state-empty">{t("generic.empty_list")}</p>
      )}
      {kinds.length ? (
        <ul className="generic-kinds">
          {kinds.slice(0, 7).map((k, i) => (
            <li key={k.id ?? k.target ?? i}>
              <span className="generic-kinds-label">{isTxt(k.label) ? tx(k.label) : isTxt(k.words) ? tx(k.words) : String(k.target ?? k.id)}</span>
              {isTxt(k.status) ? <span className="option-hint">{tx(k.status)}</span> : null}
            </li>
          ))}
        </ul>
      ) : null}
    </>
  );
}

/* ------------------------------------------------------------ numbers with units */

function TemperatureKind({ card, value, onChange }: KindProps) {
  const { t } = useSettings();
  const v = (value ?? {}) as { celsius?: number; value?: number; unit?: string };
  const units: string[] = (card.options?.units ?? ["C", "K"]).map((u: string) => (u === "C" ? "°C" : u));
  const [unit, setUnit] = useState("°C");
  const [text, setText] = useState(v.celsius !== undefined ? String(+v.celsius.toFixed(3)) : "");
  const send = (s: string, u: string) => {
    const p = parseNumberWithUnit(s, units);
    if (p.value !== null) onChange({ value: p.value, unit: (p.unit ?? u) === "°C" ? "C" : "K" });
  };
  return (
    <>
      <div className="unit-row">
        <span className="unit-row-label">{t("generic.unit")}</span>
        <div className="segmented" role="radiogroup" aria-label={t("generic.unit")}>
          {units.map((u) => (
            <button
              key={u}
              type="button"
              role="radio"
              aria-checked={u === unit}
              className={`seg ${u === unit ? "is-on" : ""}`}
              onClick={() => {
                const p = parseNumberWithUnit(text, units);
                const next = p.value === null ? text : String(+(u === "K" ? p.value + 273.15 : p.value - 273.15).toFixed(3));
                setUnit(u);
                setText(next);
                send(next, u);
              }}
            >
              {u}
            </button>
          ))}
        </div>
      </div>
      <NumberUnitInput
        id={`t-${card.id}`}
        label={t("generic.every_part")}
        text={text}
        unit={unit}
        units={units}
        size="l"
        autoFocus
        onText={(s, p) => {
          setText(s);
          if (p.unit) setUnit(p.unit);
          send(s, p.unit ?? unit);
        }}
      />
    </>
  );
}

function StateKind({ card, value, onChange }: KindProps) {
  const { tx } = useSettings();
  const unit = card.options?.unit ?? card.unit ?? "";
  const [text, setText] = useState(typeof value === "number" ? String(value) : "");
  return (
    <NumberUnitInput
      id={`s-${card.id}`}
      label={tx(card.prompt)}
      text={text}
      unit={unit}
      units={[unit]}
      size="l"
      autoFocus
      onText={(s, p) => {
        setText(s);
        onChange(p.value);
      }}
    />
  );
}

function AtKind({ card, value, onChange }: KindProps) {
  const { tx } = useSettings();
  const one = typeof value === "number" || (value !== null && typeof value === "object");
  const [d, setD] = useState<{ value: number | null; unit: TimeUnit }>({ value: typeof value === "number" ? value : 60, unit: "s" });
  useDigits((n) => (n === 1 ? onChange(null) : n === 2 ? onChange({ value: d.value ?? 0, unit: d.unit }) : undefined));
  return (
    <>
      <OptionList label={tx(card.prompt)}>
        <OptionRow index={1} label={tx(card.options?.any)} selected={!one} onSelect={() => onChange(null)} />
        <OptionRow index={2} label={tx(card.options?.one)} selected={one} onSelect={() => onChange({ value: d.value ?? 0, unit: d.unit })} />
      </OptionList>
      {one ? (
        <DurationInput
          id={`at-${card.id}`}
          label={tx(card.options?.one)}
          value={d}
          units={card.options?.units}
          onChange={(x) => {
            setD(x);
            if (x.value !== null) onChange({ value: x.value, unit: x.unit });
          }}
        />
      ) : null}
    </>
  );
}

function DurationKind({ card, value, onChange }: KindProps) {
  const { tx } = useSettings();
  const v = (value ?? card.default ?? {}) as { value?: number; unit?: TimeUnit };
  const [d, setD] = useState<{ value: number | null; unit: TimeUnit }>({ value: v.value ?? 1, unit: (v.unit as TimeUnit) ?? "h" });
  return (
    <DurationInput
      id={`d-${card.id}`}
      label={tx(card.prompt)}
      value={d}
      units={card.options?.units}
      autoFocus
      onChange={(x) => {
        setD(x);
        if (x.value !== null) onChange({ value: x.value, unit: x.unit });
      }}
    />
  );
}

/* ------------------------------------------------------------ checklists */

function ChecklistKind({ card, value, onChange }: KindProps) {
  const { t, tx } = useSettings();
  const items = ((card.options ?? []) as { id: string; label: Txt }[]).map((o) => ({ id: o.id, label: tx(o.label) }));
  const v = Array.isArray(value) ? (value as string[]) : [];
  useDigits((n) => toggleByDigit(n, items, v, onChange as (x: string[]) => void, true));
  return <Checklist label={tx(card.prompt)} items={items} value={v} onChange={onChange as (x: string[]) => void} noneLabel={t("checklist.none")} />;
}

function ZerosKind({ card, value }: KindProps) {
  const { t, tx } = useSettings();
  const flow = useFlow();
  const items = (Array.isArray(value) ? value : []) as any[];
  return (
    <ul className="zeros">
      {items.map((it, i) => (
        <li key={it.card ?? i}>
          <button type="button" className="zero-row" onClick={() => (flow.findCard(it.card) ? flow.goto(it.card) : undefined)}>
            <span className="option-label">{isTxt(it.item?.prompt) ? tx(it.item.prompt) : summarize(it.question)}</span>
            <span className="option-hint">{it.provisional ? tx(it.status) || t("generic.value") : tx(it.status) || "0"}</span>
          </button>
        </li>
      ))}
      {!items.length ? <li className="state state-empty">{tx(card.why)}</li> : null}
    </ul>
  );
}

/* ------------------------------------------------------------ choices */

function ChoiceKind({ card, value, onChange }: KindProps) {
  const { tx } = useSettings();
  const opts: any[] = Array.isArray(card.options) ? card.options : [];
  useDigits((n) => opts[n - 1] && onChange(opts[n - 1].id));
  return (
    <OptionList label={tx(card.prompt)}>
      {opts.map((o, i) => (
        <OptionRow key={o.id} index={i + 1} label={tx(o.label)} hint={isTxt(o.hint) ? tx(o.hint) : undefined} selected={(value ?? card.default) === o.id} onSelect={() => onChange(o.id)} />
      ))}
    </OptionList>
  );
}

function TypeKind({ card, value, onChange }: KindProps) {
  const { t, tx } = useSettings();
  const fams: any[] = card.options ?? [];
  const cur = (value ?? card.default) as string;
  const famOf = (id: string) => fams.find((f) => f.types.some((x: any) => x.id === id))?.id ?? fams[0]?.id;
  const [open, setOpen] = useState<string>(famOf(cur));
  useDigits((n) => {
    const f = fams[n - 1];
    if (f) {
      setOpen(f.id);
      onChange(f.default);
    }
  });
  return (
    <div className="option-list">
      {fams.map((f, i) => (
        <ExpandableOptionRow
          key={f.id}
          index={i + 1}
          label={tx(f.label)}
          open={open === f.id}
          onSelect={() => {
            setOpen(f.id);
            if (!f.types.some((x: any) => x.id === cur)) onChange(f.default);
          }}
        >
          {f.types.map((ty: any) => (
            <SubOption
              key={ty.id}
              label={tx(ty.label)}
              hint={tx(ty.says)}
              selected={cur === ty.id}
              disabled={!ty.implemented}
              reason={t("generic.not_built")}
              aside={isTxt(ty.produces) ? <span className="sub-produces">{tx(ty.produces)}</span> : null}
              onSelect={() => onChange(ty.id)}
            />
          ))}
        </ExpandableOptionRow>
      ))}
    </div>
  );
}

function RigorKind({ card, value, onChange }: KindProps) {
  const { tx } = useSettings();
  const opts: any[] = card.options ?? [];
  useDigits((n) => opts[n - 1] && onChange(opts[n - 1].id));
  return (
    <Ladder
      label={tx(card.prompt)}
      value={(value ?? card.default) as string}
      onChange={onChange}
      steps={opts.map((o) => ({ id: o.id, label: tx(o.label), hint: isTxt(o.hint) ? tx(o.hint) : undefined, meta: isTxt(o.tier_label) ? tx(o.tier_label).split(" - ")[0] : o.tier }))}
    />
  );
}

function OpenChoiceKind({ card, value, onChange }: KindProps) {
  const { t, tx } = useSettings();
  const opts: any[] = card.options ?? [];
  const [num, setNum] = useState(typeof value === "number" ? String(value) : "");
  useDigits((n) => {
    const o = opts[n - 1];
    if (o && o.ready !== false && !o.not_built) onChange(o.id === "value" ? (Number(num) as Json) : o.id);
  });
  return (
    <>
      <OptionList label={tx(card.prompt)}>
        {opts.map((o, i) => (
          <OptionRow
            key={o.id}
            index={i + 1}
            label={tx(o.label)}
            hint={isTxt(o.limits) ? tx(o.limits).slice(0, 140) : isTxt(o.hint) ? tx(o.hint) : undefined}
            disabled={!!o.not_built}
            reason={isTxt(o.not_built) ? tx(o.not_built) : t("generic.not_built")}
            aside={o.tier || o.cost ? <span className="tags">{[o.tier, o.cost].filter(Boolean).map((x: string) => <span key={x} className="tag">{x}</span>)}</span> : null}
            selected={o.id === "value" ? typeof value === "number" : value === o.id}
            onSelect={() => onChange(o.id === "value" ? (Number(num) || 0) : o.id)}
          />
        ))}
      </OptionList>
      {typeof value === "number" ? (
        <NumberUnitInput id={`v-${card.id}`} label={t("generic.value")} text={num} unit={card.options?.unit ?? ""} units={[]} onText={(s, p) => { setNum(s); if (p.value !== null) onChange(p.value); }} />
      ) : null}
    </>
  );
}

/* ------------------------------------------------------------ quantity, reduce */

function QuantityKind({ card, value, onChange }: KindProps) {
  const { tx } = useSettings();
  const [groups, setGroups] = useState<SearchGroup[] | null>(null);
  const suggested: string[] = card.options?.suggested ?? [];
  useEffect(() => {
    let dead = false;
    api.call<any>("catalog.goal_quantities").then(
      (r) => {
        if (dead) return;
        setGroups(
          (r.groups ?? []).map((g: any) => ({
            id: g.id,
            label: isTxt(g.label) ? tx(g.label) : String(g.label ?? g.id),
            items: (g.quantities ?? []).map((q: any) => ({ id: q.name, label: q.name.replace(/_/g, " "), hint: isTxt(q.help) ? tx(q.help) : undefined, meta: <span className="num">{q.unit}</span> })),
          })),
        );
      },
      () => !dead && setGroups([{ id: "s", label: "", items: suggested.map((s) => ({ id: s, label: s.replace(/_/g, " ") })) }]),
    );
    return () => {
      dead = true;
    };
  }, [card.id]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!groups) return <p className="state state-loading">…</p>;
  return <GroupedSearchList label={tx(card.prompt)} groups={groups} suggested={suggested} value={(value ?? card.default) as string} onPick={onChange} />;
}

function ReduceKind({ card, value, onChange }: KindProps) {
  const { t, tx } = useSettings();
  const offered: any[] = card.options?.offered ?? [];
  // the part's own number: the service's own sentence (B2.reduce.own), translated by key
  const own: Txt = { key: "B2.reduce.own", text: serviceEn["B2.reduce.own"] ?? "The part's own number", source: "app" };
  const rows = [{ written: "", describe: own, offered: true, refused: null, takes: null }, ...offered];
  const needsStage = (r: any) => typeof r.takes === "string" && !r.takes.includes("optional");
  useDigits((n) => {
    const r = rows[n - 1];
    if (r && r.offered && !needsStage(r)) onChange(r.written);
  });
  return (
    <OptionList label={tx(card.prompt)}>
      {rows.map((r, i) => (
        <OptionRow
          key={r.written || "own"}
          index={i + 1}
          label={r.describe ? tx(r.describe) : "—"}
          hint={r.written ? <span className="num">{r.written}</span> : undefined}
          disabled={!r.offered || needsStage(r)}
          reason={r.refused ? tx(r.refused) : needsStage(r) ? t("generic.on_stage") : undefined}
          selected={(value ?? card.default) === r.written}
          onSelect={() => onChange(r.written)}
        />
      ))}
    </OptionList>
  );
}

/* ------------------------------------------------------------ limit */

function LimitKind({ card, value, onChange }: KindProps) {
  const { tx } = useSettings();
  const opts: any[] = card.options ?? [];
  // the study's value is {choice, limit: {sense, value}, against}; an answer is {choice:'yours', sense, value} etc.
  const raw = (value ?? { choice: "none", limit: null, against: "" }) as any;
  const v = { ...raw, limit: raw.limit ?? (raw.choice === "yours" ? { sense: raw.sense ?? "not_above", value: raw.value ?? 0 } : null) };
  const criteria: any[] = opts.find((o) => o.id === "catalogue")?.criteria ?? [];
  const unit = criteria[0]?.unit ?? card.unit ?? "";
  const top = Math.max(1, ...criteria.map((c) => c.value), v.limit?.value ?? 0) * 1.4;
  const yours = (sense: string, val: number) => onChange({ choice: "yours", sense, value: val });
  useDigits((n) => {
    const o = opts[n - 1];
    if (o && o.selectable !== false) choose(o.id);
  });
  const choose = (id: string) => {
    if (id === "none") onChange({ choice: "none" });
    else if (id === "yours") yours(v.limit?.sense ?? "not_above", v.limit?.value ?? Math.round(top / 1.4));
    else if (id === "catalogue") onChange({ choice: "catalogue", against: v.against || criteria[0]?.id || "" });
  };
  return (
    <>
      <OptionList label={tx(card.prompt)}>
        {opts.map((o, i) => (
          <OptionRow
            key={o.id}
            index={i + 1}
            label={tx(o.label)}
            disabled={o.selectable === false}
            reason={isTxt(o.note) ? tx(o.note) : undefined}
            selected={v.choice === o.id}
            onSelect={() => choose(o.id)}
          />
        ))}
      </OptionList>
      {v.choice === "yours" && v.limit ? (
        <LimitLine
          label={tx(card.prompt)}
          min={0}
          max={top}
          unit={unit}
          value={v.limit.value}
          sense={v.limit.sense}
          ghosts={criteria.map((c) => ({ value: c.value, label: tx(c.label), placeholder: !!c.placeholder }))}
          onChange={(x) => yours(v.limit.sense, x)}
          onSense={(s) => yours(s, v.limit.value)}
        />
      ) : null}
      {v.choice === "catalogue" ? (
        <div className="option-list">
          {criteria.map((c) => (
            <SubOption key={c.id} label={tx(c.label)} hint={tx(c.describe)} selected={v.against === c.id} aside={c.placeholder ? <span className="tag tag-warn">placeholder</span> : null} onSelect={() => onChange({ choice: "catalogue", against: c.id })} />
          ))}
        </div>
      ) : null}
    </>
  );
}

/* ------------------------------------------------------------ loads */

function LoadsKind({ card, value, onChange }: KindProps) {
  const { tx } = useSettings();
  const opts: any[] = card.options ?? [];
  const list = (Array.isArray(value) ? value : []) as any[];
  const on = (id: string) => list.find((l) => l.load === id);
  const toggle = (o: any) => onChange(on(o.id) ? list.filter((l) => l.load !== o.id) : [...list, { load: o.id, value: o.default ?? 0, where: [], note: "" }]);
  const setVal = (id: string, x: number) => onChange(list.map((l) => (l.load === id ? { ...l, value: x } : l)));
  useDigits((n) => opts[n - 1] && toggle(opts[n - 1]));
  return (
    <div className="loads">
      {opts.slice(0, 9).map((o, i) => {
        const cur = on(o.id);
        return (
          <div key={o.id} className={`load ${cur ? "is-on" : ""}`}>
            <OptionRow index={i + 1} label={tx(o.label)} hint={tx(o.question)} selected={!!cur} onSelect={() => toggle(o)} aside={cur ? <Readout value={cur.value} unit={o.unit} size="s" digits={7} /> : <span className="num">{o.unit}</span>} />
            {cur ? (
              <div className="load-body">
                <NumberUnitInput id={`l-${o.id}`} label={tx(o.label)} text={String(cur.value ?? "")} unit={o.unit} units={[o.unit]} onText={(_, p) => p.value !== null && setVal(o.id, p.value)} />
                <div className="preset-chips">
                  {(o.typical ?? []).slice(0, 5).map((ty: any) => (
                    <button key={ty.value} type="button" className={`chip chip-preset ${cur.value === ty.value ? "is-active" : ""}`} onClick={() => setVal(o.id, ty.value)}>
                      {tx(ty.label)}
                    </button>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}

/* ------------------------------------------------------------ action, info */

function ActionKind({ card }: KindProps) {
  const { t } = useSettings();
  const flow = useFlow();
  return (
    <Button variant="secondary" size="l" busy={flow.busy} onClick={() => void flow.answer(card.id, true)}>
      {t("generic.run")}
    </Button>
  );
}

/** C3, C4 and field questions: what the value says, as sentences grouped by what they belong to */
function InfoKind({ card, value }: KindProps) {
  const { tx } = useSettings();
  const groups = useMemo(() => collectTexts(value), [value]);
  if (card.id === "C4.contract" && value && typeof value === "object") {
    const v = value as any;
    const boxes: [string, any][] = [
      ["will_answer", v.will_answer],
      ["will_not_tell", v.will_not_tell],
      ["cost", v.cost],
    ];
    return (
      <div className="contract">
        {boxes.map(([k, b]) => (
          <section key={k} className="contract-box">
            <h3 className="contract-title">{k.replace(/_/g, " ")}</h3>
            <ul>
              {collectTexts(b)
                .flatMap((g) => g.texts)
                .slice(0, 8)
                .map((x, i) => (
                  <li key={i}>{tx(x)}</li>
                ))}
            </ul>
          </section>
        ))}
      </div>
    );
  }
  return (
    <div className="info">
      {groups.slice(0, 6).map((g) => (
        <section key={g.key} className="info-group">
          <h3 className="info-key">{g.key.replace(/_/g, " ")}</h3>
          <ul>
            {g.texts.slice(0, 6).map((x, i) => (
              <li key={i} className={x.source === "core" ? "is-core" : ""}>
                {tx(x)}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function collectTexts(v: any): { key: string; texts: Txt[] }[] {
  const out = new Map<string, Txt[]>();
  const seen = new Set<string>();
  const walk = (x: any, key: string) => {
    if (!x || typeof x !== "object") return;
    if (isTxt(x)) {
      if (!seen.has(x.text)) {
        seen.add(x.text);
        out.set(key, [...(out.get(key) ?? []), x]);
      }
      return;
    }
    if (Array.isArray(x)) return x.forEach((y) => walk(y, key));
    for (const [k, y] of Object.entries(x)) walk(y, key === "_" ? k : key);
  };
  walk(v, "_");
  return [...out.entries()].map(([key, texts]) => ({ key, texts }));
}

export type { ReactNode };
