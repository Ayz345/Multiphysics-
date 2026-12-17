/**
 * Repeat a part (geometry.set_repeat, g4placement's rules): a grid, a ring or
 * a list of places. A small door on a part, never in the main line.
 *
 * The two limits are said in plain words before anything is sent, and the
 * Continue waits while either is broken: at most 49 copies in the whole
 * study (every rule together), and a repeated part holds no other part.
 * The stage shows the copies as ghosts where they will stand; the part's own
 * body steps aside (a ring has no copy where the part stands).
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { api, Refused, type LengthUnit } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { Button, Switch } from "../../components";
import { useStageLayer } from "../../stage/layers";
import { stage } from "../../stage/Stage";
import { UNIT_TO_M, formatNumber } from "../../system/geometry";
import { num, numText, useDoorControl, useSettled, type DoorProps } from "./door";
import { Ghosts } from "./ghosts";
import { MOST_COPIES, copiesElsewhere, copiesOf, ruleOffsets, stageIds, type RepeatRule } from "./parts";

type Kind = "grid" | "ring" | "list";
const XYZ = ["x", "y", "z"] as const;

export function RepeatDoor({ part, parts, control, onDone }: DoorProps) {
  const flow = useFlow();
  const { t, tx, locale } = useSettings();
  const L = useStageLayer("system-repeat");
  const p = part!;
  const unit = (p.body.position.unit ?? "cm") as LengthUnit;
  const k = UNIT_TO_M[unit];
  const ext = (p.body.extent_m ?? [0.01, 0.01, 0.01]).map((e) => e / k);
  const nice = (v: number) => numText(+v.toPrecision(2));
  const had = p.rule;

  const [kind, setKind] = useState<Kind>(had?.kind ?? "grid");
  const [counts, setCounts] = useState<string[]>(had?.kind === "grid" ? had.counts.map(String) : ["3", "1", "1"]);
  const [pitch, setPitch] = useState<string[]>(had?.kind === "grid" ? had.pitch.map(numText) : ext.map((e) => nice(e * 3)));
  const [count, setCount] = useState(had?.kind === "ring" ? String(had.count) : "6");
  const [radius, setRadius] = useState(had?.kind === "ring" ? numText(had.radius) : nice(Math.max(ext[0], ext[1]) * 4));
  const [ringAxis, setRingAxis] = useState<"x" | "y" | "z">(had?.kind === "ring" ? ringAxisOf(had.axis) : "z");
  const [start, setStart] = useState(had?.kind === "ring" ? numText(had.start_angle ?? 0) : "0");
  const [outward, setOutward] = useState(had?.kind === "ring" ? !!had.face_outward : false);
  const [places, setPlaces] = useState<string[][]>(
    had?.kind === "list" ? had.places.map((q) => q.pos.map(numText)) : [["0", "0", "0"], [nice(ext[0] * 3), "0", "0"]],
  );
  const [refusal, setRefusal] = useState<string | null>(null);

  /* the rule as typed (null while a number is missing) */
  const rule: RepeatRule | null = useMemo(() => {
    if (kind === "grid") {
      const c = counts.map((s) => num(s));
      const q = pitch.map((s) => num(s) ?? 0);
      if (c.some((n) => n === null || !Number.isInteger(n) || (n as number) < 1)) return null;
      return { kind, counts: c as [number, number, number], pitch: q as [number, number, number] };
    }
    if (kind === "ring") {
      const n = num(count);
      const r = num(radius);
      if (n === null || !Number.isInteger(n) || n < 1 || r === null) return null;
      return { kind, count: n, radius: r, axis: ringAxis === "x" ? [1, 0, 0] : ringAxis === "y" ? [0, 1, 0] : [0, 0, 1], start_angle: num(start) ?? 0, face_outward: outward };
    }
    const ps = places.map((row) => row.map((s) => num(s)));
    if (!ps.length || ps.some((row) => row.some((v) => v === null))) return null;
    return { kind, places: ps.map((row) => ({ pos: row as [number, number, number] })) };
  }, [kind, counts, pitch, count, radius, ringAxis, start, outward, places]);

  /* plain words before the service has to refuse */
  const elsewhere = copiesElsewhere(parts, p.name);
  const made = rule ? copiesOf(rule) : 0;
  const total = elsewhere + made;
  const children = parts.filter((q) => q.body.mother === p.name).map((q) => q.name);
  const problems: string[] = [];
  if (children.length) problems.push(t("a2.repeat.children", { name: p.name, list: children.join(", ") }));
  if (rule && total > MOST_COPIES) problems.push(elsewhere ? t("a2.repeat.too_many_all", { n: total, most: MOST_COPIES, here: made, other: elsewhere }) : t("a2.repeat.too_many", { n: total, most: MOST_COPIES }));
  if (rule?.kind === "grid") rule.counts.forEach((c, i) => c > 1 && !rule.pitch[i] && problems.push(t("a2.repeat.pitch_zero", { n: c, axis: XYZ[i] })));
  if (rule?.kind === "ring" && !(rule.radius > 0)) problems.push(t("a2.repeat.radius_zero"));
  if (!rule) problems.push(t(kind === "list" ? "a2.repeat.list.incomplete" : "a2.repeat.incomplete"));

  /* stage: the copies as ghosts; the part's own body (or its copies now) step aside */
  const ghosts = useRef<Ghosts | null>(null);
  useEffect(() => {
    ghosts.current = new Ghosts();
    return () => ghosts.current?.destroy();
  }, []);
  useEffect(() => {
    L.style(Object.fromEntries(stageIds(p).map((id) => [id, { emphasis: 0.12 }])));
  }, [L, p]);
  const centres = useMemo(() => {
    if (!rule || made > 200) return [];
    const b = p.body;
    return ruleOffsets(rule).map(({ offset, turn }) => ({
      centreM: [b.centre_m[0] + offset[0] * k, b.centre_m[1] + offset[1] * k, b.centre_m[2] + offset[2] * k] as [number, number, number],
      turn: turn ?? b.rotation,
    }));
  }, [rule, made, p, k]);
  useEffect(() => {
    const b = p.body;
    if (!b.size_m || !(b.shape === "box" || b.shape === "tube" || b.shape === "sphere")) return;
    const over = total > MOST_COPIES || children.length > 0;
    ghosts.current?.bodies(centres.map((c) => ({ shape: b.shape as "box", sizeM: b.size_m!, centreM: c.centreM, turn: c.turn, strength: over ? 0.45 : 1 })));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [centres, total]);
  useSettled(JSON.stringify(rule), () => {
    const pts = centres.length ? centres.map((c) => c.centreM) : [p.body.centre_m];
    const lo = [0, 1, 2].map((i) => Math.min(...pts.map((q) => q[i])));
    const hi = [0, 1, 2].map((i) => Math.max(...pts.map((q) => q[i])));
    const reach = Math.max(...(p.body.extent_m ?? [0.01, 0.01, 0.01]));
    stage.frameSphere([0, 1, 2].map((i) => (lo[i] + hi[i]) / 2) as [number, number, number], Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) / 2 + reach * 1.6);
  }, 450);

  const send = async (r: RepeatRule | null) => {
    try {
      await flow.geometry(() => api.call("geometry.set_repeat", r ? { name: p.name, rule: r } : { name: p.name }) as never);
      ghosts.current?.clear();
      onDone([p.name]);
    } catch (e) {
      if (e instanceof Refused) setRefusal(tx(e.text));
    }
  };
  useDoorControl(control, { can: !flow.busy && !!rule && !children.length && total <= MOST_COPIES, label: t("a2.repeat.keep"), submit: () => rule && void send(rule) });

  const set = (f: () => void) => {
    setRefusal(null);
    f();
  };
  const small = (id: string, label: string, value: string, onValue: (v: string) => void, suffix?: string) => (
    <label className="rp-in" key={id}>
      <span className="rp-k">{label}</span>
      <input id={id} className="rp-v num" inputMode="decimal" value={value} onChange={(e) => set(() => onValue(e.target.value))} onFocus={(e) => e.currentTarget.select()} />
      {suffix ? <span className="rp-u num">{suffix}</span> : null}
    </label>
  );

  return (
    <div className="rp">
      <div className="segmented rp-kinds" role="radiogroup" aria-label={t("a2.repeat.kind")}>
        {(["grid", "ring", "list"] as Kind[]).map((x) => (
          <button key={x} type="button" role="radio" aria-checked={kind === x} className={`seg ${kind === x ? "is-on" : ""}`} onClick={() => set(() => setKind(x))}>
            {t(`a2.repeat.${x}`)}
          </button>
        ))}
      </div>
      <p className="sys-note">{t(`a2.repeat.${kind}.hint`)}</p>

      {kind === "grid" ? (
        <div className="rp-grid">
          <span className="rp-row-k">{t("a2.repeat.counts")}</span>
          {XYZ.map((ax, i) => small(`rp-c-${ax}`, ax, counts[i], (v) => setCounts((c) => c.map((x, j) => (j === i ? v : x))), "×"))}
          <span className="rp-row-k">{t("a2.repeat.pitch")}</span>
          {XYZ.map((ax, i) => small(`rp-p-${ax}`, ax, pitch[i], (v) => setPitch((c) => c.map((x, j) => (j === i ? v : x))), unit))}
        </div>
      ) : null}

      {kind === "ring" ? (
        <>
          <div className="rp-grid">
            <span className="rp-row-k">{t("a2.repeat.ring.how")}</span>
            {small("rp-count", t("a2.repeat.count"), count, setCount, "×")}
            {small("rp-radius", t("a2.repeat.radius"), radius, setRadius, unit)}
            {small("rp-start", t("a2.repeat.start"), start, setStart, "°")}
          </div>
          <div className="unit-row">
            <span className="unit-row-label">{t("a2.repeat.about")}</span>
            <div className="segmented" role="radiogroup" aria-label={t("a2.repeat.about")}>
              {XYZ.map((x) => (
                <button key={x} type="button" role="radio" aria-checked={ringAxis === x} className={`seg num ${ringAxis === x ? "is-on" : ""}`} onClick={() => set(() => setRingAxis(x))}>
                  {x}
                </button>
              ))}
            </div>
          </div>
          <Switch id="rp-out" checked={outward} onChange={(v) => set(() => setOutward(v))} label={t("a2.repeat.outward")} hint={t("a2.repeat.outward.hint")} />
        </>
      ) : null}

      {kind === "list" ? (
        <div className="rp-list">
          {places.map((row, i) => (
            <div className="rp-place" key={i}>
              <span className="rp-row-k num">{i + 1}</span>
              {XYZ.map((ax, j) => small(`rp-l-${i}-${ax}`, ax, row[j], (v) => setPlaces((ps) => ps.map((r, a) => (a === i ? r.map((x, b) => (b === j ? v : x)) : r)))))}
              <span className="rp-u num">{unit}</span>
            </div>
          ))}
          <Button variant="quiet" onClick={() => set(() => setPlaces((ps) => [...ps, ["0", "0", "0"]]))} disabled={places.length >= MOST_COPIES}>
            {t("a2.repeat.place.add")}
          </Button>
        </div>
      ) : null}

      <div className="rp-sum">
        <span className="rp-n num">{rule ? formatNumber(made, locale) : "–"}</span>
        <span className="rp-n-k">{t("a2.repeat.copies")}</span>
        <span className="rp-limit">{t("a2.repeat.limits", { most: MOST_COPIES, used: elsewhere })}</span>
      </div>
      {problems.length ? (
        <ul className="rp-problems" role="status">
          {problems.map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
      ) : null}
      {refusal ? (
        <p className="refusal" role="alert">
          {refusal}
        </p>
      ) : null}
      {had ? (
        <Button variant="quiet" className="sys-off" onClick={() => void send(null)}>
          {t("a2.repeat.off")}
        </Button>
      ) : null}
    </div>
  );
}

function ringAxisOf(a: [number, number, number] | string): "x" | "y" | "z" {
  if (typeof a === "string") return a === "x" || a === "y" ? a : "z";
  return a[0] ? "x" : a[1] ? "y" : "z";
}
