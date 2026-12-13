/**
 * ?model-demo=<state>   Card 4 (Model) rebuilt from its building blocks in the approved mockup's four
 * states (?tek ?seviye ?zincir ?dongu), plus states that load the pieces
 * the mockup does not show (4 and 5 solvers, which parts and lead inputs, the add list open).
 * A development page: import.meta.env.DEV only (App.tsx loads it lazily, a build does not carry it).
 * Every word and number below is the mockup's example data, Turkish as there, written as "study"
 * Texts (said verbatim); none of it belongs in product code. Open with ?api=mock&lang=tr.
 *
 *   tek seviye zincir dongu        the four approved states
 *   zincir4 zincir5 uzman ekle     the strip with 4 and 5 solvers (an unproven link open), which
 *                                  parts + lead inputs (model.html ?uzman), the add line's list open
 */
import { useState, type ReactNode } from "react";
import type { Json, Txt } from "../../../../api/types";
import { Button } from "../../../../components";
import { TitleBar } from "../../../../shell/TitleBar";
import { Assumption, Contract, ContractLine, Divider, InfoLine, InfoLink, Num, Pill, PillMenu, RowItem, RowList, ThoughtCard, useOneOpen, type MenuOption } from "../../../../ui/thought";
import type { Field } from "../../types";
import { ChainStrip, LeadInputs, LevelList, LinkList, LoopSettings, ModelAdd, PartsPick, Verdict, type AddChoice, type Chain, type Level, type LinkView, type LoopView } from "./index";

export const MODEL_DEMO_STATES = ["tek", "seviye", "zincir", "dongu", "zincir4", "zincir5", "uzman", "ekle"] as const;
type State = (typeof MODEL_DEMO_STATES)[number];

/** a sentence said as it is (the demo's stand-in for the service's Text) */
const s = (text: string): Txt => ({ key: null, text, source: "study" });

function fld(id: string, label: string, kind: Field["kind"], value: Json, extra: Partial<Field> = {}): Field {
  return { id, label: s(label), kind, value, unit: null, units: [], default: value, required: false, assumed: false, from: "you", ...extra };
}

export default function ModelDemo() {
  const q = new URLSearchParams(location.search).get("model-demo") ?? "";
  const st = (MODEL_DEMO_STATES as readonly string[]).includes(q) ? (q as State) : null;
  if (!st) return <Index />;
  const a = st === "tek" || st === "seviye" || st === "ekle";
  const study = a ? "Blok bir günde ne kadar ısınır?" : st === "zincir" || st === "zincir5" ? "KRUSTY: güç kendi kendine nasıl oturur?" : st === "uzman" ? "Hücre B ısıl kaçağa girer mi, komşularını sürükler mi?" : "Yakıtta ısı ve sıcaklık nerede dengelenir?";
  return (
    <>
      <TitleBar />
      <StudyPill text={study} />
      <Rail at={3} />
      {st === "tek" ? <Tek /> : null}
      {st === "seviye" ? <Seviye /> : null}
      {st === "zincir" ? <Zincir /> : null}
      {st === "dongu" ? <Dongu /> : null}
      {st === "zincir4" ? <Zincir4 /> : null}
      {st === "zincir5" ? <Zincir5 /> : null}
      {st === "uzman" ? <Uzman /> : null}
      {st === "ekle" ? <Tek addOpen /> : null}
      <Bottom />
    </>
  );
}

function Index() {
  return (
    <main style={{ position: "fixed", inset: "60px 0 0 0", overflow: "auto", padding: "40px 64px", pointerEvents: "auto" }}>
      <h1 style={{ margin: "0 0 16px", fontWeight: 300, fontSize: 36, letterSpacing: "-0.03em" }}>Card 4, Model: the model2 states</h1>
      <ul style={{ display: "grid", gridTemplateColumns: "repeat(4, minmax(0, 200px))", gap: 8, margin: 0, padding: 0, listStyle: "none" }}>
        {MODEL_DEMO_STATES.map((x) => (
          <li key={x}>
            <a href={`?api=mock&lang=tr&model-demo=${x}`} style={{ color: "var(--text-1)" }}>
              {x}
            </a>
          </li>
        ))}
      </ul>
    </main>
  );
}

/* ---------------------------------------------------------------- the shell around (demo copy of ThoughtDemo's) */

const STATIONS = ["Sistem", "Etkiler", "Soru", "Model", "Cevap"];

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

function StudyPill({ text }: { text: string }) {
  return (
    <div className="bar-slot">
      <div className="sentence-bar glass glass-pill">
        <div className="bar-head">
          <span className="bar-text">{text}</span>
        </div>
      </div>
    </div>
  );
}

function Bottom() {
  return (
    <div className="bottom-row">
      <div className="bottom-actions">
        <Button variant="quiet" className="bottom-back">
          ‹ Geri
        </Button>
        <Button variant="primary" size="l" kbd="Enter" className="bottom-continue">
          Koş
        </Button>
        <Pill onClick={() => undefined} style={{ height: 36 }}>
          Klasör: yerel koşular <span className="num" style={{ color: "var(--tc-dim)" }}>· 57 GB boş</span>
        </Pill>
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- the card's frame */

const TITLE = "Böyle hesaplanacak";
const RIGOUR: MenuOption[] = [
  { id: "sizing", label: "Kaba boyutlandırma" },
  { id: "design", label: "Tasarım" },
  { id: "publication", label: "Yayın" },
  { id: "safety", label: "Güvenlik dosyası" },
];

function Rigour({ initial }: { initial: string }) {
  const [v, setV] = useState(initial);
  return <PillMenu aria-label="Titizlik" label={`Titizlik: ${RIGOUR.find((r) => r.id === v)?.label}`} value={v} options={RIGOUR} onChange={setV} />;
}

function Card({ rigour = "design", note, footer, children }: { rigour?: string; note: string; footer?: ReactNode; children: ReactNode }) {
  return (
    <ThoughtCard dense="model" title={TITLE} aside={<Rigour initial={rigour} />} note={note} footer={footer}>
      {children}
    </ThoughtCard>
  );
}

const PHENOMENA: AddChoice[] = [
  { id: "creep", label: s("Sünme"), detail: s("Sıcakta yük altında yavaş şekil değişimi (creep.norton)"), available: true, parts: ["Kutu 1"] },
  { id: "melt", label: s("Erime ve katılaşma"), detail: s("Gizli ısıyla faz değişimi (phase.enthalpy)"), available: true, parts: ["Kutu 1"] },
  { id: "rad", label: s("Işınımla ısı kaybı"), available: false, why_not: s("Bu parçada sunulmuyor: çevre sıcaklığı verilmemiş") },
];
const SOLVERS: AddChoice[] = [{ id: "meshfem", label: s("meshfem: üç boyutlu ağda ısı"), available: true }];

/* ---------------------------------------------------------------- story A: one solver */

const LEVELS_A: Level[] = [
  {
    id: "heat/lumped",
    plain: s("Tek sıcaklık"),
    help: s("Parça başına bir sayı; parçanın içindeki farkı göstermez (heat.lumped)"),
    tier: s("tarama"),
    cost: s("anında"),
    chosen: true,
    available: true,
    why_not: null,
    runs_here: true,
    switch: null,
  },
  {
    id: "heat/stack_1d",
    plain: s("Tek yönde, kalınlık boyunca"),
    help: s("Kalınlık boyunca çözer (heat.stack_1d)"),
    tier: s("çalışma"),
    cost: s("saniyeler"),
    chosen: false,
    available: false,
    why_not: s("Bu parçada sunulmuyor: tek başına duran bir kutunun yönü yok. Komşusuna değen kutuda, tüpte ve kürede var (heat.stack_1d)"),
    runs_here: true,
    switch: null,
  },
  {
    id: "engine/meshfem",
    plain: s("Üç boyutlu ağda"),
    help: s("Parçayı dörtyüzlü ağa böler, her yönde çözer; yüzlere ayrı koşul verilebilir. Bir seferde tek parça (meshfem, çekirdeğin kendi çözücüsü)"),
    tier: s("referans"),
    cost: s("dakikalar"),
    chosen: false,
    available: true,
    why_not: null,
    runs_here: false,
    switch: { method: "service.set_settings", params: { fence: "native" } },
  },
  {
    id: "engine/calculix",
    plain: s("CalculiX ile"),
    help: s("Üç boyutlu sonlu eleman (CalculiX)"),
    tier: null,
    cost: s("dış program"),
    chosen: false,
    available: false,
    why_not: s("Elle hazırlanmış bir vaka dosyası ister; ilkel şekilden yazılamıyor"),
    runs_here: false,
    switch: null,
  },
];

const LEAD_A: Field[] = [
  fld("cp", "Özgül ısı", "number_unit", { value: 500, unit: "J/kg/K" }, { unit: "J/kg/K", units: ["J/kg/K"], assumed: true, from: "material" }),
  fld("rho", "Yoğunluk", "number_unit", { value: 7.9, unit: "g/cm3" }, { unit: "g/cm3", units: ["g/cm3"], assumed: true, from: "material" }),
];

function HeatBody({ focusLead }: { focusLead?: boolean }) {
  const [levels, setLevels] = useState(LEVELS_A);
  const [fields, setFields] = useState(LEAD_A);
  return (
    <>
      <LevelList levels={levels} onChoose={(l) => setLevels((ls) => ls.map((x) => ({ ...x, chosen: x.id === l.id })))} onSwitch={() => undefined} />
      <Divider />
      <LeadInputs
        lead={fields}
        others={[]}
        more
        note={s("Tek sıcaklıkta cevabı bu iki sayı ve verilen ısı belirler.")}
        onCommit={(f, v) => setFields((fs) => fs.map((x) => (x.id === f.id ? { ...x, value: v, assumed: false, from: "you" } : x)))}
        autoFocus={focusLead ? "cp" : undefined}
      />
    </>
  );
}

function Tek({ addOpen }: { addOpen?: boolean }) {
  const rows = useOneOpen();
  return (
    <Card
      note="Tek çözücü çalışıyor. Olduğu gibi koşabilir ya da satırı açıp nasıl çözüldüğünü değiştirebilirsin."
      footer={
        <Contract>
          <ContractLine term="Cevaplayacağı">
            Kutu 1 içinde en yüksek sıcaklık (<Num>250 °C</Num> sınırına karşı) ve 1 günlük seyri.
          </ContractLine>
          <ContractLine term="Dayandığı">
            <Num>100 W</Num> ısı Kutu 1 hacmine dağılır; dış yüzler yalıtılmıştır, ısı dışarı çıkmaz.
          </ContractLine>
          <ContractLine term="Söylemeyeceği">Parçanın içinde sıcaklık farkı yok sayılır; ışınım ve erime kapalı.</ContractLine>
          <ContractLine term="Maliyeti">
            <Num>1 koşu</Num> · anında biter.
          </ContractLine>
        </Contract>
      }
    >
      <RowList ctl={rows} label="Model">
        <RowItem
          id="heat"
          name={rows.open === "heat" ? "Isı yayılımı nasıl çözülsün?" : "Isı"}
          summary={
            <>
              Parça başına tek sıcaklık · <b>heat.lumped</b> · Kutu 1
            </>
          }
          trailing={
            <>
              <Pill plain>tek sıcaklık</Pill>
              <Pill plain>anında</Pill>
            </>
          }
          hint="Kutu 1 · Enter ile kapat"
        >
          <HeatBody />
        </RowItem>
      </RowList>
      <Assumption>
        Kutu 1 tek sıcaklıkla çözülüyor: parçanın içindeki farkı ve sıcak noktayı göstermez. <InfoLink onClick={() => rows.setOpen("heat")}>Üç boyutlu çöz</InfoLink>
      </Assumption>
      <ModelAdd phenomena={PHENOMENA} solvers={SOLVERS} onAdd={() => undefined} style={{ marginTop: 10 }} initialOpen={addOpen ? "phenomenon" : null} />
      <Divider />
    </Card>
  );
}

function Seviye() {
  const rows = useOneOpen({ initial: "heat" });
  return (
    <Card note="Aynı olay birkaç düzeyde çözülebilir. Yerleşik yöntemler ve çözücüler aynı listede; her biri neyi gösterdiğini söyler.">
      <RowList ctl={rows} label="Model">
        <RowItem
          id="heat"
          name={rows.open === "heat" ? "Isı yayılımı nasıl çözülsün?" : "Isı"}
          summary={
            <>
              Parça başına tek sıcaklık · <b>heat.lumped</b> · Kutu 1
            </>
          }
          trailing={
            <>
              <Pill plain>tek sıcaklık</Pill>
              <Pill plain>anında</Pill>
            </>
          }
          hint="Kutu 1 · Enter ile kapat"
        >
          <HeatBody focusLead />
        </RowItem>
      </RowList>
      <ModelAdd phenomena={PHENOMENA} solvers={SOLVERS} onAdd={() => undefined} style={{ marginTop: 10 }} />
    </Card>
  );
}

/* ---------------------------------------------------------------- shipped coupled studies */

/** the strip wired as the card wires it: a node lit marks its row, a click opens it */
function useChain(chain: Chain, initial?: string) {
  const rows = useOneOpen({ initial: initial ?? null });
  const [marked, setMarked] = useState<string | null>(null);
  const lit = chain.nodes.find((n) => n.row && n.row === rows.open)?.id ?? null;
  const strip = <ChainStrip chain={chain} lit={lit} onLight={(n) => setMarked(n?.row ?? null)} onOpen={(n) => n.row && rows.setOpen(n.row)} />;
  const mark = (id: string) => (marked === id ? "tc-m-marked" : "");
  return { rows, strip, mark };
}

const KRUSTY: Chain = {
  nodes: [
    { id: "openmc", name: s("OpenMC"), plain: s("Nötron taşınımı"), where: s("bir kez, başlamadan önce"), runs_here: true, parts: ["Yakıt"], row: "n" },
    { id: "pk", name: s("Nokta kinetiği"), plain: s("Gücün zamanla değişimi"), where: s("yerleşik · her alt adım"), runs_here: true, parts: ["Yakıt"], row: "pk" },
    { id: "meshfem", name: s("meshfem"), plain: s("Isı, üç boyutlu ağda"), where: s("Yakıt · her adım"), runs_here: false, parts: ["Yakıt"], row: "heat" },
  ],
  edges: [
    { id: "e1", from: "openmc", to: "pk", quantity: s("kinetik sayıları"), cadence: s("başta bir kez") },
    { id: "e2", from: "pk", to: "meshfem", quantity: s("güç"), cadence: s("her adım") },
    { id: "e3", from: "meshfem", to: "pk", quantity: s("sıcaklık"), cadence: s("adım boyunca sabit") },
  ],
};
const KRUSTY_LINKS: LinkView[] = [
  { id: "l1", quantity: s("Kinetik sayıları"), from: s("OpenMC"), to: s("Nokta kinetiği"), where: s("Yakıt"), cadence: s("başta bir kez"), proven: { by: "krusty_free_run" } },
  { id: "l2", quantity: s("Güç"), from: s("Nokta kinetiği"), to: s("meshfem"), where: s("Yakıt"), cadence: s("her adım"), proven: { by: "krusty_free_run" } },
  { id: "l3", quantity: s("Sıcaklık"), from: s("meshfem"), to: s("Nokta kinetiği"), where: s("Yakıt"), cadence: s("adım boyunca sabit"), proven: { by: "krusty_free_run" } },
];

const COUPLING = (value: "explicit" | "picard") =>
  fld("coupling", "Birbirlerini besledikleri için", "choice", value, {
    choices: [
      { id: "explicit", label: s("Sırayla, bir kez") },
      { id: "picard", label: s("Anlaşana kadar yinele") },
    ],
  });
const LOOP_FIELDS = (value: "explicit" | "picard"): Field[] => [
  COUPLING(value),
  fld("coupling_iters", "En çok tur", "int", 200, { minimum: 1 }),
  fld("coupling_tol", "Anlaşma eşiği (bağıl)", "number", 1e-12, { minimum: 0 }),
  fld("coupling_relax", "Gevşetme", "number", 1, { minimum: 0, maximum: 1 }),
];

function Loop({ initial, help, focus }: { initial: "explicit" | "picard"; help: string; focus?: string }) {
  const [loop, setLoop] = useState<LoopView>({ id: "loop1", solvers: [], fields: LOOP_FIELDS(initial), help: s(help) });
  const ids: Record<string, string> = { coupling: "coupling", iters: "coupling_iters", tol: "coupling_tol", relax: "coupling_relax" };
  return <LoopSettings loop={loop} autoFocus={focus} onSet={(p, v) => setLoop((l) => ({ ...l, fields: l.fields.map((f) => (f.id === ids[p] ? { ...f, value: v } : f)) }))} />;
}

const said = (text: string) => <InfoLine>{text}</InfoLine>;

function Zincir() {
  const { rows, strip, mark } = useChain(KRUSTY);
  return (
    <Card
      rigour="publication"
      note="Üç çözücü birlikte çalışıyor. Şema aralarında neyin geçtiğini gösterir; satırlar aynı çözücülerdir."
      footer={
        <Contract>
          <ContractLine term="Cevaplayacağı">Yakıtta sıcaklık ve gücün zamanla seyri.</ContractLine>
          <ContractLine term="Maliyeti">
            <Num>1 koşu</Num> · en yavaş parçası dakikalar sürer.
          </ContractLine>
        </Contract>
      }
    >
      {strip}
      <RowList ctl={rows} label="Model">
        <RowItem id="n" className={mark("n")} name="Nötron taşınımı" summary={<>OpenMC · <b>kayıtlı tablodan okunuyor</b>, program başlatılmıyor · bütün parçalar</>} trailing={<Pill plain>tablo</Pill>} hint>
          {said("OpenMC'nin daha önce kaydedilmiş sonuçları bir tablodan okunur; OpenMC bu koşuda başlatılmaz.")}
        </RowItem>
        <RowItem id="pk" className={mark("pk")} name="Gücün zamanla değişimi" summary={<>Nokta kinetiği · <b>neutronics.point_kinetics</b> · Yakıt</>} trailing={<Pill plain>anında</Pill>} hint>
          {said("Yerleşik nokta kinetiği, her alt adımda gücü hesaplar.")}
        </RowItem>
        <RowItem id="heat" className={mark("heat")} name="Isı, üç boyutlu ağda" summary="meshfem · geometriden kurulan ağ · Yakıt" trailing={<Pill plain>dakikalar</Pill>} hint>
          {said("meshfem Yakıt'ı dörtyüzlü ağa böler ve her adımda ısıyı çözer.")}
        </RowItem>
        <RowItem id="links" name="Aralarında geçenler" summary="3 bağ · sıcaklık bir adım boyunca sabit tutulur" hint>
          <LinkList links={KRUSTY_LINKS} />
          <Divider />
          <Loop initial="explicit" help="Sıcaklık bir adım boyunca sabit tutulur; bir sonraki adımda yenisi kullanılır." />
        </RowItem>
      </RowList>
      <Verdict verdict={{ text: s("Bu makinede koşmaz."), reasons: [s("meshfem ayrı bir program olarak başlatılmalı; güvenlik ayarı buna izin vermiyor.")], switch: { method: "service.set_settings", params: { fence: "native" } } }} onSwitch={() => undefined} />
      <ModelAdd phenomena={PHENOMENA} solvers={SOLVERS} onAdd={() => undefined} tight />
      <Divider />
    </Card>
  );
}

const COUPLED: Chain = {
  nodes: [
    { id: "openmc", name: s("OpenMC"), plain: s("Nötron taşınımı"), where: s("Yakıt · yerine formül duruyor"), runs_here: true, parts: ["Yakıt"], row: "n" },
    { id: "openfoam", name: s("OpenFOAM"), plain: s("Akış ve ısı taşınımı"), where: s("Yakıt · yerine formül duruyor"), runs_here: true, parts: ["Yakıt"], row: "f" },
  ],
  edges: [
    { id: "e1", from: "openmc", to: "openfoam", quantity: s("ısı üretimi"), cadence: s("her adım") },
    { id: "e2", from: "openfoam", to: "openmc", quantity: s("sıcaklık"), cadence: s("her adım") },
  ],
};
const COUPLED_LINKS: LinkView[] = [
  { id: "l1", quantity: s("Isı üretimi"), from: s("OpenMC"), to: s("OpenFOAM"), where: s("Yakıt"), cadence: s("her adım"), proven: { by: "coupled_study" } },
  { id: "l2", quantity: s("Sıcaklık"), from: s("OpenFOAM"), to: s("OpenMC"), where: s("Yakıt"), cadence: s("her adım"), proven: { by: "coupled_study" } },
];
const PICARD_HELP = "Her adımda iki çözücü, sayıları bu eşiğin altında oturana kadar yinelenir (Picard). Sırayla çözmek daha hızlıdır ama adım büyüklüğü kadar hata bırakır.";

function Dongu() {
  const { rows, strip, mark } = useChain(COUPLED, "links");
  return (
    <Card note="İki çözücü birbirini besliyor. Açık satır aralarında geçeni ve nasıl anlaştıklarını gösterir.">
      {strip}
      <RowList ctl={rows} label="Model">
        <RowItem id="n" className={mark("n")} name="Nötron taşınımı" summary={<>OpenMC yerine bir formül: <b>ısı = 100 · (1 − 0,002 · (T − 300))</b></>} trailing={<Pill plain>formül</Pill>} hint>
          {said("OpenMC başlatılmaz; yerine bu formül durur.")}
        </RowItem>
        <RowItem id="f" className={mark("f")} name="Akış ve ısı taşınımı" summary={<>OpenFOAM yerine bir formül: <b>T = 300 + 0,5 · ısı</b></>} trailing={<Pill plain>formül</Pill>} hint>
          {said("OpenFOAM başlatılmaz; yerine bu formül durur.")}
        </RowItem>
        <RowItem id="links" name="Aralarında geçenler" summary="2 bağ · anlaşana kadar yinelenir" hint="Enter ile kapat">
          <LinkList links={COUPLED_LINKS} />
          <Divider />
          <Loop initial="picard" help={PICARD_HELP} focus="coupling_tol" />
        </RowItem>
      </RowList>
      <ModelAdd phenomena={PHENOMENA} solvers={SOLVERS} onAdd={() => undefined} tight />
    </Card>
  );
}

/* ---------------------------------------------------------------- what the mockup does not show */

const FOUR: Chain = {
  nodes: [
    { id: "ccx", name: s("CalculiX"), plain: s("Gerilme ve şekil değişimi"), where: s("Kılıf · bir kez, başlamadan önce"), runs_here: false, parts: ["Kılıf"], row: "c" },
    { id: "openmc", name: s("OpenMC"), plain: s("Nötron taşınımı"), where: s("bütün parçalar · bir kez"), runs_here: true, parts: ["Yakıt", "Kılıf"], row: "n" },
    { id: "pk", name: s("Nokta kinetiği"), plain: s("Gücün zamanla değişimi"), where: s("yerleşik · her alt adım"), runs_here: true, parts: ["Yakıt"], row: "pk" },
    { id: "meshfem", name: s("meshfem"), plain: s("Isı, üç boyutlu ağda"), where: s("Yakıt · her adım"), runs_here: false, parts: ["Yakıt"], row: "heat" },
  ],
  edges: [
    { id: "e0", from: "ccx", to: "openmc", quantity: s("şekil değişimi"), cadence: s("başta bir kez"), proven: null },
    { id: "e1", from: "openmc", to: "pk", quantity: s("kinetik sayıları"), cadence: s("başta bir kez") },
    { id: "e2", from: "pk", to: "meshfem", quantity: s("güç"), cadence: s("her adım") },
    { id: "e3", from: "meshfem", to: "pk", quantity: s("sıcaklık"), cadence: s("adım boyunca sabit") },
  ],
};

function Zincir4() {
  const { rows, strip, mark } = useChain(FOUR, "links");
  return (
    <Card rigour="publication" note="Dört çözücü birlikte çalışıyor. Şema aralarında neyin geçtiğini gösterir; satırlar aynı çözücülerdir.">
      {strip}
      <RowList ctl={rows} label="Model">
        <RowItem id="c" className={mark("c")} name="Gerilme" summary={<>CalculiX · <b>elle yazılmış vaka</b> · Kılıf</>} trailing={<Pill plain>dakikalar</Pill>} hint>
          {said("CalculiX elle hazırlanmış bir vaka dosyasıyla çalışır.")}
        </RowItem>
        <RowItem id="n" className={mark("n")} name="Nötron taşınımı" summary={<>OpenMC · <b>kayıtlı tablodan okunuyor</b>, program başlatılmıyor</>} trailing={<Pill plain>tablo</Pill>} hint>
          {said("OpenMC'nin kayıtlı sonuçları okunur.")}
        </RowItem>
        <RowItem id="pk" className={mark("pk")} name="Gücün zamanla değişimi" summary={<>Nokta kinetiği · <b>neutronics.point_kinetics</b> · Yakıt</>} trailing={<Pill plain>anında</Pill>} hint>
          {said("Yerleşik nokta kinetiği.")}
        </RowItem>
        <RowItem id="heat" className={mark("heat")} name="Isı, üç boyutlu ağda" summary="meshfem · geometriden kurulan ağ · Yakıt" trailing={<Pill plain>dakikalar</Pill>} hint>
          {said("meshfem.")}
        </RowItem>
        <RowItem id="links" name="Aralarında geçenler" summary="4 bağ · biri çekirdeğin kendi çalışmalarıyla kanıtlanmamış" hint>
          <LinkList
            links={[
              { id: "l0", quantity: s("Şekil değişimi"), from: s("CalculiX"), to: s("OpenMC"), where: s("Kılıf"), cadence: s("başta bir kez"), proven: null },
              ...KRUSTY_LINKS,
            ]}
            unprovenNote={s("Dosyada yazılı; çözülüyor, çekirdeğin kendi çalışmalarıyla kanıtlanmamış.")}
          />
        </RowItem>
      </RowList>
      <Verdict verdict={{ text: s("Bu makinede koşmaz."), reasons: [s("CalculiX ve meshfem ayrı programlar olarak başlatılmalı; güvenlik ayarı buna izin vermiyor.")], switch: { method: "service.set_settings", params: { fence: "native" } } }} onSwitch={() => undefined} />
      <ModelAdd phenomena={PHENOMENA} solvers={[]} onAdd={() => undefined} tight />
    </Card>
  );
}

const FIVE: Chain = {
  nodes: [
    ...FOUR.nodes,
    { id: "ctl", name: s("Denetleyici"), plain: s("Çubuk konumu"), where: s("yerleşik · her adım"), runs_here: true, parts: ["Çubuk"], row: "ctl" },
  ],
  edges: [...FOUR.edges, { id: "e4", from: "meshfem", to: "ctl", quantity: s("sıcaklık"), cadence: s("her adım") }, { id: "e5", from: "ctl", to: "pk", quantity: s("tepkime"), cadence: s("her adım") }],
};

function Zincir5() {
  const { rows, strip, mark } = useChain(FIVE);
  return (
    <Card rigour="publication" note="Beş çözücü: şema ikinci satıra iner.">
      {strip}
      <RowList ctl={rows} label="Model">
        {FIVE.nodes.map((n) => (
          <RowItem key={n.id} id={n.row ?? n.id} className={mark(n.row ?? n.id)} name={n.plain.text} summary={n.name.text} hint>
            {said(n.where.text)}
          </RowItem>
        ))}
      </RowList>
      <ModelAdd phenomena={PHENOMENA} solvers={SOLVERS} onAdd={() => undefined} tight />
    </Card>
  );
}

const CELLS = ["Hücre A", "Bariyer AB", "Hücre B", "Bariyer BC", "Hücre C"];

function Uzman() {
  const rows = useOneOpen({ initial: "react" });
  const [on, setOn] = useState(["Hücre A", "Hücre B", "Hücre C"]);
  const [lead, setLead] = useState<Field[]>([
    fld("Ea", "Aktivasyon enerjisi Ea", "number_unit", { value: 125, unit: "kJ/mol" }, { unit: "kJ/mol", units: ["kJ/mol"] }),
    fld("dH", "Tepkime ısısı ΔH", "number_unit", { value: 180, unit: "kJ/mol" }, { unit: "kJ/mol", units: ["kJ/mol"] }),
    fld("A", "Ön çarpan A", "number_unit", { value: 2.5e12, unit: "1/s" }, { unit: "1/s", units: ["1/s"] }),
  ]);
  const others = [fld("order", "Tepkime derecesi", "number", 1, { assumed: true, from: "catalogue" }), fld("y0", "Başta tepkimeye girebilecek kesir", "number", 1, { assumed: true, from: "default" })];
  return (
    <Card note="Üç olay birlikte çalışıyor. Cevabı belirleyen başta gelen girdiler gizlenmez, satırın içinde açık durur.">
      <RowList ctl={rows} label="Model">
        <RowItem id="heat" name="Isı dengesi" summary={<>Parça başına tek sıcaklık, 4 temas · <b>heat.lumped</b> · 5 parça</>} trailing={<Pill plain>anında</Pill>} hint>
          <HeatBody />
        </RowItem>
        <RowItem id="react" name="Ekzotermik ayrışma tepkimesi" summary={<>Arrhenius · <b>combustion.arrhenius</b> · Hücre A, B, C</>} hint="Arrhenius küresel hız · Enter ile kapat">
          <PartsPick parts={CELLS} on={on} onChange={setOn} label="Hangi parçalarda oluyor" />
          <LeadInputs
            lead={lead}
            others={others}
            more={7}
            note={s("Darbe bittikten sonra hücrenin kendi kendine ısıl kaçağa gidip gitmeyeceğini bu üç sayı belirler.")}
            onCommit={(f, v) => setLead((fs) => fs.map((x) => (x.id === f.id ? { ...x, value: v } : x)))}
          />
        </RowItem>
        <RowItem id="trip" name="Koruma kesicisi" summary={<>Hücre B <b>147 °C (420 K)</b> aştığı anı kaydeder</>} trailing={<Pill plain>anında</Pill>} hint>
          {said("Eşik aşıldığında an kaydedilir.")}
        </RowItem>
      </RowList>
      <ModelAdd phenomena={PHENOMENA} solvers={SOLVERS} onAdd={() => undefined} tight />
    </Card>
  );
}
