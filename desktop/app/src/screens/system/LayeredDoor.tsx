/**
 * A2-Layered (geometry.add_layered): a part in rings, from the inside out.
 *
 * The card draws the cross-section: the first layer is the solid middle, each
 * next one a ring around it; a ring grows as its thickness is typed. The stage
 * shows the same thing as a half section (ghosts.ts), cut towards the camera.
 * Nothing is sent until Continue: then one add_layered call, and the service's
 * refusal is said under the field it names (its "Layer L2" is our layer 2).
 */
import { motion } from "motion/react";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type MutableRefObject } from "react";
import { api, Refused, type LengthUnit } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { Button, EmptyState, NumberUnitInput, SearchBox, TextInput, UnitSwitch } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { stage } from "../../stage/Stage";
import { UNIT_TO_M, formatNumber } from "../../system/geometry";
import { num, numText, useDoorControl, useSettled, type DoorProps } from "./door";
import { Ghosts } from "./ghosts";
import { LENGTH_UNITS, takenNames } from "./parts";

type Shape = "sphere" | "tube";

export function LayeredDoor({ parts, control, onDone, lastUnit, pickRef }: DoorProps & { lastUnit: LengthUnit; pickRef: MutableRefObject<((what: string | number) => void) | null> }) {
  const flow = useFlow();
  const { t, tx, locale } = useSettings();
  const m = useMotionPresets();
  const taken = useMemo(() => takenNames(flow.scene?.bodies ?? []), [flow.scene]);
  const [name, setName] = useState(() => {
    const word = t("a2.layered.default");
    for (let n = 1; ; n++) {
      const c = n === 1 ? word : `${word} ${n}`;
      if (!taken.has(`${c}_L1`) && !taken.has(c)) return c;
    }
  });
  const [shape, setShape] = useState<Shape>("sphere");
  const [unit, setUnit] = useState<LengthUnit>(lastUnit);
  const k0 = UNIT_TO_M.cm / UNIT_TO_M[lastUnit];
  const [rings, setRings] = useState<string[]>([numText(3 * k0), numText(1 * k0)]);
  const [length, setLength] = useState(numText(12 * k0));
  const [centre, setCentre] = useState<string[]>(["0", "0", "0"]);
  const [active, setActive] = useState<number | null>(0);
  const [refusal, setRefusal] = useState<{ text: string; field: string } | null>(null);
  const lastField = useRef<HTMLInputElement | null>(null);

  const thick = rings.map((r) => num(r));
  const radii: number[] = [];
  let acc = 0;
  for (const v of thick) {
    acc += Math.max(0, v ?? 0);
    radii.push(acc);
  }
  const outer = radii[radii.length - 1] ?? 0;
  const k = UNIT_TO_M[unit];
  /* where the layers sit: standing free, or inside a part (geometry.add_layered `mother`);
     the centre is then measured from that part's centre, as a part's position is */
  const [mother, setMother] = useState("World");
  const [motherQ, setMotherQ] = useState("");
  const [motherNote, setMotherNote] = useState<string | null>(null);
  const motherChoices = parts.filter((p) => !p.copies.length);
  const shownMothers = motherQ.trim() ? motherChoices.filter((p) => p.name.toLowerCase().includes(motherQ.trim().toLowerCase())) : motherChoices;
  const motherRows = ["World", ...shownMothers.map((p) => p.name)];
  if (mother !== "World" && !motherRows.includes(mother)) motherRows.splice(1, 0, mother);
  const motherCentre = mother === "World" ? [0, 0, 0] : (parts.find((p) => p.name === mother)?.body.centre_m ?? [0, 0, 0]);
  const chooseMother = (name: string) => {
    setRefusal(null);
    setMotherNote(null);
    setMother((m0) => (m0 === name ? "World" : name));
  };
  pickRef.current = (what: string | number) => {
    if (typeof what === "number") {
      const mo = motherRows[what - 1];
      if (mo) setMother(mo);
      return;
    }
    const name = what;
    if (motherChoices.some((p) => p.name === name)) chooseMother(name);
    else if (parts.some((p) => p.name === name && p.copies.length)) setMotherNote(t("a2.mother.repeated", { name }));
  };
  useEffect(() => () => void (pickRef.current = null), [pickRef]);
  const centreM = centre.map((c, i) => motherCentre[i] + (num(c) ?? 0) * k) as [number, number, number];
  const lengthV = num(length) ?? 0;

  /* ---------------- stage: the half section */
  const ghosts = useRef<Ghosts | null>(null);
  useEffect(() => {
    ghosts.current = new Ghosts();
    return () => ghosts.current?.destroy();
  }, []);
  useEffect(() => {
    ghosts.current?.section({ shape, centreM, radii: radii.map((r) => r * k), lengthM: lengthV * k, active });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shape, JSON.stringify(radii), JSON.stringify(centreM), lengthV, unit, active]);
  useSettled(`${shape}|${outer}|${lengthV}|${unit}|${centre.join(",")}|${mother}`, () => {
    const r = Math.max(outer * k, shape === "tube" ? Math.hypot(outer * k, (lengthV * k) / 2) : 0, 0.004);
    stage.frameSphere(centreM, r * 1.7);
  });

  /* ---------------- sending */
  const submit = async () => {
    const nm = name.trim();
    if (!nm) return setRefusal({ text: t("a2.layered.name.missing"), field: "name" });
    const bad = thick.findIndex((v) => v === null || !(v > 0));
    if (bad >= 0) return setRefusal({ text: t("a2.layered.ring.missing", { n: bad + 1 }), field: `ring-${bad}` });
    try {
      const r = await flow.geometry(() =>
        api.addLayered({
          name: nm,
          shape,
          thicknesses: thick as number[],
          ...(shape === "tube" ? { length: lengthV } : {}),
          unit,
          centre: { x: num(centre[0]) ?? 0, y: num(centre[1]) ?? 0, z: num(centre[2]) ?? 0 },
          pos_unit: unit,
          ...(mother !== "World" ? { mother } : {}),
        }),
      );
      ghosts.current?.clear();
      onDone(r.names);
    } catch (e) {
      if (!(e instanceof Refused)) return;
      const text = e.text.text;
      const layer = /Layer L(\d+)/.exec(text);
      const field = layer ? `ring-${Number(layer[1]) - 1}` : /length/i.test(text) ? "length" : e.code === "bad_name" ? "name" : e.code === "bad_mother" ? "mother" : "form";
      setRefusal({ text: tx(e.text), field });
    }
  };
  useDoorControl(control, { can: !flow.busy, label: t("a2.layered.keep"), submit: () => void submit() });

  const errorAt = (f: string) => (refusal?.field === f ? refusal.text : null);
  const edit = (f: () => void) => {
    setRefusal(null);
    f();
  };
  const switchUnit = (u: LengthUnit) => {
    const c = UNIT_TO_M[unit] / UNIT_TO_M[u];
    const conv = (s: string) => (num(s) === null ? s : numText((num(s) as number) * c));
    setRings((rs) => rs.map(conv));
    setLength(conv);
    setCentre((cs) => cs.map(conv));
    setUnit(u);
  };
  const addRing = () => {
    if (rings.length >= 12) return;
    setRings((rs) => [...rs, ""]);
    setActive(rings.length);
    window.setTimeout(() => document.getElementById(`lay-ring-${rings.length}`)?.focus(), 30);
  };
  const removeRing = (i: number) => {
    setRings((rs) => rs.filter((_, j) => j !== i));
    setActive(null);
  };
  const order = [...rings.map((_, i) => `lay-ring-${i}`), ...(shape === "tube" ? ["lay-length"] : [])];
  const onEnter = (id: string) => (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== "Enter") return;
    const i = order.indexOf(id);
    if (i >= 0 && i < order.length - 1) {
      e.preventDefault();
      document.getElementById(order[i + 1])?.focus();
    }
    // the last field: Enter is Continue (the shell's)
  };

  /* ---------------- the cross-section drawing */
  const R = 64;
  const scale = outer > 0 ? R / outer : 0;
  const shades = rings.map((_, i) => (rings.length > 1 ? 0.16 + 0.24 * (i / (rings.length - 1)) : 0.3));

  return (
    <div className="lay">
      <div className="lay-top">
        <TextInput
          id="lay-name"
          label={t("a2.layered.name")}
          value={name}
          maxLength={50}
          onChange={(e) => edit(() => setName(e.target.value))}
          error={errorAt("name")}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              document.getElementById("lay-ring-0")?.focus();
            }
          }}
        />
        <div className="lay-shape">
          <span className="field-label">{t("a2.layered.shape")}</span>
          <div className="segmented" role="radiogroup" aria-label={t("a2.layered.shape")}>
            {(["sphere", "tube"] as Shape[]).map((s) => (
              <button key={s} type="button" role="radio" aria-checked={shape === s} className={`seg ${shape === s ? "is-on" : ""}`} onClick={() => edit(() => setShape(s))}>
                {t(`a2.layered.${s}`)}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="lay-body">
        <figure className="lay-fig">
          <svg className="lay-drawing" width={R * 2 + 16} height={R * 2 + 16} viewBox={`${-R - 8} ${-R - 8} ${R * 2 + 16} ${R * 2 + 16}`} role="img" aria-label={t("a2.layered.drawing", { n: rings.length })}>
            <circle r={R + 6} fill="none" stroke="rgba(255,255,255,0.08)" strokeDasharray="2 4" />
            {[...radii].map((_, j) => radii.length - 1 - j).map((i) => (
              <motion.circle
                key={i}
                initial={false}
                animate={{ r: Math.max(0, radii[i] * scale) }}
                transition={m.reduce ? { duration: 0 } : { type: "spring", stiffness: 300, damping: 30 }}
                fill={`rgb(${Math.round(30 + shades[i] * 140)},${Math.round(30 + shades[i] * 140)},${Math.round(34 + shades[i] * 140)})`}
                stroke={active === i ? "#fff" : "rgba(255,255,255,0.35)"}
                strokeWidth={active === i ? 1.4 : 0.8}
              />
            ))}
            {radii.map((r, i) => {
              const inner = i ? radii[i - 1] : 0;
              const mid = ((inner + r) / 2) * scale;
              return r > inner ? (
                <text key={i} x={mid} y={3.5} className="lay-ring-no" textAnchor="middle" opacity={r - inner > outer * 0.07 ? 1 : 0}>
                  {i + 1}
                </text>
              ) : null;
            })}
          </svg>
          <figcaption className="lay-outer num">{outer > 0 ? t("a2.layered.outer", { d: `${formatNumber(outer * 2, locale)} ${unit}` }) : " "}</figcaption>
        </figure>

        <div className="lay-rings">
          <div className="lay-rings-head">
            <span className="unit-row-label">{t("a2.layered.rings")}</span>
            <UnitSwitch units={LENGTH_UNITS} value={unit} onChange={(u) => switchUnit(u as LengthUnit)} label={t("a2.unit")} />
          </div>
          <ol className="lay-list" aria-label={t("a2.layered.rings")}>
            {rings.map((r, i) => (
              <li key={i} className={`lay-ring ${active === i ? "is-active" : ""}`}>
                <NumberUnitInput
                  id={`lay-ring-${i}`}
                  ref={i === rings.length - 1 ? lastField : undefined}
                  label={i === 0 ? t("a2.layered.middle") : t("a2.layered.ring", { n: i + 1 })}
                  text={r}
                  unit={unit}
                  units={LENGTH_UNITS}
                  autoFocus={i === 0}
                  error={errorAt(`ring-${i}`)}
                  onText={(text) => edit(() => setRings((rs) => rs.map((x, j) => (j === i ? text : x))))}
                  onFocus={(e) => {
                    setActive(i);
                    e.currentTarget.select();
                  }}
                  onKeyDown={onEnter(`lay-ring-${i}`)}
                />
                {rings.length > 1 && i === rings.length - 1 ? (
                  <button type="button" className="part-icon lay-drop" aria-label={t("a2.layered.drop", { n: i + 1 })} title={t("a2.layered.drop", { n: i + 1 })} onClick={() => removeRing(i)}>
                    <svg width="11" height="11" viewBox="0 0 11 11" stroke="currentColor" strokeWidth="1.15" aria-hidden="true">
                      <path d="M2 2 L9 9 M9 2 L2 9" strokeLinecap="round" />
                    </svg>
                  </button>
                ) : (
                  <span className="lay-drop-space" />
                )}
              </li>
            ))}
          </ol>
          <Button variant="quiet" className="lay-add" onClick={addRing} disabled={rings.length >= 12}>
            {t("a2.layered.add")}
          </Button>
        </div>
      </div>

      <div className="lay-where">
        {shape === "tube" ? (
          <>
            <span className="rp-row-k">{t("a2.field.length")}</span>
            <label className="rp-in lay-len">
              <input
                id="lay-length"
                className="rp-v num"
                inputMode="decimal"
                value={length}
                aria-label={`${t("a2.field.length")} (${unit})`}
                onChange={(e) => edit(() => setLength(e.target.value))}
                onFocus={(e) => {
                  setActive(null);
                  e.currentTarget.select();
                }}
                onKeyDown={onEnter("lay-length")}
              />
              <span className="rp-u num">{unit}</span>
            </label>
            {errorAt("length") ? (
              <p className="refusal lay-len-err" role="alert">
                {errorAt("length")}
              </p>
            ) : null}
          </>
        ) : null}
        <span className="rp-row-k">{t("a2.layered.centre")}</span>
        {["x", "y", "z"].map((ax, i) => (
          <label key={ax} className="rp-in">
            <span className="rp-k num">{ax}</span>
            <input
              className="rp-v num lay-c-in"
              inputMode="decimal"
              value={centre[i]}
              aria-label={`${t("a2.layered.centre")} ${ax} (${unit})`}
              onChange={(e) => edit(() => setCentre((cs) => cs.map((c, j) => (j === i ? e.target.value : c))))}
              onFocus={(e) => {
                setActive(null);
                e.currentTarget.select();
              }}
            />
          </label>
        ))}
      </div>
      <div className="lay-mother">
        <span className="rp-row-k" title={mother === "World" ? t("a2.layered.mother.hint") : t("a2.layered.mother.from", { name: mother })}>
          {t("a2.inside")}
        </span>
        {motherChoices.length ? (
          <div className="lay-mother-pick">
            {motherChoices.length > 6 ? <SearchBox value={motherQ} onValue={setMotherQ} label={t("a2.mother.search")} placeholder={t("a2.mother.search")} className="sys-search sys-search-s" /> : null}
            <div className="lay-mother-pills" role="radiogroup" aria-label={t("a2.inside")}>
              {motherRows.slice(0, 9).map((mo, i) => (
                <button key={mo} type="button" role="radio" aria-checked={mother === mo} className={`lay-pill ${mother === mo ? "is-on" : ""}`} onClick={() => setMother(mo)}>
                  <kbd>{i + 1}</kbd>
                  {mo === "World" ? t("a2.mother.world") : t("a2.mother.inside", { name: mo })}
                </button>
              ))}
            </div>
            {motherQ && !shownMothers.length ? <EmptyState text={t("a2.search.none", { q: motherQ.trim() })} /> : null}
          </div>
        ) : (
          <p className="sys-note lay-mother-note">{t("a2.mother.none")}</p>
        )}
        {motherNote ? (
          <p className="sys-warn" role="status">
            {motherNote}
          </p>
        ) : null}
        {refusal?.field === "mother" ? (
          <p className="refusal" role="alert">
            {refusal.text}
          </p>
        ) : null}
      </div>
      {refusal?.field === "form" ? (
        <p className="refusal" role="alert">
          {refusal.text}
        </p>
      ) : null}
    </div>
  );
}
