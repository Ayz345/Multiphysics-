import { MotionConfig } from "motion/react";
import { lazy, Suspense } from "react";
import { FlowProvider } from "./app/flow";
import { SettingsProvider, useSettings } from "./app/settings";
import { ShellProvider } from "./app/shell";
import { Gallery } from "./gallery/Gallery";
import { ShotDriver } from "./app/shot";
import { Shell } from "./shell/Shell";
import { StageView } from "./stage/StageView";

const gallery = typeof location !== "undefined" && new URLSearchParams(location.search).has("gallery");
// dev only: the thought-card mockup states (?thought-demo=<state>); a build drops the page and its chunk
const thoughtDemo = import.meta.env.DEV && typeof location !== "undefined" && new URLSearchParams(location.search).has("thought-demo");
const ThoughtDemo = import.meta.env.DEV ? lazy(() => import("./gallery/thought/ThoughtDemo")) : null;
// dev only: Card 4 (Model) building blocks in the four model2 mockup states (?model-demo=<state>)
const modelDemo = import.meta.env.DEV && typeof location !== "undefined" && new URLSearchParams(location.search).has("model-demo");
const ModelDemo = import.meta.env.DEV ? lazy(() => import("./screens/thought/cards/model/ModelDemo")) : null;
// dev only: the assistant's seven mockup states (?assistant-demo=<state>); a build drops the page and its chunk
const assistantDemo = import.meta.env.DEV && typeof location !== "undefined" && new URLSearchParams(location.search).has("assistant-demo");
const AssistantDemo = import.meta.env.DEV ? lazy(() => import("./assistant/demo/AssistantDemo")) : null;

export function App() {
  return (
    <SettingsProvider>
      <Motion>
        <FlowProvider>
          <ShellProvider>
            <StageView />
            {thoughtDemo && ThoughtDemo ? (
              <Suspense fallback={null}>
                <ThoughtDemo />
              </Suspense>
            ) : assistantDemo && AssistantDemo ? (
              <Suspense fallback={null}>
                <AssistantDemo />
              </Suspense>
            ) : modelDemo && ModelDemo ? (
              <Suspense fallback={null}>
                <ModelDemo />
              </Suspense>
            ) : gallery ? (
              <Gallery />
            ) : (
              <Shell />
            )}
            <ShotDriver />
          </ShellProvider>
        </FlowProvider>
      </Motion>
    </SettingsProvider>
  );
}

function Motion({ children }: { children: React.ReactNode }) {
  const { reduceMotion } = useSettings();
  // "user" would follow the OS; the app has its own switch, so we pass it explicitly.
  return <MotionConfig reducedMotion={reduceMotion ? "always" : "never"}>{children}</MotionConfig>;
}
