/**
 * ?assistant-demo=<state>   the seven states of the approved assistant mockup, rebuilt
 * with the real dock (src/assistant) on the thought card's building blocks. A development page
 * (import.meta.env.DEV only; App.tsx loads it lazily, so a build does not carry it). Every word and
 * number of a turn below is the mockup's example data, Turkish as there; none of it belongs in product
 * code. Open with ?api=mock&lang=tr.
 *
 *   ilk kucuk soru acik son kontrol ayar
 *
 * The page steps between them as the person would: Apply in the questions leads to "acik", Confirm
 * takes the proposal away, the first touch of the card folds "ilk". Nothing is sent anywhere.
 */
import { useEffect, useMemo } from "react";
import { Button } from "../../components";
import { TitleBar } from "../../shell/TitleBar";
import { stage } from "../../stage/Stage";
import { layer } from "../../stage/layers";
import type { SceneBody } from "../../api/types";
import { stageBodyFromScene } from "../../stage/types";
import {
  AddButton,
  AddLine,
  Assumption,
  Contract,
  ContractLine,
  Divider,
  Field,
  FieldLine,
  InfoLine,
  NumberBox,
  Pill,
  PillMenu,
  RowItem,
  RowList,
  TextBox,
  ThoughtCard,
  Times,
  useOneOpen,
} from "../../ui/thought";
import { setAssistantHandlers } from "../actions";
import { AssistantDock } from "../Dock";
import { RailCount, RunCount, SourceMark, TurnStrip, withRowMark } from "../marks";
import { dispatch, INITIAL, useAssistantTurn, type AssistantState, type Finding, type Turn } from "../state";
import { useAssistantWhere } from "../where";

export const ASSISTANT_DEMO_STATES = ["ilk", "kucuk", "soru", "acik", "son", "kontrol", "ayar"] as const;
type State = (typeof ASSISTANT_DEMO_STATES)[number];

/* ---------------------------------------------------------------- the mockup's example turn */

const WORDS =
  "Yan yana üç lityum hücre, aralarında ince PTFE bariyer. Ortadaki bir dakika sonra iki dakika boyunca 500 W ısınıyor; hücreler 25 °C havaya ısı kaybediyor. Ortadaki yarım saatte 150 °C'yi geçer mi?";

const ASKING: Turn = {
  words: WORDS,
  stage: "asking",
  did: "Beş parçayı yan yana dizdim, bariyerlere PTFE yazdım.",
  questions: [
    { id: "size", title: "Hücrelerin ölçüsü (üçü aynı)", card: "system", rows: "Hücre A–C", input: { kind: "size", unit: "cm", units: ["mm", "cm", "m"] }, row: "a" },
    { id: "thick", title: "Bariyerin kalınlığı", card: "system", rows: "Bariyer AB, BC", input: { kind: "number", unit: "mm", units: ["mm", "cm"] }, row: "ab" },
    {
      id: "matter",
      title: "Hücrenin maddesi",
      card: "system",
      rows: "Hücre A–C",
      input: { kind: "material", options: [{ id: "mix", label: "Hücre karışımı (tarif)" }, { id: "graphite", label: "Grafit" }, { id: "alu", label: "Alüminyum" }] },
      note: 'Kütüphanede hazır bir Li-iyon hücre maddesi yok. "Lityum" saf metaldir; onu yazmadım.',
      row: "a",
    },
  ],
  phrases: [],
  wrote: { system: 5 },
  waiting: 3,
  proposals: 0,
  marks: { "system/a": { kind: "waiting" }, "system/ab": { kind: "waiting" }, "system/b": { kind: "waiting" }, "system/bc": { kind: "waiting" }, "system/c": { kind: "waiting" } },
};

const APPLIED: Turn = {
  words: WORDS,
  stage: "applied",
  questions: [],
  phrases: [
    { words: "«üç lityum hücre» + cevabın", to: "Sistem · Hücre A, B, C", kind: "went" },
    { words: "«Lityum» (saf metal)", to: "yazılmadı · tarifin kullanıldı", kind: "refused" },
    { words: "«ince PTFE bariyer» + 3 mm", to: "Sistem · Bariyer AB, BC", kind: "went" },
    { words: "«bir dakika sonra iki dakika … 500 W»", to: "Etkiler · Darbe, 60–180 s", kind: "went" },
    { words: "«25 °C havaya» + 12 W/m²K", to: "Etkiler · Çevreye ısı kaybı", kind: "went" },
    { words: "«yarım saatte 150 °C'yi geçer mi»", to: "Soru · sınır 150 °C, 30 dk", kind: "went" },
    { words: "(sözünde geçmedi)", to: "başlangıç 20 °C önerildi", kind: "proposed" },
  ],
  wrote: { system: 5, effects: 2, question: 1 },
  made: { parts: 5, effects: 2, goals: 1 },
  waiting: 0,
  proposals: 1,
  marks: { "system/a": { kind: "proposed", value: "20 °C" }, "system/c": { kind: "proposed", value: "20 °C" } },
};

const FINDINGS: Finding[] = [
  { id: "t0", kind: "confirm", text: "Başlangıç sıcaklığı 20 °C önerildi.", card: "system", rows: "5 parça", row: "a", section: "start", actions: ["confirm", "change"] },
  { id: "mix", kind: "attention", text: "Hücre karışımının özellikleri senin tarifinden; kütüphanede ölçülmüş karşılığı yok, tahminle çalışıyor.", card: "system", rows: "Hücre A, B, C · madde", row: "a", section: "material", actions: ["go"] },
  { id: "lim", kind: "view", text: "Sınır yalnız Hücre B için yazılı; komşu hücreler için sınır yok.", card: "question", actions: ["add"] },
];

/** the panel's state in each mockup state (a connected API path, so the words look as the mockup's) */
function seedOf(s: State): AssistantState {
  const base: AssistantState = { ...INITIAL, study: 1, path: "api", connected: true, firstDone: true, findingsFrom: "store" };
  switch (s) {
    case "ilk":
      return { ...base, open: true, view: "invite", firstDone: false };
    case "kucuk":
      return base;
    case "soru":
      return { ...base, open: true, view: "asking", turn: ASKING };
    case "acik":
      return { ...base, open: true, view: "applied", turn: APPLIED, toConfirm: 1 };
    case "son":
      return { ...base, turn: APPLIED, toConfirm: 1, findings: FINDINGS };
    case "kontrol":
      return { ...base, open: true, view: "checkup", turn: APPLIED, toConfirm: 1, findings: FINDINGS };
    case "ayar":
      return { ...base, open: true, view: "settings", before: "invite" };
  }
}

/* ---------------------------------------------------------------- the page */

export default function AssistantDemo() {
  const q = new URLSearchParams(location.search).get("assistant-demo") ?? "";
  const s = (ASSISTANT_DEMO_STATES as readonly string[]).includes(q) ? (q as State) : null;
  if (!s) return <Index />;
  return <Demo s={s} />;
}

function Demo({ s }: { s: State }) {
  const model = s === "son" || s === "kontrol";
  const empty = s === "ilk" || s === "kucuk" || s === "ayar";
  // the panel's state, once per page; the steps a person would take between the states
  useMemo(() => dispatch({ type: "seed", state: seedOf(s) }), [s]);
  useEffect(
    () =>
      setAssistantHandlers({
        send: () => dispatch({ type: "seed", state: { open: true, view: "asking", turn: ASKING, draft: "" } }),
        apply: () => dispatch({ type: "seed", state: { open: true, view: "applied", turn: APPLIED, answers: {}, toConfirm: 1 } }),
        undo: () => dispatch({ type: "seed", state: { turn: null, view: "invite", toConfirm: 0 } }),
        confirm: () => dispatch({ type: "seed", state: { toConfirm: 0, findings: FINDINGS.filter((f) => f.kind !== "confirm"), turn: { ...APPLIED, proposals: 0, marks: {} } } }),
        go: () => undefined,
      }),
    [],
  );
  useAssistantWhere({ kind: "card", card: model ? "model" : "system" });
  // the System card follows the turn as the page steps on (Send -> questions -> applied)
  const turn = useAssistantTurn();
  const sys = turn?.stage === "asking" ? "asking" : turn ? "applied" : "first";
  useDemoStage(empty ? "box" : "pack", s === "acik" ? "Hücre B" : null);
  return (
    <>
      <TitleBar />
      <StudyPill text={empty ? null : "Ortadaki hücre 150 °C'yi geçer mi?"} />
      <Rail at={model ? 3 : 0} />
      {model ? <ModelCard /> : sys === "first" ? <SystemFirst focus={s === "kucuk"} /> : sys === "asking" ? <SystemAsking /> : <SystemApplied />}
      <Bottom go={model ? "Koş" : "Devam"} model={model} />
      <AssistantDock demo />
    </>
  );
}

function Index() {
  return (
    <main style={{ position: "fixed", inset: "60px 0 0 0", overflow: "auto", padding: "40px 64px", pointerEvents: "auto" }}>
      <h1 style={{ margin: "0 0 16px", fontWeight: 300, fontSize: 36, letterSpacing: "-0.03em" }}>The assistant: the 7 mockup states</h1>
      <ul style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(0, 200px))", gap: 8, margin: 0, padding: 0, listStyle: "none" }}>
        {ASSISTANT_DEMO_STATES.map((s) => (
          <li key={s}>
            <a href={`?api=mock&lang=tr&assistant-demo=${s}`} style={{ color: "var(--text-1)" }}>
              {s}
            </a>
          </li>
        ))}
      </ul>
    </main>
  );
}

/* ---------------------------------------------------------------- the shell around (demo copy) */

const STATIONS: [string, string][] = [
  ["system", "Sistem"],
  ["effects", "Etkiler"],
  ["question", "Soru"],
  ["model", "Model"],
  ["answer", "Cevap"],
];

/** the five stations with the shell's own rail classes and the assistant's counters */
function Rail({ at }: { at: number }) {
  return (
    <nav className="rail glass glass-pill" aria-label="Neredesin">
      <div className="rail-track" aria-hidden="true">
        <div className="rail-fill" style={{ height: `${(at / (STATIONS.length - 1)) * 100}%` }} />
      </div>
      <ol className="rail-stations">
        {STATIONS.map(([id, n], i) => (
          <li key={id} className={`rail-station is-${i < at ? "done" : i === at ? "current" : "future"}`}>
            <span className="rail-dot" aria-hidden="true" />
            <span className="rail-label">{n}</span>
            <RailCount station={id} />
          </li>
        ))}
      </ol>
    </nav>
  );
}

function StudyPill({ text }: { text: string | null }) {
  return (
    <div className="bar-slot">
      <div className="sentence-bar glass glass-pill">
        <div className="bar-head">
          <span className="bar-text" style={text ? undefined : { color: "var(--tc-dim)" }}>
            {text ?? "Adsız çalışma"}
          </span>
        </div>
      </div>
    </div>
  );
}

function Bottom({ go, model }: { go: string; model: boolean }) {
  return (
    <div className="bottom-row">
      <div className="bottom-actions">
        <Button variant="quiet" className="bottom-back">
          ‹ Geri
        </Button>
        <Button variant="primary" size="l" kbd="Enter" className="bottom-continue">
          {go}
        </Button>
        <RunCount show={model} />
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- the stage */

const box = (name: string, x: number, y: number, z: number, cx: number): SceneBody =>
  ({ name, shape: "box", unit: "cm", size: { x: x * 100, y: y * 100, z: z * 100 }, size_m: { x, y, z }, centre_m: [cx, 0, z / 2], described_as: null, extent_m: null, position: { x: 0, y: 0, z: 0, unit: "cm" }, mother: "World", rotation: null, repeat: null, filled: false, matter: null, colour: null, editable: true }) as unknown as SceneBody;

function useDemoStage(what: "box" | "pack", lit: string | null) {
  useEffect(() => {
    const bodies =
      what === "box"
        ? [box("Kutu 1", 0.1, 0.1, 0.1, 0)]
        : (() => {
            const parts: [string, number][] = [
              ["Hücre A", 0.062],
              ["Bariyer AB", 0.003],
              ["Hücre B", 0.062],
              ["Bariyer BC", 0.003],
              ["Hücre C", 0.062],
            ];
            const total = parts.reduce((a, [, w]) => a + w, 0);
            let x = -total / 2;
            return parts.map(([n, w]) => {
              const b = box(n, w, 0.125, 0.15, x + w / 2);
              x += w;
              return b;
            });
          })();
    stage.setMode("parts", { instant: true });
    stage.setBodies(bodies.map((b) => stageBodyFromScene(b)!).filter(Boolean));
    stage.preset("system-right", { instant: true });
    const L = layer("assistant-demo");
    if (lit) L.style(Object.fromEntries(bodies.map((b) => [b.name, b.name === lit ? { glow: 0.6 } : { emphasis: 0.5 }])));
    return () => L.clear();
  }, [what, lit]);
}

/* ---------------------------------------------------------------- card 1: the first step's one box */

const SHAPE = [{ id: "box", label: "Kutu" }];
const LEN = ["mm", "cm", "m"] as const;

function SystemFirst({ focus }: { focus: boolean }) {
  const rows = useOneOpen({ initial: "kutu1" });
  return (
    <ThoughtCard title="Neyden oluşuyor?" note="Sistemini parça parça anlat. Geri kalan her şey bu parçalar hakkında sorulur.">
      <RowList ctl={rows} label="Parçalar">
        <RowItem id="kutu1" name="Kutu 1" summary="Kutu, 10 × 10 × 10 cm, 20 °C">
          <FieldLine>
            <Field label="Şekil">
              <PillMenu selected value="box" options={SHAPE} onChange={() => undefined} />
            </Field>
            <Field label="Ölçü">
              <NumberBox value="10" onText={() => undefined} autoFocus={focus} />
            </Field>
            <Times />
            <NumberBox label="Ölçü, ikinci" value="10" onText={() => undefined} />
            <Times />
            <NumberBox label="Ölçü, üçüncü" value="10" unit="cm" units={LEN} onText={() => undefined} />
            <Field label="Başlangıçta">
              <NumberBox value="20" unit="°C" onText={() => undefined} />
            </Field>
          </FieldLine>
          <FieldLine>
            <Field label="Madde" grow>
              <TextBox value="" onChange={() => undefined} placeholder="Bir madde ara ya da seç: çelik, su, beton…" />
            </Field>
          </FieldLine>
        </RowItem>
      </RowList>
      <AddLine>
        <AddButton>Parça</AddButton>
      </AddLine>
    </ThoughtCard>
  );
}

/* ---------------------------------------------------------------- card 1 after a turn */

const PARTS: [string, string, string][] = [
  ["a", "Hücre A", "cell"],
  ["ab", "Bariyer AB", "bar"],
  ["b", "Hücre B", "cell"],
  ["bc", "Bariyer BC", "bar"],
  ["c", "Hücre C", "cell"],
];

function SystemAsking() {
  const rows = useOneOpen();
  const turn = useAssistantTurn();
  return (
    <ThoughtCard title="Neyden oluşuyor?" note="Beş parça. Bekleyenleri buradan ya da yardımcıdan cevaplayabilirsin." strip={<TurnStrip card="system" />}>
      <RowList ctl={rows} label="Parçalar">
        {PARTS.map(([id, name, kind]) => (
          <RowItem
            key={id}
            id={id}
            name={name}
            summary={
              kind === "cell" ? (
                "Kutu, ölçü ve madde bekliyor"
              ) : (
                <>
                  Kutu, kalınlık bekliyor, <b>PTFE (Teflon)</b>
                </>
              )
            }
            trailing={withRowMark(turn?.marks[`system/${id}`] ?? null, null)}
          />
        ))}
      </RowList>
      <AddLine>
        <AddButton>Parça</AddButton>
      </AddLine>
    </ThoughtCard>
  );
}

function SystemApplied() {
  const rows = useOneOpen({ initial: "b" });
  const turn = useAssistantTurn();
  const sum = (kind: string) =>
    kind === "cell" ? (
      <>
        Kutu, 6,2 × 12,5 × 15 cm, <b>Hücre karışımı</b>, 20 °C
      </>
    ) : (
      <>
        Kutu, 0,3 × 12,5 × 15 cm, <b>PTFE (Teflon)</b>, 20 °C
      </>
    );
  return (
    <ThoughtCard title="Neyden oluşuyor?" note="Beş parça, dört temas. Açık satırda her değerin nereden geldiği yanında yazar." strip={<TurnStrip card="system" />}>
      <RowList ctl={rows} label="Parçalar">
        {PARTS.map(([id, name, kind]) => (
          <RowItem key={id} id={id} name={name} summary={sum(kind)} trailing={withRowMark(turn?.marks[`system/${id}`] ?? null, null)} hint>
            <FieldLine>
              <Field label="Şekil">
                <PillMenu selected value="box" options={SHAPE} onChange={() => undefined} />
              </Field>
              <Field label="Ölçü">
                <NumberBox value={kind === "cell" ? "6,2" : "0,3"} onText={() => undefined} />
              </Field>
              <Times />
              <NumberBox label="Ölçü, ikinci" value="12,5" onText={() => undefined} />
              <Times />
              <NumberBox label="Ölçü, üçüncü" value="15" unit="cm" units={LEN} onText={() => undefined} />
              <SourceMark source="answer" />
              <Field label="Başlangıçta">
                <NumberBox value="20" unit="°C" onText={() => undefined} />
              </Field>
              {turn?.proposals ? <SourceMark source="proposed" /> : <SourceMark source="said" />}
            </FieldLine>
            <FieldLine>
              <Field label="Madde" grow>
                <TextBox value={kind === "cell" ? "Hücre karışımı (senin tarifin)" : "PTFE (Teflon)"} onChange={() => undefined} />
              </Field>
              <Field label="Nereye oturuyor">
                <PillMenu selected value="sits" options={[{ id: "sits", label: id === "b" ? "Bariyer AB'nin sağ yüzüne yaslı" : "Yerinde" }]} onChange={() => undefined} />
              </Field>
            </FieldLine>
            <InfoLine>Parçalar yan yana, birbirinin yüzüne yaslı. 4 temas bulundu.</InfoLine>
          </RowItem>
        ))}
      </RowList>
    </ThoughtCard>
  );
}

/* ---------------------------------------------------------------- card 4: the last step */

function ModelCard() {
  const rows = useOneOpen();
  return (
    <ThoughtCard
      dense="model"
      title="Böyle hesaplanacak"
      aside={<PillMenu aria-label="Titizlik" label="Titizlik: Tasarım" value="design" options={[{ id: "design", label: "Tasarım" }]} onChange={() => undefined} />}
      note="Tek bir çözücü çalışıyor. Olduğu gibi koşabilir ya da nasıl çözüldüğünü değiştirmek için satırı açabilirsin."
      footer={
        <Contract>
          <ContractLine term="Cevaplayacağı">Hücre B içinde sıcaklık, 150 °C sınırına karşı; 30 dakikalık seyri.</ContractLine>
        </Contract>
      }
    >
      <RowList ctl={rows} label="Model">
        <RowItem
          id="heat"
          name="Isı"
          summary={
            <>
              Parça başına tek sıcaklık · <b>heat.lumped</b> · 5 parça
            </>
          }
          trailing={<Pill plain>anında</Pill>}
        />
      </RowList>
      <Assumption>Parça başına tek sayı: parçanın içindeki farkı göstermez.</Assumption>
      <AddLine tight>
        <AddButton>Başka bir şey de oluyor</AddButton>
        <AddButton>Çözücü bağla</AddButton>
      </AddLine>
      <Divider />
    </ThoughtCard>
  );
}
