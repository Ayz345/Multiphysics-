import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef } from "react";
import { useSettings } from "../app/settings";
import { useShell } from "../app/shell";
import { Switch } from "../components";
import { useMotionPresets } from "../design/motion";
import { AssistantSettingsLine } from "../assistant";

export function SettingsPopover() {
  const s = useSettings();
  const shell = useShell();
  const m = useMotionPresets();
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!shell.settingsOpen) {
      // keep Enter meaning "continue" after the popover closes
      const a = document.activeElement as HTMLElement | null;
      if (a?.closest(".titlebar")) a.blur();
      return;
    }
    ref.current?.querySelector<HTMLElement>("button")?.focus();
    const onDown = (e: PointerEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node) && !(e.target as HTMLElement).closest(".tb-btn")) shell.setSettingsOpen(false);
    };
    window.addEventListener("pointerdown", onDown);
    return () => window.removeEventListener("pointerdown", onDown);
  }, [shell.settingsOpen]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <AnimatePresence>
      {shell.settingsOpen ? (
        <motion.div
          ref={ref}
          className="glass popover settings"
          role="dialog"
          aria-label={s.t("settings.title")}
          {...m.pop}
        >
          <div className="settings-group">
            <span className="settings-label" id="lang-label">
              {s.t("settings.language")}
            </span>
            <div className="segmented" role="radiogroup" aria-labelledby="lang-label">
              {(["en", "tr"] as const).map((l) => (
                <button key={l} type="button" role="radio" aria-checked={s.locale === l} className={`seg ${s.locale === l ? "is-on" : ""}`} onClick={() => s.set({ locale: l })}>
                  {l === "en" ? "English" : "Türkçe"}
                </button>
              ))}
            </div>
          </div>
          <Switch id="reduce-motion" checked={s.reduceMotion} onChange={(v) => s.set({ reduceMotion: v })} label={s.t("settings.motion")} hint={s.t("settings.motion.hint")} />
          {/* inside a study: the assistant's model path, without knowing Ctrl+K */}
          <AssistantSettingsLine onDone={() => shell.setSettingsOpen(false)} />
        </motion.div>
      ) : null}
    </AnimatePresence>
  );
}
