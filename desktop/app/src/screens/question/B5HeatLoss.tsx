/**
 * B5.heat_loss "Does it lose heat to its surroundings?" (service d3f55d0), right
 * after the loads. Two rows: insulated (the default, as before: Enter takes it)
 * or surroundings the person describes, which opens two numbers in the row's
 * place: the surroundings' temperature (°C or K) and how strongly the part
 * exchanges heat with them (a film coefficient, W/m²K, with the catalogue's hint).
 * There is no "still air" choice; the card says why, quietly, under the number.
 */
import { useState } from "react";
import type { Card, Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { CardHeader, NumberUnitInput, OptionList, OptionRow } from "../../components";
import { parseNumberWithUnit } from "../../system/units";
import { focusCard, headingId, useFace, useFly } from "./face";

interface Field {
  id: string;
  label: Txt;
  units: string[];
  default: { value: number; unit: string } | null;
  hint?: Txt | null;
}
interface Option {
  id: string;
  label: Txt;
  help?: Txt | null;
  fields?: Field[];
}
type Value = { choice?: string; surroundings?: { value: number; unit: string }; h?: { value: number; unit: string } };

const T_UNITS = ["°C", "K"] as const;
const H_UNIT = "W/m²K";

export function B5HeatLossFace({ card }: { card: Card }) {
  const flow = useFlow();
  const fly = useFly();
  const { t, tx } = useSettings();
  const options = (Array.isArray(card.options) ? card.options : []) as Option[];
  const own = options.find((o) => o.id === "own");
  const fSur = own?.fields?.find((f) => f.id === "surroundings") ?? null;
  const fH = own?.fields?.find((f) => f.id === "h") ?? null;
  const was = (card.answered ? card.value : null) as Value | null;
  const dflt = (card.default as Value | null)?.choice ?? "insulated";
  const [choice, setChoice] = useState<string>(was?.choice ?? dflt);
  // the surroundings in the unit it was given (the service keeps K; °C reads as a person writes it)
  const [tText, setTText] = useState(() => {
    if (was?.surroundings) return was.surroundings.unit === "K" ? `${round(was.surroundings.value - 273.15)}` : `${was.surroundings.value}`;
    return fSur?.default ? String(fSur.default.value) : "20";
  });
  const [tUnit, setTUnit] = useState<string>(() => (fSur?.default?.unit === "K" ? "K" : "°C"));
  const [hText, setHText] = useState(() => (was?.h ? String(was.h.value) : fH?.default ? String(fH.default.value) : ""));
  const [refusal, setRefusal] = useState<string | null>(null);

  const pick = (id: string) => {
    setChoice(id);
    setRefusal(null);
    if (id !== "own") focusCard();
  };

  const submit = async () => {
    const o = options.find((x) => x.id === choice);
    if (choice !== "own") {
      fly(o ? tx(o.label) : choice);
      const r = await flow.answer(card.id, { choice: "insulated" } as never);
      setRefusal(r ? tx(r) : null);
      return;
    }
    const t = parseNumberWithUnit(tText, [...T_UNITS]);
    const h = parseNumberWithUnit(hText, [H_UNIT]);
    const unit = t.unit ?? tUnit;
    fly(o ? tx(o.label) : choice);
    const r = await flow.answer(card.id, {
      choice: "own",
      surroundings: { value: t.value, unit: unit === "K" ? "K" : "C" },
      h: { value: h.value, unit: "W/m2/K" },
    } as never);
    setRefusal(r ? tx(r) : null);
  };

  useFace({
    onContinue: () => void submit(),
    hints: ["choose", "back"],
    onDigit: (n) => {
      const o = options[n - 1];
      if (o) pick(o.id);
    },
  });

  return (
    <div className="q-b5h">
      <CardHeader id={headingId(card.id)} prompt={tx(card.prompt)} why={tx(card.why)} size="s" />
      <OptionList label={tx(card.prompt)}>
        {options.map((o, i) => (
          <OptionRow key={o.id} index={i + 1} label={tx(o.label)} hint={o.help ? tx(o.help) : undefined} selected={choice === o.id} onSelect={() => pick(o.id)} />
        ))}
      </OptionList>
      {choice === "own" ? (
        <div className="q-b5h-fields">
          {fSur ? (
            <NumberUnitInput
              id="q-b5h-surroundings"
              label={t("question.b5h.surroundings")}
              text={tText}
              unit={tUnit}
              units={T_UNITS}
              autoFocus
              onText={(s, p) => {
                setTText(s);
                if (p.unit) setTUnit(p.unit);
              }}
            />
          ) : null}
          {fH ? (
            <NumberUnitInput id="q-b5h-h" label={t("question.b5h.h")} text={hText} unit={H_UNIT} units={[H_UNIT]} hint={fH.hint ? tx(fH.hint) : null} onText={(s) => setHText(s)} />
          ) : null}
          {(card as { no_still_air?: Txt }).no_still_air ? <p className="q-b5h-note">{tx((card as { no_still_air?: Txt }).no_still_air!)}</p> : null}
        </div>
      ) : null}
      {refusal ? (
        <p className="refusal" role="alert">
          {refusal}
        </p>
      ) : null}
    </div>
  );
}

const round = (x: number) => Math.round(x * 100) / 100;
