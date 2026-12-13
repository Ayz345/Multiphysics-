/**
 * "New substance": a small side card beside the recipe (a second glass layer,
 * never inside the first). Name, formula, density, phase; the isotopes are
 * natural until one click opens them ("El-A = percent", one per line).
 * matter.new_substance adds it to the study's own substances; the recipe then
 * takes it as a row. A refusal is shown under the field it is about.
 */
import { motion } from "motion/react";
import { useRef, useState, type KeyboardEvent } from "react";
import { api, Refused, type Flow, type Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { Button, GlassCard } from "../../components";
import { useMotionPresets } from "../../design/motion";

type Field = "name" | "formula" | "density" | "phase" | "isotopes" | "general";

function fieldOf(text: Txt): Field {
  switch (text.key) {
    case "matter.substance.no_name":
      return "name";
    case "matter.substance.density":
    case "matter.substance.density_zero":
      return "density";
    case "matter.substance.phase":
      return "phase";
    default:
      break;
  }
  // g4molecule's words: an isotope line names its line; anything else is the formula
  if (/^line \d+:/.test(text.text)) return "isotopes";
  return "formula";
}

export function NewSubstance({ onCreated, onClose }: { onCreated(name: string): void; onClose(): void }) {
  const flow = useFlow();
  const { t, tx } = useSettings();
  const m = useMotionPresets();
  const [name, setName] = useState("");
  const [formula, setFormula] = useState("");
  const [density, setDensity] = useState("");
  const [phase, setPhase] = useState<"solid" | "liquid" | "gas">("solid");
  const [iso, setIso] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<{ field: Field; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const isoRef = useRef<HTMLTextAreaElement>(null);

  const create = async () => {
    if (busy) return;
    setBusy(true);
    setRefusal(null);
    const d = Number(density.replace(",", "."));
    try {
      const r = await flow.geometry(() =>
        api.call<{ substance: { name: string }; flow: Flow }>("matter.new_substance", {
          name: name.trim(),
          formula: formula.trim(),
          density: density.trim() && Number.isFinite(d) ? d : density.trim(),
          phase,
          ...(iso && iso.trim() ? { enrichment: iso } : {}),
        }),
      );
      onCreated(r.substance.name);
    } catch (e) {
      if (e instanceof Refused) setRefusal({ field: fieldOf(e.text), text: tx(e.text) });
    } finally {
      setBusy(false);
    }
  };

  // Enter creates, Esc closes: the side card's own keys, before the shell's
  const keys = (e: KeyboardEvent) => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      onClose();
    } else if (e.key === "Enter" && !(e.target instanceof HTMLTextAreaElement) && !(e.target as HTMLElement).closest("button")) {
      e.preventDefault();
      void create();
    }
  };
  const err = (f: Field) => (refusal?.field === f ? refusal.text : null);
  const errLine = (f: Field) =>
    err(f) ? (
      <p className="refusal" role="alert">
        {err(f)}
      </p>
    ) : null;

  return (
    <motion.div
      className="mt-side-wrap"
      initial={m.reduce ? { opacity: 0 } : { opacity: 0, x: -16, scale: 0.98 }}
      animate={{ opacity: 1, x: 0, scale: 1, transition: m.reduce ? m.react : { type: "spring", stiffness: 340, damping: 32 } }}
      exit={m.reduce ? { opacity: 0, transition: m.react } : { opacity: 0, x: -10, transition: { duration: 0.16 } }}
    >
      <GlassCard as="aside" width="auto" className="mt-side" role="dialog" aria-labelledby="mt-side-q" onKeyDown={keys}>
        <span className="mt-scrim" aria-hidden="true" />
        <h2 id="mt-side-q" className="mt-side-q">
          {t("matter.sub.title")}
        </h2>
        <p className="why">{t("matter.sub.why")}</p>
        <div className="mt-side-fields">
          <div className={`field ${err("name") ? "has-error" : ""}`}>
            <label className="mt-label" htmlFor="mt-sub-name">
              {t("matter.sub.name")}
            </label>
            <input id="mt-sub-name" className="text-input" value={name} autoFocus autoComplete="off" spellCheck={false} placeholder={t("matter.sub.name.ph")} onChange={(e) => setName(e.target.value)} />
            {errLine("name")}
          </div>
          <div className={`field ${err("formula") ? "has-error" : ""}`}>
            <label className="mt-label" htmlFor="mt-sub-formula">
              {t("matter.sub.formula")}
            </label>
            <input id="mt-sub-formula" className="text-input num" value={formula} autoComplete="off" spellCheck={false} placeholder="UO2" onChange={(e) => setFormula(e.target.value)} />
            {errLine("formula")}
          </div>
          <div className={`field ${err("density") ? "has-error" : ""}`}>
            <label className="mt-label" htmlFor="mt-sub-density">
              {t("matter.sub.density")}
            </label>
            <div className="nu-box">
              <input id="mt-sub-density" className="nu-input num" inputMode="decimal" value={density} autoComplete="off" placeholder="10.97" onChange={(e) => setDensity(e.target.value)} />
              <span className="nu-unit">g/cm³</span>
            </div>
            {errLine("density")}
          </div>
          <div className="field">
            <span className="mt-label">{t("matter.recipe.phase")}</span>
            <div className="segmented" role="radiogroup" aria-label={t("matter.recipe.phase")}>
              {(["solid", "liquid", "gas"] as const).map((p) => (
                <button key={p} type="button" role="radio" aria-checked={phase === p} className={`seg ${phase === p ? "is-on" : ""}`} onClick={() => setPhase(p)}>
                  {t(`matter.phase.${p}`)}
                </button>
              ))}
            </div>
            {errLine("phase")}
          </div>
          <div className={`field mt-iso ${err("isotopes") ? "has-error" : ""}`}>
            {iso === null ? (
              <button
                type="button"
                className="mt-iso-closed"
                onClick={() => {
                  setIso("");
                  window.setTimeout(() => isoRef.current?.focus(), 30);
                }}
              >
                <span className="mt-label">{t("matter.sub.isotopes")}</span>
                <span className="mt-iso-v">{t("matter.sub.natural")}</span>
                <span className="mt-iso-open">{t("matter.sub.isotopes.open")}</span>
              </button>
            ) : (
              <>
                <label className="mt-label" htmlFor="mt-sub-iso">
                  {t("matter.sub.isotopes")}
                </label>
                <textarea id="mt-sub-iso" ref={isoRef} className="text-input mt-iso-text num" rows={3} value={iso} placeholder={"U-235 = 4.95"} spellCheck={false} onChange={(e) => setIso(e.target.value)} />
                <p className="nu-hint">{t("matter.sub.isotopes.hint")}</p>
                {errLine("isotopes")}
              </>
            )}
          </div>
        </div>
        {errLine("general")}
        <div className="mt-side-actions">
          <Button variant="quiet" onClick={onClose} kbd="Esc">
            {t("matter.sub.cancel")}
          </Button>
          <Button variant="secondary" onClick={() => void create()} busy={busy} kbd="Enter">
            {t("matter.sub.create")}
          </Button>
        </div>
      </GlassCard>
    </motion.div>
  );
}
