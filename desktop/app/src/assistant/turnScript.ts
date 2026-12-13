/**
 * Dev only (?assistant-turn=storyB, loaded lazily by the dock in a development build): story B played as
 * one assistant turn through ./turn, exactly the calls the model loop will make later, with the words
 * of the approved mockup. Everything the words say is written `stated`; the start temperature nobody said
 * is `proposed`; what the words do not say (sizes, the cells' material, the loss coefficient) is asked,
 * never made up; each part leans on the one before (`place`, no coordinates). The study's title and the
 * goal's question are the person's: the turn does not write them. Live service only.
 */
import { api } from "../api";
import { thought } from "../screens/thought/client";
import { turn, type AskItem } from "./turn";

const DIRECTION =
  "Yan yana üç lityum hücre, aralarında ince PTFE bariyer. Ortadaki bir dakika sonra iki dakika boyunca 500 W ısınıyor; hücreler 25 °C havaya ısı kaybediyor. Ortadaki yarım saatte 150 °C'yi geçer mi?";
const CELLS = ["Hücre A", "Hücre B", "Hücre C"];
const BARRIERS = ["Bariyer AB", "Bariyer BC"];
const ORDER = ["Hücre A", "Bariyer AB", "Hücre B", "Bariyer BC", "Hücre C"];

let played = false;

export async function playStoryB(): Promise<boolean> {
  if (played || api.transport.kind === "mock") return false;
  played = true;
  // the new study's first part ("Box 1", the card's first moment) is made as the card arrives: wait for it
  let first: string[] = [];
  for (let i = 0; i < 12 && !first.length; i++) {
    const c = await thought.card("system").catch(() => null);
    first = (c?.card.rows ?? []).filter((r) => r.kind === "part").map((r) => r.id.replace(/^part:/, ""));
    if (!first.length) await new Promise((r) => setTimeout(r, 250));
  }
  if (!(await turn.begin(DIRECTION, "turn 1"))) return false;
  // the empty first part is not what the words describe: the turn removes it (Undo brings it back)
  for (const name of first) await turn.edit({ card: "system", method: "part.remove", params: { part: name } });
  let previous: string | null = null;
  for (const name of ORDER) {
    const cell = name.startsWith("Hücre");
    await turn.edit({
      card: "system",
      method: "part.add",
      params: { shape: "box", name, ...(previous ? { place: { against: previous, face: "x+" } } : {}) },
      source: "stated",
      phrase: name === "Hücre A" ? { words: "«üç lityum hücre» · «yan yana»", to: "Sistem · Hücre A, B, C, yüz yüze" } : name === "Bariyer AB" ? { words: "«aralarında … bariyer»", to: "Sistem · Bariyer AB, BC" } : undefined,
    });
    if (cell)
      await turn.edit({ card: "system", method: "part.edit", params: { part: name, changes: { temperature: { value: 20, unit: "C" } } }, source: "proposed" });
    previous = name;
  }
  turn.note({ words: "«lityum» (saf metal)", to: "yazılmadı · sorulacak", kind: "refused" });
  await turn.edit({
    card: "system",
    method: "part.material",
    params: { parts: BARRIERS, choice: { source: "library", name: "PTFE (Teflon)" } },
    source: "stated",
    phrase: { words: "«PTFE bariyer»", to: "Sistem · Bariyer AB, BC · PTFE (Teflon)" },
  });
  const heat = await turn.edit({ card: "effects", method: "effect.add", params: { kind: "heating", parts: ["Hücre B"] }, source: "stated" });
  const e1 = heat?.card.open?.row?.replace(/^effect:/, "") ?? null;
  if (e1)
    await turn.edit({
      card: "effects",
      method: "effect.set",
      params: { effect: e1, amounts: { power: { value: 500, unit: "W" } }, time: { shape: "pulse", start: { value: 60, unit: "s" }, lasts: { value: 120, unit: "s" } } },
      source: "stated",
      phrase: { words: "«bir dakika sonra iki dakika … 500 W»", to: "Etkiler · Darbe, 60–180 s" },
    });
  const loss = await turn.edit({ card: "effects", method: "effect.add", params: { kind: "heat_loss", parts: CELLS }, source: "stated" });
  const e2 = loss?.card.open?.row?.replace(/^effect:/, "") ?? null;
  if (e2)
    await turn.edit({
      card: "effects",
      method: "effect.set",
      params: { effect: e2, amounts: { surroundings: { value: 25, unit: "C" } } },
      source: "stated",
      phrase: { words: "«25 °C havaya»", to: "Etkiler · Çevreye ısı kaybı" },
    });
  const goal = await turn.edit({ card: "question", method: "goal.add", params: { quantity: "temperature" }, source: "stated" });
  const g = goal?.card.open?.row?.replace(/^goal:/, "") ?? null;
  if (g)
    await turn.edit({
      card: "question",
      method: "goal.set",
      params: { goal: g, where: ["Hücre B"], limit: { sense: "not_above", value: 150, unit: "C" } },
      source: "stated",
      phrase: { words: "«ortadaki … 150 °C'yi geçer mi»", to: "Soru · Hücre B, sınır 150 °C" },
    });
  await turn.edit({ card: "question", method: "study.set_kind", params: { duration: { value: 30, unit: "min" } }, source: "stated", phrase: { words: "«yarım saatte»", to: "Soru · 30 dk" } });
  turn.note({ words: "(sözünde geçmedi)", to: "başlangıç 20 °C önerildi", kind: "proposed" });
  const ask: AskItem[] = [
    { fields: CELLS.map((p) => `part:${p}/size`), prompt: "Hücrelerin ölçüsü (üçü aynı)" },
    { fields: BARRIERS.map((p) => `part:${p}/size.x`), prompt: "Bariyerin kalınlığı" },
    { fields: CELLS.map((p) => `part:${p}/material`), prompt: "Hücrenin maddesi" },
  ];
  // the loss coefficient is not said either: asked, never made up
  if (e2) ask.push({ fields: [`effect:${e2}/h`], prompt: "Havaya ısı taşınım katsayısı" });
  await turn.ask(ask);
  await turn.end();
  return true;
}
