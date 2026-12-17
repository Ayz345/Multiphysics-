/**
 * The level list of an open phenomenon (model2.html ?seviye): built-in methods and solver levels in
 * one list, MethodList's look. Each level: its plain line, what it shows and does not with the real
 * name, tier · cost at the right. The chosen one bright; one not offered for these parts faded with
 * the service's reason as its second line; one whose only obstacle is the app's own safety setting
 * says so with "Turn on", which calls the `switch` the service returned (`onSwitch`).
 *
 * A radio group: one Tab stop, the arrows move and choose among the levels that can be chosen
 * (a faded one is read, never chosen), Home / End go to the ends. The "Turn on" link is a Tab stop
 * of its own after the group.
 */
import { useId, useRef, type KeyboardEvent } from "react";
import { useSettings } from "../../../../app/settings";
import { InfoLink, useFieldLabel } from "../../../../ui/thought";
import type { Level, Switch } from "./types";
import "./model.css";

export interface LevelListProps {
  levels: Level[];
  /** a level chosen (phenomenon.set {row, level}) */
  onChoose(level: Level): void;
  /** lift the app's own safety setting the service named (then the card is read again) */
  onSwitch?(sw: Switch, level: Level): void;
  /** an accessible name outside a Field */
  label?: string;
}

export function LevelList({ levels, onChoose, onSwitch, label }: LevelListProps) {
  const { t, tx } = useSettings();
  const fieldLabel = useFieldLabel();
  const base = useId();
  const ref = useRef<HTMLDivElement>(null);
  const can = (l: Level) => l.available !== false;
  const choosable = levels.filter(can);
  const chosen = levels.find((l) => l.chosen && can(l)) ?? null;
  const stop = chosen ?? choosable[0] ?? null;

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    if (!(e.target as HTMLElement).matches("[role=radio]")) return;
    const i = Math.max(0, choosable.findIndex((l) => l.id === (e.target as HTMLElement).dataset.level));
    const n = choosable.length;
    const j = e.key === "ArrowDown" || e.key === "ArrowRight" ? (i + 1) % n : e.key === "ArrowUp" || e.key === "ArrowLeft" ? (i - 1 + n) % n : e.key === "Home" ? 0 : e.key === "End" ? n - 1 : null;
    if (j === null || !n) return;
    e.preventDefault();
    const to = choosable[j];
    if (!to.chosen) onChoose(to);
    ref.current?.querySelector<HTMLElement>(`[data-level="${CSS.escape(to.id)}"]`)?.focus();
  };

  return (
    <div
      ref={ref}
      className="tc-m-levels"
      role="radiogroup"
      aria-label={label ?? (fieldLabel ? undefined : t("thought.model.levels"))}
      aria-labelledby={label ? undefined : (fieldLabel ?? undefined)}
      onKeyDown={onKeyDown}
    >
      {levels.map((l, k) => {
        const ok = can(l);
        const on = ok && l.chosen;
        const fenced = ok && !l.runs_here && !!l.switch;
        const blocked = ok && !l.runs_here && !l.switch && (!!l.runs_here_why || !!l.blocked_here?.length);
        const id = `${base}-${k}`;
        return (
          <div key={l.id} className={`tc-m-level ${on ? "is-on" : ""} ${ok ? "" : "is-off"}`}>
            <button
              type="button"
              role="radio"
              data-level={l.id}
              aria-checked={on}
              aria-disabled={ok ? undefined : true}
              aria-labelledby={`${id}-t`}
              aria-describedby={`${id}-d${fenced || blocked ? ` ${id}-s` : ""}`}
              tabIndex={ok && l.id === stop?.id ? 0 : -1}
              className="tc-m-level-hit"
              onClick={() => {
                if (ok && !l.chosen) onChoose(l);
              }}
            />
            <span className="tc-m-level-text">
              <strong id={`${id}-t`}>{tx(l.plain)}</strong>
              <small id={`${id}-d`}>
                {ok ? tx(l.help) : tx(l.why_not ?? l.help)}
                {l.real ? <> ({l.real})</> : null}
              </small>
              {fenced ? (
                <small id={`${id}-s`} className="tc-m-level-state">
                  {l.runs_here_why ? tx(l.runs_here_why) : t("thought.model.level.fenced")} ·{" "}
                  <InfoLink onClick={() => l.switch && onSwitch?.(l.switch, l)}>{l.switch?.label ? tx(l.switch.label) : t("thought.model.level.turn_on")}</InfoLink>
                </small>
              ) : blocked ? (
                <small id={`${id}-s`} className="tc-m-level-state">
                  {l.runs_here_why ? tx(l.runs_here_why) : (l.blocked_here ?? []).map((b) => tx(b)).join(" ")}
                </small>
              ) : null}
            </span>
            {l.tier || l.cost ? <span className="tc-m-level-meta">{[l.tier, l.cost].filter(Boolean).map((x) => tx(x)).join(" · ")}</span> : null}
          </div>
        );
      })}
    </div>
  );
}
