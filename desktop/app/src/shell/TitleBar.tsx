import { useEffect, useState } from "react";
import { useSettings } from "../app/settings";
import { useShell } from "../app/shell";
import { SettingsPopover } from "./SettingsPopover";
import { MachinePill } from "./MachinePill";

const inTauri = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

async function currentWindow() {
  const m = await import("@tauri-apps/api/window");
  return m.getCurrentWindow();
}

/** Custom dark title bar: drag region, settings, window controls drawn to fit the glass. */
export function TitleBar() {
  const { t } = useSettings();
  const shell = useShell();
  const [maximized, setMaximized] = useState(false);

  useEffect(() => {
    if (!inTauri) return;
    let off: (() => void) | undefined;
    void currentWindow().then(async (w) => {
      setMaximized(await w.isMaximized());
      off = await w.onResized(async () => setMaximized(await w.isMaximized()));
    });
    return () => off?.();
  }, []);

  const act = (fn: "minimize" | "toggleMaximize" | "close") => () => {
    if (!inTauri) return;
    void currentWindow().then((w) => w[fn]());
  };

  return (
    <header className="titlebar" data-tauri-drag-region>
      <div className="titlebar-brand" data-tauri-drag-region>
        {/* a 16 px ring with a dot inside */}
        <span className="brand-mark" aria-hidden="true" data-tauri-drag-region />
        <span data-tauri-drag-region>{t("app.name")}</span>
      </div>
      <div className="titlebar-spacer" data-tauri-drag-region />
      <div className="titlebar-actions">
        <MachinePill />
        <button
          type="button"
          className={`tb-btn ${shell.settingsOpen ? "is-on" : ""}`}
          aria-label={t("titlebar.settings")}
          aria-expanded={shell.settingsOpen}
          title={t("titlebar.settings")}
          onClick={() => shell.setSettingsOpen(!shell.settingsOpen)}
        >
          <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.1" aria-hidden="true">
            <path d="M2 4 H12 M2 10 H12" strokeLinecap="round" />
            <circle cx="5" cy="4" r="1.6" fill="var(--void)" />
            <circle cx="9.2" cy="10" r="1.6" fill="var(--void)" />
          </svg>
        </button>
        <span className="tb-sep" aria-hidden="true" />
        <button type="button" className="tb-btn tb-win" aria-label={t("titlebar.minimize")} title={t("titlebar.minimize")} onClick={act("minimize")}>
          <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
            <path d="M1 5.5 H9" stroke="currentColor" strokeWidth="1" />
          </svg>
        </button>
        <button type="button" className="tb-btn tb-win" aria-label={t("titlebar.maximize")} title={t("titlebar.maximize")} onClick={act("toggleMaximize")}>
          {maximized ? (
            <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1" aria-hidden="true">
              <rect x="1.5" y="3" width="5.5" height="5.5" rx="1.2" />
              <path d="M3.5 1.5 H7.3 A1.2 1.2 0 0 1 8.5 2.7 V6.5" />
            </svg>
          ) : (
            <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1" aria-hidden="true">
              <rect x="1.5" y="1.5" width="7" height="7" rx="1.6" />
            </svg>
          )}
        </button>
        <button type="button" className="tb-btn tb-win tb-close" aria-label={t("titlebar.close")} title={t("titlebar.close")} onClick={act("close")}>
          <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
            <path d="M1.5 1.5 L8.5 8.5 M8.5 1.5 L1.5 8.5" stroke="currentColor" strokeWidth="1" />
          </svg>
        </button>
      </div>
      <SettingsPopover />
    </header>
  );
}
