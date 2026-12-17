/**
 * B5 "Is anything acting on it from outside?" (-> loads[]).
 * Tiles for the loads that apply to this system (the service filters them),
 * ambient pressure on by default. A tile opens in place: the value, the
 * catalogue's typical values as chips, and where - parts picked on the stage
 * or in the list (none: every part). Each active load is marked on the stage.
 * Values are checked by the service as they are typed; its refusal stands under
 * the value (e.g. coolant flow must be above 0). A value is typed in one of the
 * load's display units (a pressure in kPa, bar or atm, a power in W, kW or MW)
 * and sent with that unit; the study keeps the catalogue unit.
 */
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useId, useMemo, useState } from "react";
import type { Card, Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { Button, CardHeader, EmptyState, NumberUnitInput, UnitSwitch, formatValue } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { useStageLayer, type Marker } from "../../stage/layers";
import { LoadGlyph } from "./drawings";
import { focusCard, headingId, useFace, useFly, useStagePick } from "./face";
import { useLiveAnswer } from "./live";
import { bare, convert, preferredUnit, toCatalogue, toDisplay, type DisplayUnit } from "./units";

interface LoadOption {
  id: string;
  label: Txt;
  question: Txt;
  quantity: string;
  unit: string;
  default: number | null;
  typical: { label: Txt; value: number }[];
  common: boolean;
  above: number | null;
  above_why: Txt | null;
  note: Txt | null;
  applies_when: string;
  bodies: string[];
  display_units?: DisplayUnit[];
}
interface Applied {
  load: string;
  where: string[];
  /** in `unit` (a display unit of the load); the service converts it to the catalogue unit */
  value: number | null;
  note: string;
  unit?: string;
}

const MAX_TILES = 7;

function markerFor(l: Applied, opt: LoadOption | undefined, body: string): Marker | null {
  switch (l.load) {
    case "heat_load":
      return { body, kind: "heat", strength: 0.9 };
    case "mass_flow":
      return { body, kind: "flow" };
    case "applied_stress":
    case "applied_force":
      return { body, kind: "opposed", sense: "compression" };
    case "strain_rate":
      return { body, kind: "opposed", sense: "tension" };
    case "ambient_pressure":
      return null; // around everything by default: no mark
    default:
      return opt ? { body, kind: "label", text: opt.label.text } : null;
  }
}

export function B5Face({ card }: { card: Card }) {
  const flow = useFlow();
  const fly = useFly();
  const { t, tx, locale } = useSettings();
  const m = useMotionPresets();
  const opts = (Array.isArray(card.options) ? card.options : []) as LoadOption[];
  const unitsOfLoad = (o: LoadOption | undefined): DisplayUnit[] => (o?.display_units?.length ? o.display_units : bare(o?.unit ?? ""));
  // the study's loads (catalogue units) read in the unit each reads best in
  const startRaw = ((card.answered ? card.value : card.default) ?? []) as unknown as Applied[];
  const start: Applied[] = (Array.isArray(startRaw) ? startRaw : []).map((l) => {
    const o = opts.find((x) => x.id === l.load);
    const du = preferredUnit(unitsOfLoad(o), l.value);
    return { ...l, value: l.value === null ? null : +toDisplay(l.value, du).toPrecision(10), unit: du.unit };
  });
  const [list, setList] = useState<Applied[]>(start);
  const [texts, setTexts] = useState<Record<string, string>>(() => Object.fromEntries(start.map((l) => [l.load, l.value === null ? "" : String(l.value)])));
  const [open, setOpen] = useState<string | null>(null);
  const [more, setMore] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);
  const live = useLiveAnswer(card.id);
  const L = useStageLayer(`q-loads-${useId()}`);
  const bodies = (flow.scene?.bodies ?? []).map((b) => b.name);
  const on = (id: string) => list.find((l) => l.load === id) ?? null;
  const optOf = (id: string) => opts.find((o) => o.id === id);

  // at most seven tiles: the common ones, the active ones, then the catalogue's order; the rest behind "more"
  const ordered = useMemo(() => [...opts.filter((o) => o.common || on(o.id)), ...opts.filter((o) => !o.common && !on(o.id))], [opts.length]); // eslint-disable-line react-hooks/exhaustive-deps
  const tiles = more || ordered.length <= MAX_TILES + 1 ? ordered : ordered.slice(0, MAX_TILES);
  const hidden = ordered.length - tiles.length;

  const commit = (next: Applied[]) => {
    setList(next);
    setRefusal(null);
    live.push(next as never);
  };

  const toggle = (o: LoadOption) => {
    focusCard();
    if (open === o.id) return setOpen(null);
    if (!on(o.id)) {
      const stored = o.id === "ambient_pressure" ? (o.default ?? 101325) : o.typical[0]?.value ?? o.default ?? 0;
      const du = preferredUnit(unitsOfLoad(o), stored);
      const value = +toDisplay(stored, du).toPrecision(10);
      setTexts((s) => ({ ...s, [o.id]: String(value) }));
      commit([...list, { load: o.id, where: [], value, note: "", unit: du.unit }]);
    }
    setOpen(o.id);
  };
  const off = (id: string) => {
    commit(list.filter((l) => l.load !== id));
    setOpen(null);
    focusCard();
  };
  const setValue = (id: string, value: number | null, unit?: string) => commit(list.map((l) => (l.load === id ? { ...l, value, unit: unit ?? l.unit } : l)));
  /** the display unit a load's value is in now */
  const duOf = (l: Applied | null, o: LoadOption | undefined): DisplayUnit => unitsOfLoad(o).find((u) => u.unit === l?.unit) ?? unitsOfLoad(o)[0];
  const switchUnit = (o: LoadOption, unit: string) => {
    const l = on(o.id);
    const to = unitsOfLoad(o).find((u) => u.unit === unit);
    if (!l || !to) return;
    const from = duOf(l, o);
    const value = l.value === null ? null : convert(l.value, from, to);
    setTexts((x) => ({ ...x, [o.id]: value === null ? (x[o.id] ?? "") : String(value) }));
    setValue(o.id, value, to.unit);
  };
  const setWhere = (id: string, where: string[]) => commit(list.map((l) => (l.load === id ? { ...l, where } : l)));
  const toggleWhere = (id: string, b: string) => {
    const l = on(id);
    if (!l) return;
    setWhere(id, l.where.includes(b) ? l.where.filter((x) => x !== b) : [...l.where, b]);
  };

  // every active load marked on the stage; while one is open its parts stand out
  useEffect(() => {
    const marks: Marker[] = [];
    for (const l of list) {
      for (const b of l.where.length ? l.where : bodies) {
        const mk = markerFor(l, optOf(l.load), b);
        if (mk) marks.push(mk);
      }
    }
    L.markers(marks);
    const cur = open ? on(open) : null;
    L.style(cur && cur.where.length ? Object.fromEntries(bodies.map((b) => [b, cur.where.includes(b) ? { glow: 0.6 } : { emphasis: 0.45 }])) : null);
  }, [list, open, bodies.join("|")]); // eslint-disable-line react-hooks/exhaustive-deps

  useStagePick(!!open, "body", (hit) => {
    if (open && hit?.body) toggleWhere(open, hit.body);
  });

  const submit = async () => {
    live.cancel();
    fly(list.length ? list.map((l) => tx(optOf(l.load)?.label)).join(", ") : t("question.b5.nothing"));
    const r = await flow.answer(card.id, list as never);
    setRefusal(r ? tx(r) : null);
  };

  useFace({
    onContinue: () => void submit(),
    hints: ["choose", "back"],
    onDigit: (n) => {
      const o = tiles[n - 1];
      if (o) toggle(o);
      else if (n === tiles.length + 1 && hidden) setMore(true);
    },
    onBack: () => (open ? setOpen(null) : flow.back()),
    stage: open ? "forward" : "witness",
    detailKey: `${opts.length}|${JSON.stringify(card.value)}`,
    detail: <B5Detail opts={opts} stored={(Array.isArray(card.value) ? card.value : []) as unknown as Applied[]} />,
  });

  // the service's refusal names the quantity first ("mass_flow 0 kg/s on Clad is outside ..."): it goes under that load
  const said = refusal ?? (live.refusal ? tx(live.refusal) : null) ?? (card.refusal ? tx(card.refusal) : null);
  const saidFor = said ? (list.find((l) => said.startsWith(`${optOf(l.load)?.quantity} `))?.load ?? null) : null;
  const cur = open ? optOf(open) : null;
  const curOn = open ? on(open) : null;

  return (
    <div className={`q-b5 ${open ? "is-open" : ""}`}>
      <CardHeader id={headingId(card.id)} prompt={tx(card.prompt)} why={tx(card.why)} size="s" />
      {!opts.length ? (
        <EmptyState text={t("question.b5.empty")} />
      ) : (
        <div className="q-ltiles" role="group" aria-label={tx(card.prompt)}>
          {tiles.map((o, i) => {
            const a = on(o.id);
            return (
              <button
                key={o.id}
                type="button"
                aria-pressed={!!a}
                aria-expanded={open === o.id}
                className={`q-ltile ${a ? "is-on" : ""} ${open === o.id ? "is-open" : ""} ${saidFor === o.id ? "is-refused" : ""}`}
                onClick={() => toggle(o)}
                title={tx(o.question)}
              >
                <kbd className="tile-key" aria-hidden="true">
                  {i + 1}
                </kbd>
                <LoadGlyph id={o.id} />
                <span className="q-ltile-label">{tx(o.label)}</span>
                <span className="q-ltile-value num">{a ? (a.value === null ? "–" : `${formatValue(a.value, locale)} ${a.unit ?? o.unit}`) : t("question.b5.off")}</span>
              </button>
            );
          })}
          {hidden ? (
            <button type="button" className="q-ltile q-ltile-more" onClick={() => setMore(true)}>
              <kbd className="tile-key" aria-hidden="true">
                {tiles.length + 1}
              </kbd>
              <span className="q-ltile-label">{t("question.b5.more", { n: hidden })}</span>
            </button>
          ) : null}
        </div>
      )}

      <AnimatePresence initial={false} mode="wait">
        {cur && curOn ? (
          <motion.div key={cur.id} className="q-lpanel" {...m.pop}>
            <div className="q-lpanel-head">
              <p className="q-lpanel-q">{tx(cur.question)}</p>
              <Button variant="quiet" onClick={() => off(cur.id)}>
                {t("question.b5.remove")}
              </Button>
            </div>
            <div className="q-lpanel-row">
              <NumberUnitInput
                id={`q-load-${cur.id}`}
                label={tx(cur.label)}
                text={texts[cur.id] ?? ""}
                unit={duOf(curOn, cur).unit}
                units={unitsOfLoad(cur).map((u) => u.unit)}
                autoFocus
                onFocus={(e) => e.currentTarget.select()}
                error={saidFor === cur.id ? said : null}
                onText={(s, p) => {
                  setTexts((x) => ({ ...x, [cur.id]: s }));
                  setValue(cur.id, p.value, p.unit ?? duOf(curOn, cur).unit);
                }}
              />
              {unitsOfLoad(cur).length > 1 ? <UnitSwitch units={unitsOfLoad(cur).map((u) => u.unit)} value={duOf(curOn, cur).unit} onChange={(u) => switchUnit(cur, u)} label={t("question.units")} /> : null}
            </div>
            {cur.typical.length ? (
              <div className="preset-chips">
                {cur.typical.map((ty) => (
                  <button
                    key={ty.value}
                    type="button"
                    className={`chip chip-preset ${curOn.value !== null && Math.abs(toCatalogue(curOn.value, duOf(curOn, cur)) - ty.value) <= 1e-9 * Math.max(1, Math.abs(ty.value)) ? "is-active" : ""}`}
                    onClick={() => {
                      const du = duOf(curOn, cur);
                      const v = +toDisplay(ty.value, du).toPrecision(10);
                      setTexts((x) => ({ ...x, [cur.id]: String(v) }));
                      setValue(cur.id, v, du.unit);
                    }}
                  >
                    {tx(ty.label)}
                  </button>
                ))}
              </div>
            ) : null}
            <div className="q-lwhere">
              <span className="q-lwhere-k">{t("question.b5.where")}</span>
              <button type="button" className={`chip chip-preset ${curOn.where.length === 0 ? "is-active" : ""}`} onClick={() => setWhere(cur.id, [])}>
                {tx(card.options?.where_all ?? (card as unknown as { where_all?: Txt }).where_all) || t("question.b5.every_part")}
              </button>
              {cur.bodies.map((b) => (
                <button key={b} type="button" className={`chip chip-preset ${curOn.where.includes(b) ? "is-active" : ""}`} onClick={() => toggleWhere(cur.id, b)}>
                  {b}
                </button>
              ))}
              <span className="q-pick-hint">{t("question.b5.where_hint")}</span>
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
      {said && !saidFor ? (
        <p className="refusal" role="alert">
          {said}
        </p>
      ) : null}
      {said && saidFor && saidFor !== open ? (
        <p className="refusal" role="alert">
          {said}
        </p>
      ) : null}
    </div>
  );
}

function B5Detail({ opts, stored }: { opts: LoadOption[]; stored: Applied[] }) {
  const { t, tx, locale } = useSettings();
  return (
    <section className="facts-section q-detail">
      {stored.length ? (
        <dl className="facts">
          <div className="fact">
            <dt>{t("question.b5.detail.stored")}</dt>
            <dd className="num fact-code">
              {stored.map((l) => `${l.load} ${l.value === null ? "-" : formatValue(l.value, locale, 8)} ${opts.find((o) => o.id === l.load)?.unit ?? ""}${l.where.length ? ` @ ${l.where.join(", ")}` : ""}`).join("  ·  ")}
            </dd>
          </div>
        </dl>
      ) : null}
      <ul className="q-detail-list">
        {opts.map((o) => (
          <li key={o.id}>
            <p className="q-detail-k">
              {tx(o.label)} <span className="num q-detail-code">{o.id} · {o.unit}</span>
            </p>
            {o.note ? <p>{tx(o.note)}</p> : null}
            {o.above !== null ? (
              <p className="q-detail-note">
                {t("question.b5.detail.above", { v: formatValue(o.above, locale), u: o.unit })} {o.above_why ? tx(o.above_why) : ""}
              </p>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}
