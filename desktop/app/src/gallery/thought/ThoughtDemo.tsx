/**
 * ?thought-demo=<state>   the 13 states of the approved thought-card mockups, rebuilt
 * with src/ui/thought. A development page (import.meta.env.DEV only; App.tsx loads it lazily, so a
 * build does not carry it). Every word and number below is the mockups' example data, Turkish
 * as there; none of it belongs in product code. Open with ?api=mock&lang=tr.
 *
 *   sistem-ilk sistem-acemi sistem-uzman
 *   etkiler-ilk etkiler-acemi etkiler-uzman etkiler-yuz
 *   soru-acemi soru-uzman soru-tara
 *   model-acemi model-uzman model-yontem
 */
import { useMemo, useState } from "react";
import { Button } from "../../components";
import { TitleBar } from "../../shell/TitleBar";
import {
  AddButton,
  AddLine,
  Assumption,
  ChoiceGrid,
  Contract,
  ContractLine,
  Divider,
  Field,
  FieldLine,
  InfoLine,
  InfoLink,
  LimitBar,
  LineEnd,
  MethodList,
  MiniCurve,
  Num,
  NumberBox,
  Pill,
  PillMenu,
  PillSet,
  RowItem,
  RowList,
  Segmented,
  TextBox,
  ThoughtCard,
  Tiles,
  Times,
  useOneOpen,
  type MenuOption,
  type TileItem,
} from "../../ui/thought";

export const THOUGHT_DEMO_STATES = [
  "sistem-ilk",
  "sistem-acemi",
  "sistem-uzman",
  "etkiler-ilk",
  "etkiler-acemi",
  "etkiler-uzman",
  "etkiler-yuz",
  "soru-acemi",
  "soru-uzman",
  "soru-tara",
  "model-acemi",
  "model-uzman",
  "model-yontem",
] as const;
type State = (typeof THOUGHT_DEMO_STATES)[number];

export default function ThoughtDemo() {
  const q = new URLSearchParams(location.search).get("thought-demo") ?? "";
  const s = (THOUGHT_DEMO_STATES as readonly string[]).includes(q) ? (q as State) : null;
  if (!s) return <Index />;
  const card = s.split("-")[0];
  const station = ["sistem", "etkiler", "soru", "model"].indexOf(card);
  const study = card === "soru" || card === "model" ? (s.endsWith("acemi") ? "Blok bir günde ne kadar ısınır?" : "Hücre B ısıl kaçağa girer mi, komşularını sürükler mi?") : null;
  const rowsHint = (card === "sistem" && s === "sistem-uzman") || (card === "soru" && s !== "soru-acemi");
  return (
    <>
      <TitleBar />
      <StudyPill text={study} />
      <Rail at={station} />
      {s === "sistem-ilk" ? <SistemIlk /> : null}
      {s === "sistem-acemi" ? <SistemAcemi /> : null}
      {s === "sistem-uzman" ? <SistemUzman /> : null}
      {s === "etkiler-ilk" ? <EtkilerIlk /> : null}
      {s === "etkiler-acemi" ? <EtkilerAcemi /> : null}
      {s === "etkiler-uzman" ? <EtkilerUzman /> : null}
      {s === "etkiler-yuz" ? <EtkilerYuz /> : null}
      {s === "soru-acemi" ? <SoruAcemi /> : null}
      {s === "soru-uzman" ? <SoruUzman /> : null}
      {s === "soru-tara" ? <SoruTara /> : null}
      {s === "model-acemi" ? <ModelAcemi /> : null}
      {s === "model-uzman" ? <ModelUzman /> : null}
      {s === "model-yontem" ? <ModelYontem /> : null}
      <Bottom go={card === "model" ? "Koş" : "Devam"} hint={rowsHint ? "↑ ↓ satır · Enter aç/kapat" : null} folder={card === "model"} />
    </>
  );
}

function Index() {
  return (
    <main style={{ position: "fixed", inset: "60px 0 0 0", overflow: "auto", padding: "40px 64px", pointerEvents: "auto" }}>
      <h1 style={{ margin: "0 0 16px", fontWeight: 300, fontSize: 36, letterSpacing: "-0.03em" }}>Thought cards: the 13 mockup states</h1>
      <ul style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 260px))", gap: 8, margin: 0, padding: 0, listStyle: "none" }}>
        {THOUGHT_DEMO_STATES.map((s) => (
          <li key={s}>
            <a href={`?api=mock&lang=tr&thought-demo=${s}`} style={{ color: "var(--text-1)" }}>
              {s}
            </a>
          </li>
        ))}
      </ul>
    </main>
  );
}

/* ---------------------------------------------------------------- the shell around (demo copy) */

const STATIONS = ["Sistem", "Etkiler", "Soru", "Model", "Cevap"];

/** the five stations of the new flow, drawn with the shell's own rail classes (not restyled) */
function Rail({ at }: { at: number }) {
  return (
    <nav className="rail glass glass-pill" aria-label="Neredesin">
      <div className="rail-track" aria-hidden="true">
        <div className="rail-fill" style={{ height: `${(at / (STATIONS.length - 1)) * 100}%` }} />
      </div>
      <ol className="rail-stations">
        {STATIONS.map((n, i) => (
          <li key={n} className={`rail-station is-${i < at ? "done" : i === at ? "current" : "future"}`}>
            <span className="rail-dot" aria-hidden="true" />
            <span className="rail-label">{n}</span>
          </li>
        ))}
      </ol>
    </nav>
  );
}

/** the study's name at the top, with the sentence bar's own classes */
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

function Bottom({ go, hint, folder }: { go: string; hint: string | null; folder: boolean }) {
  return (
    <div className="bottom-row">
      <div className="bottom-actions">
        <Button variant="quiet" className="bottom-back">
          ‹ Geri
        </Button>
        <Button variant="primary" size="l" kbd="Enter" className="bottom-continue">
          {go}
        </Button>
        {folder ? (
          <Pill onClick={() => undefined} style={{ height: 36 }}>
            Klasör: yerel koşular <span className="num" style={{ color: "var(--tc-dim)" }}>· 57 GB boş</span>
          </Pill>
        ) : null}
      </div>
      {hint ? (
        <ul className="key-hints">
          <li>
            <span>{hint}</span>
          </li>
        </ul>
      ) : null}
    </div>
  );
}

/* ---------------------------------------------------------------- card 1: Sistem */

const SHAPES: TileItem<"box" | "tube" | "sphere" | "layered">[] = [
  { id: "box", label: "Kutu", shape: "box" },
  { id: "tube", label: "Silindir / tüp", shape: "cylinder" },
  { id: "sphere", label: "Küre", shape: "sphere" },
  { id: "layered", label: "Katmanlı", shape: "layered" },
];
const SHAPE_MENU: MenuOption[] = SHAPES.map((s) => ({ id: s.id, label: String(s.label) }));
const LEN = ["mm", "cm", "m"] as const;
const TEMP = ["°C", "K"] as const;

const SISTEM_TITLE = "Neyden oluşuyor?";
const SISTEM_NOTE = "Sistemini parça parça anlat. Geri kalan her şey bu parçalar hakkında sorulur.";

/** the first moment and the novice: one box, open or closed */
function Kutu1({ initialOpen }: { initialOpen: boolean }) {
  const rows = useOneOpen({ initial: initialOpen ? "kutu1" : null });
  const [shape, setShape] = useState<(typeof SHAPES)[number]["id"]>("box");
  const [dims, setDims] = useState(["10", "10", "10"]);
  const [unit, setUnit] = useState<(typeof LEN)[number]>("cm");
  const [matter, setMatter] = useState(initialOpen ? "" : "316 paslanmaz çelik");
  const [t0, setT0] = useState("20");
  const dim = (i: number) => (v: string) => setDims((d) => d.map((x, j) => (j === i ? v : x)));
  return (
    <>
      <RowList ctl={rows} label="Parçalar">
        <RowItem
          id="kutu1"
          name="Kutu 1"
          summary={
            <>
              {SHAPES.find((x) => x.id === shape)?.label}, {dims.join(" × ")} {unit}, <b>{matter || "madde yok"}</b>, {t0} °C
            </>
          }
        >
          <Tiles label="Şekil" items={SHAPES} value={shape} onChange={setShape} />
          <FieldLine>
            <Field label="Ölçü">
              <NumberBox value={dims[0]} onText={dim(0)} autoFocus={initialOpen} />
            </Field>
            <Times />
            <NumberBox label="Ölçü, ikinci" value={dims[1]} onText={dim(1)} />
            <Times />
            <NumberBox label="Ölçü, üçüncü" value={dims[2]} onText={dim(2)} />
            <Segmented label="Birim" options={LEN.map((u) => ({ id: u, label: u }))} value={unit} onChange={setUnit} />
          </FieldLine>
          <FieldLine>
            <Field label="Madde" grow>
              <TextBox value={matter} onChange={setMatter} placeholder="Bir madde ara ya da seç: çelik, su, beton…" />
            </Field>
            <Field label="Başlangıçta">
              <NumberBox value={t0} unit="°C" units={TEMP} onText={setT0} />
            </Field>
          </FieldLine>
        </RowItem>
      </RowList>
      {initialOpen ? null : (
        <AddLine>
          <AddButton>Parça</AddButton>
        </AddLine>
      )}
    </>
  );
}

function SistemIlk() {
  return (
    <ThoughtCard title={SISTEM_TITLE} note={SISTEM_NOTE}>
      <Kutu1 initialOpen />
    </ThoughtCard>
  );
}

function SistemAcemi() {
  return (
    <ThoughtCard title={SISTEM_TITLE} note={SISTEM_NOTE}>
      <Kutu1 initialOpen={false} />
    </ThoughtCard>
  );
}

interface Part {
  id: string;
  name: string;
  dims: [string, string, string];
  matter: string;
  same: string;
  props: [string, string, string];
  sits: string;
}

const PACK: Part[] = [
  { id: "a", name: "Hücre A", dims: ["6,2", "12,5", "15"], matter: "Li-iyon hücre karışımı", same: "Hücre B, Hücre C", props: ["1,1 W/m·K", "1 000 J/kg·K", "2,4 g/cm³"], sits: "Yerinde, ilk parça" },
  { id: "ab", name: "Bariyer AB", dims: ["0,3", "12,5", "15"], matter: "PTFE", same: "Bariyer BC", props: ["0,25 W/m·K", "1 050 J/kg·K", "2,2 g/cm³"], sits: "Hücre A'nın sağ yüzüne yaslı" },
  { id: "b", name: "Hücre B", dims: ["6,2", "12,5", "15"], matter: "Li-iyon hücre karışımı", same: "Hücre A, Hücre C", props: ["1,1 W/m·K", "1 000 J/kg·K", "2,4 g/cm³"], sits: "Bariyer AB'nin sağ yüzüne yaslı" },
  { id: "bc", name: "Bariyer BC", dims: ["0,3", "12,5", "15"], matter: "PTFE", same: "Bariyer AB", props: ["0,25 W/m·K", "1 050 J/kg·K", "2,2 g/cm³"], sits: "Hücre B'nin sağ yüzüne yaslı" },
  { id: "c", name: "Hücre C", dims: ["6,2", "12,5", "15"], matter: "Li-iyon hücre karışımı", same: "Hücre A, Hücre B", props: ["1,1 W/m·K", "1 000 J/kg·K", "2,4 g/cm³"], sits: "Bariyer BC'nin sağ yüzüne yaslı" },
];

function PartBody({ p }: { p: Part }) {
  const [shape, setShape] = useState("box");
  const [dims, setDims] = useState<string[]>(p.dims);
  const [t0, setT0] = useState("20");
  const [matter, setMatter] = useState(p.matter);
  const [sits, setSits] = useState("sits");
  const [turn, setTurn] = useState("none");
  const [rep, setRep] = useState("none");
  const dim = (i: number) => (v: string) => setDims((d) => d.map((x, j) => (j === i ? v : x)));
  return (
    <>
      <FieldLine>
        <Field label="Şekil">
          <PillMenu selected value={shape} options={SHAPE_MENU} onChange={setShape} />
        </Field>
        <Field label="Ölçü">
          <NumberBox value={dims[0]} onText={dim(0)} />
        </Field>
        <Times />
        <NumberBox label="Ölçü, ikinci" value={dims[1]} onText={dim(1)} />
        <Times />
        <NumberBox label="Ölçü, üçüncü" value={dims[2]} unit="cm" units={LEN} onText={dim(2)} />
        <Field label="Başlangıçta">
          <NumberBox value={t0} unit="°C" units={TEMP} onText={setT0} />
        </Field>
      </FieldLine>
      <FieldLine>
        <Field label="Madde" grow>
          <TextBox value={matter} onChange={setMatter} />
        </Field>
        <Field label="Aynı madde">
          <Pill plain>{p.same}</Pill>
        </Field>
      </FieldLine>
      <InfoLine>
        İletkenlik <Num>{p.props[0]}</Num>, özgül ısı <Num>{p.props[1]}</Num>, yoğunluk <Num>{p.props[2]}</Num>. <InfoLink>Bir özelliği kendi ölçümünle değiştir</InfoLink>
      </InfoLine>
      <Divider />
      <FieldLine>
        <Field label="Nereye oturuyor">
          <PillMenu
            selected
            value={sits}
            options={[
              { id: "sits", label: p.sits },
              { id: "free", label: "Serbest konumda" },
            ]}
            onChange={setSits}
          />
        </Field>
        <Field label="">
          <PillMenu
            aria-label="Döndürme"
            value={turn}
            options={[
              { id: "none", label: "Döndürme yok" },
              { id: "z90", label: "z ekseninde 90°" },
            ]}
            onChange={setTurn}
          />
        </Field>
        <Field label="">
          <PillMenu
            aria-label="Tekrar"
            value={rep}
            options={[
              { id: "none", label: "Tekrar yok" },
              { id: "row", label: "Sırayla tekrar" },
            ]}
            onChange={setRep}
          />
        </Field>
      </FieldLine>
    </>
  );
}

const partSummary = (p: Part) => (
  <>
    Kutu, {p.dims.join(" × ")} cm, <b>{p.matter}</b>, 20 °C
  </>
);

function SistemUzman() {
  const rows = useOneOpen({ initial: "b" });
  const [touch, setTouch] = useState("none");
  return (
    <ThoughtCard title={SISTEM_TITLE} note="Beş parça, dört temas. Açık olan satır sahnede parlıyor.">
      <RowList ctl={rows} label="Parçalar">
        {PACK.map((p) => (
          <RowItem key={p.id} id={p.id} name={p.name} summary={partSummary(p)} hint>
            <PartBody p={p} />
          </RowItem>
        ))}
        <Divider />
        <RowItem id="temas" name="Temaslar" summary="4 yüz birbirine değiyor, aralarında direnç yok" hint>
          <FieldLine>
            <Field label="Aralarında">
              <Segmented
                options={[
                  { id: "none", label: "Direnç yok" },
                  { id: "r", label: "Temas direnci" },
                ]}
                value={touch}
                onChange={setTouch}
              />
            </Field>
          </FieldLine>
        </RowItem>
      </RowList>
      <AddLine>
        <AddButton>Parça</AddButton>
        <AddButton>Dosyadan parça (STEP)</AddButton>
      </AddLine>
    </ThoughtCard>
  );
}

/* ---------------------------------------------------------------- card 2: Etkiler */

const ETKILER_TITLE = "Ona ne oluyor?";
const ETKILER_NOTE = "Dışarıdan ne etki ediyorsa buraya yaz: ne kadar, nerede, zamanla nasıl.";
const FORMS: MenuOption[] = [
  { id: "const", label: "Hep aynı" },
  { id: "pulse", label: "Darbe" },
  { id: "ramp", label: "Rampa" },
  { id: "steps", label: "Basamaklar" },
  { id: "table", label: "Tablo" },
];

function Kinds() {
  const [other, setOther] = useState<string | null>(null);
  return (
    <AddLine label="Bir etki ekle">
      <AddButton>Isıtma</AddButton>
      <AddButton>Çevreye ısı kaybı</AddButton>
      <AddButton>Akışkanla soğutma</AddButton>
      <AddButton>Sabit sıcaklıkta tut</AddButton>
      <AddButton>Mekanik yük</AddButton>
      <PillMenu
        label="Diğer etkiler"
        value={other}
        options={[
          { id: "rad", label: "Işınımla ısı kaybı" },
          { id: "vol", label: "Hacimde ısı üretimi" },
          { id: "press", label: "Basınç" },
        ]}
        onChange={setOther}
      />
    </AddLine>
  );
}

function EtkilerIlk() {
  return (
    <ThoughtCard title={ETKILER_TITLE} note={ETKILER_NOTE}>
      <Assumption first>Şu an hiçbir şey etkilemiyor: ısıtılmıyor, çevresinden yalıtılmış, 1 atm ortamda duruyor.</Assumption>
      <Kinds />
    </ThoughtCard>
  );
}

function EtkilerAcemi() {
  const rows = useOneOpen({ initial: "heat" });
  const [w, setW] = useState("100");
  const [where, setWhere] = useState("whole");
  const [form, setForm] = useState("const");
  return (
    <ThoughtCard title={ETKILER_TITLE} note={ETKILER_NOTE}>
      <RowList ctl={rows} label="Etkiler">
        <RowItem
          id="heat"
          name="Isıtma"
          summary={<b>{w} W</b>}
          chevron={false}
          trailing={
            <>
              <Pill>{where === "whole" ? "Kutu 1'in tamamı" : "Kutu 1'in bir yüzü"}</Pill>
              <Pill>{FORMS.find((f) => f.id === form)?.label}</Pill>
            </>
          }
        >
          <FieldLine>
            <Field label="Ne kadar">
              <NumberBox value={w} unit="W" units={["W", "kW"]} onText={setW} autoFocus />
            </Field>
            <Field label="Nerede">
              <PillMenu
                value={where}
                options={[
                  { id: "whole", label: "Kutu 1'in tamamı" },
                  { id: "face", label: "Kutu 1'in bir yüzü" },
                ]}
                onChange={setWhere}
              />
            </Field>
            <Field label="Zamanla">
              <PillMenu value={form} options={FORMS} onChange={setForm} />
            </Field>
          </FieldLine>
        </RowItem>
      </RowList>
      <Assumption>Çevresinden yalıtılmış sayılıyor: ısı kaybetmez, o yüzden yalnız ısınır.</Assumption>
      <Kinds />
    </ThoughtCard>
  );
}

const num = (s: string) => {
  const v = Number(s.replace(",", "."));
  return Number.isFinite(v) ? v : 0;
};

function LossRow() {
  return (
    <RowItem
      id="loss"
      name="Çevreye ısı kaybı"
      summary={
        <>
          25 °C çevreye, <b>12 W/m²K</b>
        </>
      }
      chevron={false}
      trailing={
        <>
          <Pill>Hücre A, B, C</Pill>
          <Pill>Hep aynı</Pill>
        </>
      }
      hint
    >
      <FieldLine>
        <Field label="Çevre">
          <NumberBox value="25" unit="°C" onText={() => undefined} />
        </Field>
        <Field label="Isı alışverişi">
          <NumberBox value="12" unit="W/m²K" onText={() => undefined} />
        </Field>
      </FieldLine>
    </RowItem>
  );
}

function EtkilerUzman() {
  const rows = useOneOpen({ initial: "heat" });
  const [w, setW] = useState("500");
  const [form, setForm] = useState("pulse");
  const [start, setStart] = useState("60");
  const [dur, setDur] = useState("120");
  const [rest, setRest] = useState("0");
  const P = num(w);
  const a = num(start);
  const b = a + num(dur);
  const r = num(rest);
  const points = useMemo(
    () => [
      { t: 0, v: r },
      { t: a, v: r },
      { t: a, v: P },
      { t: b, v: P },
      { t: b, v: r },
      { t: 1800, v: r },
    ],
    [a, b, P, r],
  );
  return (
    <ThoughtCard title={ETKILER_TITLE} note={'İki etki. Açık olan satırda "zamanla nasıl" sorusu yerinde açıldı.'}>
      <RowList ctl={rows} label="Etkiler">
        <RowItem
          id="heat"
          name="Isıtma"
          summary={<b>{w} W</b>}
          chevron={false}
          trailing={
            <>
              <Pill>Hücre B'nin tamamı</Pill>
              <Pill>
                Darbe, {start}–{b} s
              </Pill>
            </>
          }
          hint
        >
          <FieldLine>
            <Field label="Ne kadar">
              <NumberBox value={w} unit="W" onText={setW} />
            </Field>
            <Field label="Nerede">
              <PillMenu value="whole" options={[{ id: "whole", label: "Hücre B'nin tamamı" }]} onChange={() => undefined} />
            </Field>
            <Field label="Zamanla">
              <PillMenu selected value={form} options={FORMS} onChange={setForm} />
            </Field>
          </FieldLine>
          <Divider />
          <FieldLine>
            <Segmented label="Zamanla" options={FORMS} value={form} onChange={setForm} />
          </FieldLine>
          <FieldLine>
            <Field label="Başlar">
              <NumberBox value={start} unit="s" onText={setStart} />
            </Field>
            <Field label="Sürer">
              <NumberBox value={dur} unit="s" onText={setDur} autoFocus />
            </Field>
            <Field label="Öncesinde ve sonrasında">
              <NumberBox value={rest} unit="W" onText={setRest} />
            </Field>
          </FieldLine>
          <MiniCurve points={points} startLabel="0" endLabel="30 dk" peakLabel={`${w} W`} label="Isıtmanın zamanla seyri" />
          <InfoLine>
            Toplam <Num>{Math.round((P * (b - a)) / 1000)} kJ</Num>. Hep aynı olsaydı 30 dakikada <Num>{Math.round((P * 1800) / 1000)} kJ</Num> ederdi.
          </InfoLine>
        </RowItem>
        <LossRow />
      </RowList>
      <Assumption>Bariyerler ısı kaybetmiyor sayılıyor; ısı onlardan yalnız komşu hücreye geçer.</Assumption>
      <Kinds />
    </ThoughtCard>
  );
}

function EtkilerYuz() {
  const rows = useOneOpen({ initial: "cool" });
  const [whole, setWhole] = useState("face");
  const [face, setFace] = useState("right");
  return (
    <ThoughtCard title={ETKILER_TITLE} note={'Üç etki. Açık olan satırda "nerede" sorusu yerinde açıldı.'}>
      <RowList ctl={rows} label="Etkiler">
        <RowItem
          id="heat"
          name="Isıtma"
          summary={<b>500 W</b>}
          chevron={false}
          trailing={
            <>
              <Pill>Hücre B'nin tamamı</Pill>
              <Pill>Darbe, 60–180 s</Pill>
            </>
          }
          hint
        >
          <FieldLine>
            <Field label="Ne kadar">
              <NumberBox value="500" unit="W" onText={() => undefined} />
            </Field>
          </FieldLine>
        </RowItem>
        <LossRow />
        <RowItem id="cool" name="Akışkanla soğutma" summary="20 °C, 0,02 kg/s" chevron={false} hint>
          <FieldLine>
            <Field label="Giriş sıcaklığı">
              <NumberBox value="20" unit="°C" onText={() => undefined} />
            </Field>
            <Field label="Debi">
              <NumberBox value="0,02" unit="kg/s" onText={() => undefined} />
            </Field>
            <Field label="Nerede">
              <PillMenu selected value="c-right" options={[{ id: "c-right", label: "Hücre C'nin sağ yüzü" }]} onChange={() => undefined} />
            </Field>
            <Field label="Zamanla">
              <PillMenu value="const" options={FORMS} onChange={() => undefined} />
            </Field>
          </FieldLine>
          <Divider />
          <FieldLine>
            <Segmented
              label="Nerede"
              options={[
                { id: "whole", label: "Parçanın tamamı" },
                { id: "face", label: "Bir yüzü" },
              ]}
              value={whole}
              onChange={setWhole}
            />
            <PillMenu aria-label="Parça" value="c" options={PACK.map((p) => ({ id: p.id, label: p.name }))} onChange={() => undefined} />
          </FieldLine>
          <ChoiceGrid
            label="Yüz"
            items={[
              { id: "left", label: "Sol yüz" },
              { id: "right", label: "Sağ yüz" },
              { id: "front", label: "Ön yüz" },
              { id: "back", label: "Arka yüz" },
              { id: "top", label: "Üst yüz" },
              { id: "bottom", label: "Alt yüz" },
            ]}
            value={face}
            onChange={setFace}
          />
          <InfoLine>Bir yüzden soğutma, Hücre C'yi tek sıcaklık yerine kalınlığı boyunca çözer. Model kartında görürsün.</InfoLine>
        </RowItem>
      </RowList>
      <Kinds />
    </ThoughtCard>
  );
}

/* ---------------------------------------------------------------- card 3: Soru */

const SORU_TITLE = "Ne öğrenmek istiyorsun?";
const VIEWS: MenuOption[] = [
  { id: "curve", label: "Sayı ve eğri" },
  { id: "number", label: "Yalnız sayı" },
  { id: "map", label: "Renkli harita" },
];
const WHICH: MenuOption[] = [
  { id: "max", label: "En yüksek" },
  { id: "min", label: "En düşük" },
  { id: "mean", label: "Ortalama" },
];

function Sentence({ text }: { text: string }) {
  const [v, setV] = useState(text);
  return (
    <FieldLine>
      <Field label="Sorun (başlık ve cevabın üst satırı olur)" grow>
        <TextBox value={v} onChange={setV} trailing="isteğe bağlı" />
      </Field>
    </FieldLine>
  );
}

function GoalBody({ where, limit, focus }: { where: string; limit: string; focus?: boolean }) {
  const [view, setView] = useState("curve");
  const [which, setWhich] = useState("max");
  const [sense, setSense] = useState("upper");
  const [lim, setLim] = useState(limit);
  return (
    <>
      <FieldLine>
        <Field label="Büyüklük">
          <TextBox value="Sıcaklık" onChange={() => undefined} trailing="°C" readOnly />
        </Field>
        <Field label="Nerede">
          <PillMenu selected value="w" options={[{ id: "w", label: where }]} onChange={() => undefined} />
        </Field>
        <Field label="Hangi değer">
          <PillMenu value={which} options={WHICH} onChange={setWhich} />
        </Field>
        <Field label="Görünüm">
          <PillMenu selected value={view} options={VIEWS} onChange={setView} />
        </Field>
      </FieldLine>
      <FieldLine>
        <Field label="Sınır">
          <Segmented
            options={[
              { id: "none", label: "Yok" },
              { id: "upper", label: "Üst sınır" },
              { id: "lower", label: "Alt sınır" },
            ]}
            value={sense}
            onChange={setSense}
          />
        </Field>
        <Field label="Değer">
          <NumberBox value={lim} unit="°C" units={TEMP} onText={setLim} autoFocus={focus} />
        </Field>
        <Field label="Yargılayan">
          <Pill plain>Senin sınırın</Pill>
        </Field>
      </FieldLine>
      {sense !== "none" ? (
        <LimitBar
          min={-4}
          max={293}
          start={20}
          limit={num(lim)}
          sense={sense === "upper" ? "upper" : "lower"}
          startLabel="20 °C başlangıç"
          limitLabel={`${lim} °C sınırın`}
          maxLabel="270 °C"
          label={`Sınır ${lim} °C`}
        />
      ) : null}
    </>
  );
}

function KindBody({ kind: k0, focusHigh }: { kind: string; focusHigh?: boolean }) {
  const [kind, setKind] = useState(k0);
  const [d, setD] = useState("30");
  const [lo, setLo] = useState("200");
  const [hi, setHi] = useState("800");
  const [n, setN] = useState("4");
  const runs = Math.max(1, Math.round(num(n)));
  const values = Array.from({ length: runs }, (_, i) => Math.round(num(lo) + (runs > 1 ? (i * (num(hi) - num(lo))) / (runs - 1) : 0)));
  return (
    <>
      <FieldLine>
        <Field label="Tür">
          <Segmented
            options={[
              { id: "time", label: "Zamanla" },
              { id: "sweep", label: "Aralığı tara" },
              { id: "sens", label: "Duyarlılık" },
              { id: "unc", label: "Belirsizlik" },
              { id: "conv", label: "Yakınsama" },
            ]}
            value={kind}
            onChange={setKind}
          />
        </Field>
        <Field label="Süre">
          <NumberBox value={d} unit="dk" short onText={setD} />
        </Field>
      </FieldLine>
      {kind === "sweep" ? (
        <>
          <Divider />
          <FieldLine>
            <Field label="Değişen girdi" grow>
              <TextBox value="Isıtma gücü · Hücre B" onChange={() => undefined} readOnly />
            </Field>
            <Field label="Alt uç">
              <NumberBox value={lo} unit="W" onText={setLo} />
            </Field>
            <Field label="Üst uç">
              <NumberBox value={hi} unit="W" onText={setHi} autoFocus={focusHigh} />
            </Field>
            <Field label="Adım">
              <NumberBox value={n} short onText={setN} />
            </Field>
          </FieldLine>
          <InfoLine>
            <Num>{runs} koşu</Num> (<Num>{values.join(", ")} W</Num>). Komşu hücrelerin <Num>80 °C</Num> sınırını hangi darbe gücünde aştığını tek grafikte çizer.
          </InfoLine>
        </>
      ) : null}
    </>
  );
}

const viewPill = <Pill>Sayı ve eğri</Pill>;

function SoruAcemi() {
  const rows = useOneOpen();
  return (
    <ThoughtCard dense="question" title={SORU_TITLE} note="Sorunu bir cümleyle yaz; bakılacak büyüklüğü ve süreyi seç. Dokuz ayrı ekran yerine tek düşünce.">
      <RowList ctl={rows} label="Soru">
        <Sentence text="Blok bir günde ne kadar ısınır?" />
        <RowItem
          id="g1"
          name="Sıcaklık"
          summary={
            <>
              Kutu 1 içinde <b>en yüksek</b> · sınır <b>250 °C</b>
            </>
          }
          trailing={viewPill}
          hint
        >
          <GoalBody where="Kutu 1" limit="250" />
        </RowItem>
        <AddLine tight>
          <AddButton>Hedef</AddButton>
        </AddLine>
        <Divider />
        <RowItem
          id="kind"
          name="Süre ve tür"
          summary={
            <>
              <b>Zamanla izle</b> · <b>1 gün</b>{" "}
              <span className="num" style={{ color: "var(--tc-dim)" }}>
                (86 400 s)
              </span>
            </>
          }
          hint
        >
          <KindBody kind="time" />
        </RowItem>
      </RowList>
      <Assumption>Koşu hesapladığı bütün veriyi saklar; cevap sayfası önce bu hedefi ve zaman eğrisini gösterir.</Assumption>
    </ThoughtCard>
  );
}

const goal2 = (
  <RowItem
    id="g2"
    name="2. Hedef — Sıcaklık"
    summary={
      <>
        <b>Hücre A, C</b> · en yüksek · <b>&lt; 80 °C</b>
      </>
    }
    trailing={viewPill}
    hint
  >
    <GoalBody where="Hücre A, C" limit="80" />
  </RowItem>
);

function SoruUzman() {
  const rows = useOneOpen({ initial: "g1" });
  return (
    <ThoughtCard dense="question" title={SORU_TITLE} note="İki hedef. Açık olan hedefin baktığı parça sahnede parlıyor; sınır ve görünüm yerinde seçiliyor.">
      <RowList ctl={rows} label="Soru">
        <Sentence text="Hücre B ısıl kaçağa girer mi, komşularını sürükler mi?" />
        <RowItem id="g1" name="1. Hedef — Sıcaklık" summary="Hücre B · en yüksek · < 150 °C" trailing={viewPill} hint>
          <GoalBody where="Hücre B" limit="150" focus />
        </RowItem>
        {goal2}
        <AddLine tight>
          <AddButton>Hedef</AddButton>
        </AddLine>
        <Divider />
        <RowItem
          id="kind"
          name="Süre ve tür"
          summary={
            <>
              <b>Zamanla izle</b> · <b>30 dakika</b>{" "}
              <span className="num" style={{ color: "var(--tc-dim)" }}>
                (1 800 s)
              </span>
            </>
          }
          hint
        >
          <KindBody kind="time" />
        </RowItem>
      </RowList>
    </ThoughtCard>
  );
}

function SoruTara() {
  const rows = useOneOpen({ initial: "kind" });
  return (
    <ThoughtCard dense="question" title={SORU_TITLE} note={'Soru türü "Aralığı tara" seçildiğinde neyin değişeceği ayrı bir durağa gitmeden hemen burada açılır.'}>
      <RowList ctl={rows} label="Soru">
        <Sentence text="Hücre B ısıl kaçağa girer mi, komşularını sürükler mi?" />
        <RowItem
          id="g1"
          name="1. Hedef — Sıcaklık"
          summary={
            <>
              <b>Hücre B</b> · en yüksek · <b>&lt; 150 °C</b>
            </>
          }
          trailing={viewPill}
          hint
        >
          <GoalBody where="Hücre B" limit="150" />
        </RowItem>
        {goal2}
        <Divider />
        <RowItem id="kind" name="Süre ve soru türü" summary={<b>Aralığı tara</b>} hint>
          <KindBody kind="sweep" focusHigh />
        </RowItem>
      </RowList>
    </ThoughtCard>
  );
}

/* ---------------------------------------------------------------- card 4: Model */

const MODEL_TITLE = "Böyle hesaplanacak";
const RIGOUR: MenuOption[] = [
  { id: "sketch", label: "Taslak" },
  { id: "design", label: "Tasarım" },
  { id: "publish", label: "Yayın" },
];

function Rigour({ initial }: { initial: string }) {
  const [v, setV] = useState(initial);
  return <PillMenu aria-label="Titizlik" label={`Titizlik: ${RIGOUR.find((r) => r.id === v)?.label}`} value={v} options={RIGOUR} onChange={setV} />;
}

const METHODS = [
  { id: "lumped", title: "Parça başına tek sıcaklık", detail: "İçerideki farkı çözmez; 4 temas yüzünden hızlı ısı dengesi (lumped)", meta: "tarama · anında" },
  { id: "stack", title: "Kalınlık boyunca çöz", detail: "1 boyutlu sonlu eleman, parça başına 20 düğüm (heat.stack_1d)", meta: "çalışma · saniyeler" },
  { id: "mesh", title: "Üç boyutlu ağ üzerinde çöz", detail: "Parçaları uyumlu dörtyüzlü ağa böler; yerleşik FEM ya da CalculiX (meshfem)", meta: "referans · dakikalar" },
];

function MethodBody({ focus }: { focus?: boolean }) {
  const [m, setM] = useState("stack");
  const [nodes, setNodes] = useState("20");
  const [contact, setContact] = useState("perfect");
  return (
    <>
      <MethodList label="Yöntem" items={METHODS} value={m} onChange={setM} />
      <FieldLine>
        <Field label="Kalınlık boyunca düğüm">
          <NumberBox value={nodes} onText={setNodes} autoFocus={focus} />
        </Field>
        <Field label="Temas direnci">
          <PillMenu
            value={contact}
            options={[
              { id: "perfect", label: "Mükemmel temas (0 K·m²/W)" },
              { id: "own", label: "Kendi değerin" },
            ]}
            onChange={setContact}
          />
        </Field>
        <LineEnd>
          <InfoLink>Diğer 14 ayar</InfoLink>
        </LineEnd>
      </FieldLine>
    </>
  );
}

function ReactionBody() {
  const [on, setOn] = useState<Record<string, boolean>>({ a: true, b: true, c: true, ab: false, bc: false });
  const [ea, setEa] = useState("125");
  const [dh, setDh] = useState("180");
  const [pre, setPre] = useState("2,5e12");
  const flip = (id: string) => setOn((o) => ({ ...o, [id]: !o[id] }));
  const order = ["a", "b", "c", "ab", "bc"];
  return (
    <>
      <FieldLine>
        <Field label="Hangi parçalarda oluyor" full>
          <PillSet>
            {order.map((id) => {
              const p = PACK.find((x) => x.id === id)!;
              return (
                <Pill key={id} plain pressed={on[id]} muted={!on[id]} onClick={() => flip(id)}>
                  {on[id] ? p.name : `${p.name} · yok`}
                </Pill>
              );
            })}
          </PillSet>
        </Field>
      </FieldLine>
      <FieldLine>
        <Field label="Aktivasyon enerjisi Ea">
          <NumberBox value={ea} unit="kJ/mol" onText={setEa} autoFocus />
        </Field>
        <Field label="Tepkime ısısı ΔH">
          <NumberBox value={dh} unit="kJ/mol" onText={setDh} />
        </Field>
        <Field label="Ön çarpan A">
          <NumberBox value={pre} unit="1/s" onText={setPre} />
        </Field>
      </FieldLine>
      <InfoLine>
        Darbe bittikten sonra hücrenin kendi kendine ısıl kaçağa gidip gitmeyeceğini bu üç sayı belirler. <InfoLink>Diğer 7 ayar</InfoLink>
      </InfoLine>
    </>
  );
}

function ModelAcemi() {
  const rows = useOneOpen();
  return (
    <ThoughtCard
      dense="model"
      title={MODEL_TITLE}
      aside={<Rigour initial="design" />}
      note="Sorundan kurulan model ve neye dayandığı aşağıda. Olduğu gibi koşabilir ya da bir satırı açıp değiştirebilirsin."
      footer={
        <Contract>
          <ContractLine term="Cevaplayacağı">
            Kutu 1 içinde en yüksek sıcaklık (<Num>250 °C</Num> sınırına karşı) ve 1 günlük seyri.
          </ContractLine>
          <ContractLine term="Dayandığı">
            <Num>100 W</Num> ısı Kutu 1 hacmine dağılır; dış yüzler yalıtılmıştır, ısı dışarı çıkmaz.
          </ContractLine>
          <ContractLine term="Söylemeyeceği">Yanal yayılım çözülmez (yalnız kalınlık boyunca); ışınım ve erime kapalıdır.</ContractLine>
          <ContractLine term="Maliyeti">
            <Num>1 koşu</Num> · en yavaş parçası saniyeler sürer.
          </ContractLine>
        </Contract>
      }
    >
      <RowList ctl={rows} label="Model">
        <RowItem
          id="heat"
          name="Isı yayılımı"
          summary={
            <>
              Kalınlık boyunca · <b>1B sonlu eleman, 20 düğüm</b> · Kutu 1
            </>
          }
          trailing={<Pill plain>saniyeler</Pill>}
          hint
        >
          <MethodBody />
        </RowItem>
      </RowList>
      <AddLine
        style={{ marginTop: 10 }}
        aside={
          <>
            16 sabit kütüphaneden · <InfoLink>gör</InfoLink>
          </>
        }
      >
        <AddButton>Başka bir şey de oluyor</AddButton>
      </AddLine>
      <Divider />
    </ThoughtCard>
  );
}

function ModelUzman() {
  const rows = useOneOpen({ initial: "react" });
  return (
    <ThoughtCard
      dense="model"
      title={MODEL_TITLE}
      aside={<Rigour initial="design" />}
      note="Üç olay birlikte çalışıyor. Cevabı belirleyen başta gelen girdiler gizlenmez, satırın içinde açık durur."
      footer={
        <Contract>
          <ContractLine term="Cevaplayacağı">
            Hücre B (&lt; <Num>150 °C</Num>) ve Hücre A, C (&lt; <Num>80 °C</Num>) tepe sıcaklıkları · <Num>1 koşu</Num>, saniyeler.
          </ContractLine>
          <ContractLine term="Söylemeyeceği">Hücre içi sıcaklık farkı çözülmez (parça başına tek sıcaklık); gaz basıncı hesaplanmaz.</ContractLine>
        </Contract>
      }
    >
      <RowList ctl={rows} label="Model">
        <RowItem
          id="heat"
          name="Isı dengesi"
          summary={
            <>
              Parça başına tek sıcaklık, 4 temas · <b>5 parça</b>
            </>
          }
          trailing={<Pill plain>anında</Pill>}
          hint
        >
          <MethodBody />
        </RowItem>
        <RowItem id="react" name="Ekzotermik ayrışma tepkimesi" summary="Arrhenius · Ea 125, ΔH 180 kJ/mol" hint="Arrhenius küresel hız · Enter ile kapat">
          <ReactionBody />
        </RowItem>
        <RowItem
          id="trip"
          name="Koruma kesicisi"
          summary={
            <>
              Hücre B <b>147 °C (420 K)</b> aştığı anı kaydeder
            </>
          }
          trailing={<Pill plain>anında</Pill>}
          hint
        >
          <FieldLine>
            <Field label="Eşik">
              <NumberBox value="147" unit="°C" units={TEMP} onText={() => undefined} />
            </Field>
          </FieldLine>
        </RowItem>
      </RowList>
      <AddLine tight>
        <AddButton>Başka bir şey de oluyor</AddButton>
        <AddButton>Dış çözücü</AddButton>
      </AddLine>
      <Divider />
    </ThoughtCard>
  );
}

function ModelYontem() {
  const rows = useOneOpen({ initial: "heat" });
  return (
    <ThoughtCard
      dense="model"
      title={MODEL_TITLE}
      aside={<Rigour initial="publish" />}
      note={'Gizli "Uzman" anahtarı yok: satıra tıklayınca hem düz açıklaması hem gerçek çözücü adı görünür.'}
      footer={
        <Contract>
          <ContractLine term="Cevaplayacağı">
            Her hücrenin iç sıcaklık profili ve tepe noktası · <Num>1 koşu</Num>, saniyeler.
          </ContractLine>
        </Contract>
      }
    >
      <RowList ctl={rows} label="Model">
        <RowItem id="heat" name="Isı yayılımı nasıl çözülsün?" summary={<b>Kalınlık boyunca çöz</b>} hint="5 parçanın tamamı · Enter ile kapat">
          <MethodBody focus />
        </RowItem>
        <RowItem
          id="react"
          name="Ekzotermik ayrışma"
          summary={
            <>
              Arrhenius · <b>Ea 125</b>, <b>ΔH 180 kJ/mol</b> · Hücre A, B, C
            </>
          }
          hint="Arrhenius küresel hız · Enter ile kapat"
        >
          <ReactionBody />
        </RowItem>
        <RowItem
          id="trip"
          name="Koruma kesicisi"
          summary={
            <>
              Hücre B <b>147 °C (420 K)</b> aştığı anı kaydeder
            </>
          }
          hint
        >
          <FieldLine>
            <Field label="Eşik">
              <NumberBox value="147" unit="°C" units={TEMP} onText={() => undefined} />
            </Field>
          </FieldLine>
        </RowItem>
      </RowList>
      <Divider />
    </ThoughtCard>
  );
}
