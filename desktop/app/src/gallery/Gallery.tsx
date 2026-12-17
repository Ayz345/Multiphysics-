/**
 * ?gallery            every shared component, on glass over the stage
 * ?gallery=inputs     duration, limit line, readout, search list
 * ?gallery=choices    checklist, ladder, expandable rows
 * ?gallery=charts     line with limit and regions, histogram, tornado, heat map
 * ?gallery=stage      stage layers: tint + legend, markers, presets, pick modes
 * A development page; not reachable from the app.
 */
import { useEffect, useMemo, useState } from "react";
import { useSettings } from "../app/settings";
import {
  Checklist,
  DurationInput,
  ExpandableOptionRow,
  GlassCard,
  GroupedSearchList,
  HeatMap,
  Histogram,
  Ladder,
  LimitLine,
  LineChart,
  Readout,
  SubOption,
  Tornado,
  type DurationValue,
  type Sense,
} from "../components";
import { stage } from "../stage/Stage";
import { layer, type PickHit, type PickMode } from "../stage/layers";
import type { CameraPreset } from "../stage/layers";
import { stageBodyFromScene } from "../stage/types";
import type { SceneBody } from "../api/types";

const SECTIONS = ["inputs", "choices", "charts", "stage"] as const;
type Section = (typeof SECTIONS)[number];

export function Gallery() {
  const q = new URLSearchParams(location.search).get("gallery");
  const section = (SECTIONS as readonly string[]).includes(q ?? "") ? (q as Section) : null;
  const { t } = useSettings();
  return (
    <div className={`gallery ${section === "stage" ? "is-stage" : ""}`}>
      <header className="gallery-head">
        <h1 className="gallery-title">{t("gallery.title")}</h1>
        <nav className="gallery-nav">
          {SECTIONS.map((s) => (
            <a key={s} href={`?gallery=${s}`} className={s === section ? "is-on" : ""}>
              {s}
            </a>
          ))}
        </nav>
      </header>
      {!section || section === "inputs" ? <Inputs /> : null}
      {!section || section === "choices" ? <Choices /> : null}
      {!section || section === "charts" ? <Charts /> : null}
      {!section || section === "stage" ? <StageDemo /> : null}
    </div>
  );
}

function Inputs() {
  const [d, setD] = useState<DurationValue>({ value: 40, unit: "year" });
  const [limit, setLimit] = useState(1073);
  const [sense, setSense] = useState<Sense>("not_above");
  const [q, setQ] = useState<string | null>("temperature");
  return (
    <section className="gallery-grid">
      <GlassCard width="auto" className="gallery-card">
        <h2 className="gallery-label">DurationInput</h2>
        <DurationInput id="g-dur" label="How long shall we watch it?" value={d} onChange={setD} />
      </GlassCard>
      <GlassCard width="auto" className="gallery-card">
        <h2 className="gallery-label">LimitLine</h2>
        <LimitLine
          label="Limit"
          min={0}
          max={2000}
          unit="K"
          value={limit}
          sense={sense}
          onChange={setLimit}
          onSense={setSense}
          ghosts={[
            { value: 1700, label: "Melting point", placeholder: true },
            { value: 1173, label: "Creep" },
          ]}
        />
      </GlassCard>
      <GlassCard width="auto" className="gallery-card">
        <h2 className="gallery-label">Readout</h2>
        <div className="gallery-readouts">
          <Readout value={742.3} unit="°C" sigma={3.1} size="l" provenance={{ source: "stack_1d, run 2026-11-29", detail: "max over Fuel, t = 4.2 h" }} />
          <Readout value={1262400000} unit="s" size="m" />
          <Readout value={0.00042} unit="m" size="s" />
        </div>
      </GlassCard>
      <GlassCard width="auto" className="gallery-card">
        <h2 className="gallery-label">GroupedSearchList</h2>
        <GroupedSearchList
          label="Which number?"
          value={q}
          onPick={setQ}
          suggested={["temperature", "stress_vm", "dose"]}
          max={4}
          groups={[
            { id: "thermal", label: "Heat", items: [{ id: "temperature", label: "temperature", hint: "How hot it is", meta: "K" }, { id: "heat_flux", label: "heat flux", meta: "W/m²" }] },
            { id: "mech", label: "Mechanics", items: [{ id: "stress_vm", label: "von Mises stress", meta: "Pa" }, { id: "strain", label: "strain", meta: "1" }] },
            { id: "rad", label: "Radiation", items: [{ id: "dose", label: "absorbed dose", meta: "Gy" }, { id: "flux", label: "neutron flux", meta: "n/cm²/s" }] },
          ]}
        />
      </GlassCard>
    </section>
  );
}

function Choices() {
  const [fixed, setFixed] = useState<string[]>(["Coolant"]);
  const [rigor, setRigor] = useState("design");
  const [open, setOpen] = useState("see");
  const [type, setType] = useState("transient");
  return (
    <section className="gallery-grid">
      <GlassCard width="auto" className="gallery-card">
        <h2 className="gallery-label">Checklist</h2>
        <Checklist
          label="Held parts"
          noneLabel="None"
          value={fixed}
          onChange={setFixed}
          items={[
            { id: "Fuel", label: "Fuel" },
            { id: "Cladding", label: "Cladding" },
            { id: "Coolant", label: "Coolant", hint: "held at 290 °C" },
          ]}
        />
      </GlassCard>
      <GlassCard width="auto" className="gallery-card">
        <h2 className="gallery-label">Ladder</h2>
        <Ladder
          label="Rigor"
          value={rigor}
          onChange={setRigor}
          steps={[
            { id: "sizing", label: "Rough sizing", hint: "I want to know if this is even close", meta: "minutes" },
            { id: "design", label: "Design work", hint: "numbers I will act on", meta: "an hour" },
            { id: "publication", label: "Publishable", hint: "I will have to defend these", meta: "hours" },
            { id: "safety", label: "Safety or licensing case", hint: "somebody audits this", meta: "a day" },
          ]}
        />
      </GlassCard>
      <GlassCard width="auto" className="gallery-card gallery-wide">
        <h2 className="gallery-label">ExpandableOptionRow</h2>
        <div className="option-list">
          {[
            { id: "see", label: "I want to see what will happen", types: [["transient", "Watch it happen"], ["steady_state", "Find where it settles"]] },
            { id: "limit", label: "Does it cross a limit, and when?", types: [["event", "Find when it crosses a line"], ["lifetime", "How long will it last"]] },
            { id: "value", label: "I am looking for the right value", types: [["design_point", "Find the value that works"], ["optimise", "Find the best"]] },
          ].map((f, i) => (
            <ExpandableOptionRow key={f.id} index={i + 1} label={f.label} open={open === f.id} onSelect={() => setOpen(f.id)}>
              {f.types.map(([id, label]) => (
                <SubOption key={id} label={label} selected={type === id} onSelect={() => setType(id)} disabled={id === "optimise"} reason="Not built yet" />
              ))}
            </ExpandableOptionRow>
          ))}
        </div>
      </GlassCard>
    </section>
  );
}

function Charts() {
  const series = useMemo(() => {
    const t = Array.from({ length: 80 }, (_, i) => i * 90);
    return [
      { label: "Fuel max", t, v: t.map((x, i) => (i < 6 ? null : 300 + 520 * (1 - Math.exp(-x / 2400)) + 8 * Math.sin(x / 300))), heldFrom: 5400 },
      { label: "Cladding max", t, v: t.map((x, i) => (i < 6 ? null : 300 + 360 * (1 - Math.exp(-x / 2800)))) },
    ];
  }, []);
  const samples = useMemo(() => Array.from({ length: 400 }, (_, i) => 760 + 40 * Math.sin(i * 12.9898) * Math.cos(i * 78.233) + 25 * Math.sin(i)), []);
  const z = useMemo(() => Array.from({ length: 12 }, (_, r) => Array.from({ length: 24 }, (_, k) => 300 + 500 * Math.exp(-((k - 12) ** 2) / 40) * (r / 12))), []);
  return (
    <section className="gallery-grid">
      <GlassCard width="auto" className="gallery-card gallery-wide">
        <h2 className="gallery-label">LineChart: limit, waiting region, held (dashed)</h2>
        <LineChart series={series} unit="K" limit={{ value: 800, sense: "not_above" }} regions={[{ from: 0, to: 540, kind: "waiting" }]} height={210} />
      </GlassCard>
      <GlassCard width="auto" className="gallery-card">
        <h2 className="gallery-label">Histogram</h2>
        <Histogram samples={samples} unit="K" limit={800} height={170} />
      </GlassCard>
      <GlassCard width="auto" className="gallery-card">
        <h2 className="gallery-label">Tornado</h2>
        <Tornado
          base={742}
          unit="K"
          rows={[
            { label: "Heating power", low: 690, high: 801 },
            { label: "Gap conductance", low: 760, high: 721 },
            { label: "Coolant temperature", low: 731, high: 752 },
            { label: "Pellet radius", low: 739, high: 746 },
          ]}
        />
      </GlassCard>
      <GlassCard width="auto" className="gallery-card gallery-wide">
        <h2 className="gallery-label">HeatMap</h2>
        <HeatMap z={z} unit="K" xLabel="radius" yLabel="time" height={130} />
      </GlassCard>
    </section>
  );
}

const DEMO: SceneBody[] = ([
  { name: "Housing", shape: "box", unit: "cm", size: { x: 24, y: 16, z: 9 }, size_m: { x: 0.24, y: 0.16, z: 0.09 }, centre_m: [0, 0, 0] },
  { name: "Pipe", shape: "tube", unit: "cm", size: { outer_diameter: 7, inner_diameter: 5, length: 32 }, size_m: { outer_diameter: 0.07, inner_diameter: 0.05, length: 0.32 }, centre_m: [0.23, 0, 0.07] },
  { name: "Shell", shape: "sphere", unit: "cm", size: { outer_diameter: 13, inner_diameter: 11 }, size_m: { outer_diameter: 0.13, inner_diameter: 0.11 }, centre_m: [-0.23, 0, 0.02] },
] as Record<string, unknown>[]).map(
  (b) => ({ described_as: null, extent_m: null, position: { x: 0, y: 0, z: 0, unit: "cm" }, mother: "World", rotation: null, repeat: null, filled: false, matter: null, colour: null, editable: true, ...b }) as unknown as SceneBody,
);

function StageDemo() {
  const [preset, setPreset] = useState<CameraPreset>("frame");
  const [tint, setTint] = useState(true);
  const [pick, setPick] = useState<PickMode>("body");
  const [hit, setHit] = useState<PickHit | null>(null);
  const L = useMemo(() => layer("gallery"), []);

  useEffect(() => {
    stage.setMode("parts", { instant: true });
    stage.setBodies(DEMO.map((b) => stageBodyFromScene(b)!).filter(Boolean));
    stage.setFrameOffset(0.66);
    return () => L.clear();
  }, [L]);
  useEffect(() => {
    if (tint) {
      stage.setValueScale({ min: 300, max: 900, unit: "K", label: "Temperature" });
      L.style({ Housing: { value: 640 }, Pipe: { value: 420 }, Shell: { value: 860 } });
    } else {
      stage.setValueScale(null);
      L.style({ Housing: { filled: true, color: "#8f9aa6" } });
    }
  }, [tint, L]);
  useEffect(() => {
    L.markers([
      { body: "Housing", kind: "lock", text: "290 °C" },
      { body: "Shell", kind: "heat", strength: 0.8 },
      { body: "Pipe", kind: "flow" },
      { body: "Housing", kind: "opposed" },
    ]);
  }, [L]);
  useEffect(() => {
    stage.preset(preset, preset === "focus" ? { body: "Shell" } : {});
  }, [preset]);
  useEffect(() => {
    L.pick(pick, (h) => setHit(h));
  }, [pick, L]);

  return (
    <section className="gallery-stage">
      <GlassCard width="narrow" className="gallery-card">
        <h2 className="gallery-label">Stage layers</h2>
        <p className="gallery-note">Value tint with its legend; lock, heat, flow and opposed-load markers; camera presets; pick modes. Drag to orbit, wheel to zoom, double-click to reset.</p>
        <div className="gallery-row">
          <span className="unit-row-label">Preset</span>
          <div className="segmented">
            {(["frame", "system-right", "centre", "focus"] as CameraPreset[]).map((p) => (
              <button key={p} type="button" className={`seg ${preset === p ? "is-on" : ""}`} onClick={() => setPreset(p)}>
                {p}
              </button>
            ))}
          </div>
        </div>
        <div className="gallery-row">
          <span className="unit-row-label">Colour</span>
          <div className="segmented">
            <button type="button" className={`seg ${tint ? "is-on" : ""}`} onClick={() => setTint(true)}>
              value tint
            </button>
            <button type="button" className={`seg ${!tint ? "is-on" : ""}`} onClick={() => setTint(false)}>
              material
            </button>
          </div>
        </div>
        <div className="gallery-row">
          <span className="unit-row-label">Pick</span>
          <div className="segmented">
            {(["body", "face", "point"] as PickMode[]).map((p) => (
              <button key={p} type="button" className={`seg ${pick === p ? "is-on" : ""}`} onClick={() => setPick(p)}>
                {p}
              </button>
            ))}
          </div>
        </div>
        <p className="gallery-hit num">{hit ? `${hit.body}${hit.face ? ` · ${hit.face}` : ""}${hit.point ? ` · (${hit.point.map((x) => x.toFixed(3)).join(", ")}) m` : ""}` : "—"}</p>
      </GlassCard>
    </section>
  );
}
