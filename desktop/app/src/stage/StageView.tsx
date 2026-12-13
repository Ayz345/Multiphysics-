import { useEffect, useRef } from "react";
import { stage } from "./Stage";
import { useSettings } from "../app/settings";

/** Mounts the single stage behind everything, with its scale bar and value legend. */
export function StageView() {
  const host = useRef<HTMLDivElement>(null);
  const scale = useRef<HTMLDivElement>(null);
  const legend = useRef<HTMLDivElement>(null);
  const { reduceMotion, t } = useSettings();

  useEffect(() => {
    if (!host.current) return;
    stage.mount(host.current);
    return () => stage.unmount();
  }, []);

  useEffect(() => {
    stage.reduceMotion = reduceMotion;
  }, [reduceMotion]);

  useEffect(() => {
    stage.setScaleElement(scale.current);
    stage.setLegendElement(legend.current);
    return () => {
      stage.setScaleElement(null);
      stage.setLegendElement(null);
    };
  }, []);

  return (
    <>
      {/* the film grain sits under the stage's canvas and never takes the pointer */}
      <div className="stage-grain" aria-hidden="true" />
      <div ref={host} className="stage" aria-hidden="true" title={t("stage.reset")} />
      <div ref={scale} className="scale-bar" aria-hidden="true">
        <div className="scale-bar-line" data-bar />
        <span className="scale-bar-label num" data-label />
      </div>
      {/* the scale plaque: the same lines as Home's plaque, written by the stage */}
      <div ref={legend} className="stage-legend glass glass-plaque" aria-label={t("chart.legend")}>
        <span className="scale-lines">
          <span className="scale-lines-q" data-title />
          <span className="scale-lines-row num">
            <span data-min />
            <span className="scale-lines-bar" data-ramp />
            <span>
              <span data-max />
              <span className="scale-lines-unit stage-legend-unit" data-unit />
            </span>
          </span>
        </span>
        <div className="stage-legend-extra" data-extra />
      </div>
    </>
  );
}

export function useStage() {
  return stage;
}
