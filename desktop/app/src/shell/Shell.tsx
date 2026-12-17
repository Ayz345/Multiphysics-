import { useEffect } from "react";
import { useSettings } from "../app/settings";
import { useShell } from "../app/shell";
import { installSheen } from "./sheen";
import { ScreenHost } from "../screens/ScreenHost";
import { BottomRow } from "./BottomRow";
import { DetailDrawer, DetailHandle } from "./DetailDrawer";
import { FlightOverlay } from "./FlightOverlay";
import { PathRail } from "./PathRail";
import { SentenceBar } from "./SentenceBar";
import { TitleBar } from "./TitleBar";
import { SceneSync } from "../stage/SceneSync";
import { Notice } from "./Notice";
import { TransitionLayer } from "./TransitionLayer";
import { RunDoors } from "../screens/run";
import { AssistantDock } from "../assistant";

/** The persistent skeleton around whatever screen is on stage. */
export function Shell() {
  useKeyboard();
  useOnePrimaryCheck();
  const { reduceMotion } = useSettings();
  const { drawerOpen } = useShell();
  // the pointer's sheen on clickable glass; not with reduced motion
  useEffect(() => (reduceMotion ? undefined : installSheen()), [reduceMotion]);
  return (
    // has-drawer: a wide screen gives the Details drawer its room (it covered "Take it with you")
    <div className={`shell ${drawerOpen ? "has-drawer" : ""}`}>
      {/* DOM order is the Tab order: sentence, the screen, its actions, then the edges and the title bar */}
      <SentenceBar />
      <ScreenHost />
      <TransitionLayer />
      <BottomRow />
      {/* the assistant: lower right on every screen of a study that says where it stands */}
      <AssistantDock />
      <DetailHandle />
      <DetailDrawer />
      <PathRail />
      <TitleBar />
      <FlightOverlay />
      <SceneSync />
      <Notice />
      {/* the run package's doors: C4's Run and This machine, Home's run rows, dev links */}
      <RunDoors />
    </div>
  );
}

function isTyping(el: Element | null): boolean {
  if (!el) return false;
  const h = el as HTMLElement;
  if (h.isContentEditable) return true;
  if (h.tagName === "TEXTAREA" || h.tagName === "SELECT") return true;
  if (h.tagName === "INPUT") {
    const t = (h as HTMLInputElement).type;
    return !["checkbox", "radio", "button", "submit", "range"].includes(t);
  }
  return false;
}

function isControl(el: Element | null): boolean {
  return !!(el as HTMLElement | null)?.closest?.("button, a[href], [role=button], [role=radio], [role=switch], [role=option], [role=tab]");
}

/**
 * Enter accepts the default / continues, digits pick options, Esc goes back
 * (closing an open overlay first). A screen can take a key for itself by
 * calling preventDefault in its own handler.
 */
function useKeyboard() {
  const shell = useShell();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.isComposing) return;
      const target = document.activeElement;
      if (e.key === "Escape") {
        e.preventDefault();
        if (shell.settingsOpen) return shell.setSettingsOpen(false);
        if (shell.drawerOpen) return shell.setDrawerOpen(false);
        if (shell.barOpen) return shell.setBarOpen(false);
        // an open row closes wherever the focus is; Back only with the focus out of a field (S20)
        if (shell.bottomRef.current?.value.onEscape?.()) return;
        if (isTyping(target)) return;
        shell.bottomRef.current?.value.onBack?.();
        return;
      }
      if (shell.drawerOpen || shell.settingsOpen) return;
      if (e.key === "Enter" && !e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey) {
        if (isControl(target) && !isTyping(target)) return; // the focused control handles Enter itself
        const b = shell.bottomRef.current?.value;
        if (!b?.onContinue) return;
        e.preventDefault();
        if (b.showContinue === false || b.canContinue !== false) b.onContinue();
        else b.onBlocked?.();
        return;
      }
      if (/^[1-9]$/.test(e.key) && !e.ctrlKey && !e.altKey && !e.metaKey && !isTyping(target)) {
        const h = shell.digitRef.current?.value;
        if (h) {
          e.preventDefault();
          h(Number(e.key));
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [shell]);
}

/** Dev guard: one primary action per screen. */
function useOnePrimaryCheck() {
  useEffect(() => {
    if (!import.meta.env.DEV) return;
    const id = window.setInterval(() => {
      // only the screen on stage counts (the last main.screen); a leaving screen may still show its button
      const screens = document.querySelectorAll("main.screen");
      const live = screens[screens.length - 1];
      const n = [...document.querySelectorAll(".btn-primary")].filter((b) => (b as HTMLElement).offsetParent !== null && (!b.closest("main.screen") || b.closest("main.screen") === live)).length;
      if (n > 1) console.warn(`[design] ${n} primary buttons on screen; the design allows one.`);
    }, 2000);
    return () => window.clearInterval(id);
  }, []);
}
