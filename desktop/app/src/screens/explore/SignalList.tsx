/**
 * The left list: every output the run carries, quiet until used. Searchable;
 * signals grouped by body, each with its unit and its flags (waiting, held,
 * withheld, invalid - never hidden); then the 1-D profiles, the fields on a
 * mesh (list only) and the events. Up/Down move between rows, Space or Enter
 * picks one, "/" goes to the search.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { useSettings } from "../../app/settings";
import { SearchBox } from "../../components";
import { isPlain, type FieldInfo, type SignalInfo } from "./data";
import { shownUnit } from "./format";
import type { Say } from "./say";

export interface EventRow {
  key: string;
  t: number | null;
  label: string;
}

interface Props {
  signals: SignalInfo[];
  say: Say;
  /** signals that answer a goal: listed with the plain ones */
  goalSignals?: Set<string>;
  profiles: FieldInfo[];
  meshes: FieldInfo[];
  events: EventRow[];
  chosen: Set<string>;
  onToggle(name: string): void;
  onEvent(t: number): void;
}

const bodyOfName = (name: string) => (name.includes("@") ? name.slice(name.lastIndexOf("@") + 1) : null);

export function SignalList({ signals, say, goalSignals, profiles, meshes, events, chosen, onToggle, onEvent }: Props) {
  const { t } = useSettings();
  const [q, setQ] = useState("");
  const [openStates, setOpenStates] = useState<Set<string>>(new Set());
  const list = useRef<HTMLDivElement>(null);
  const search = useRef<HTMLInputElement>(null);

  const match = (s: string) => !q || s.toLowerCase().includes(q.trim().toLowerCase());
  const groups = useMemo(() => {
    const by = new Map<string, { main: SignalInfo[]; states: SignalInfo[] }>();
    for (const s of signals) {
      const body = s.body ?? bodyOfName(s.name) ?? "";
      const g = by.get(body) ?? { main: [], states: [] };
      // the plain outputs first; the rest (solver states, a reduction's parts) folded away
      if (s.recorded === false || (s.kind !== "state" && !s.internal && (isPlain(s) || goalSignals?.has(s.name)))) g.main.push(s);
      else g.states.push(s);
      by.set(body, g);
    }
    return [...by.entries()].sort((a, b) => (a[0] === "" ? 1 : b[0] === "" ? -1 : 0));
  }, [signals, goalSignals]);

  const textOf = (s: SignalInfo) => say.short(s);
  const unitText = (s: SignalInfo) => {
    const u = say.unit(s);
    return u === "" ? t("explore.unit.dimensionless") : shownUnit(u, t("explore.unit.none"));
  };
  const hay = (s: SignalInfo) => `${say.words(s)} ${s.name} ${unitText(s)} ${s.body ?? ""}`;

  // "/" focuses the search (not while typing elsewhere)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const a = document.activeElement as HTMLElement | null;
      if (e.key === "/" && !(a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA"))) {
        e.preventDefault();
        search.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const rows = [...(list.current?.querySelectorAll<HTMLElement>(".ex-row, .ex-more") ?? [])];
    if (!rows.length) return;
    e.preventDefault();
    const i = rows.indexOf(document.activeElement as HTMLElement);
    const next = e.key === "ArrowDown" ? (i < 0 ? 0 : Math.min(rows.length - 1, i + 1)) : i <= 0 ? -1 : i - 1;
    if (next < 0) search.current?.focus();
    else {
      rows[next].focus();
      rows[next].scrollIntoView({ block: "nearest" });
    }
  };

  const row = (s: SignalInfo) => {
    const on = chosen.has(s.name);
    const withheld = s.recorded === false;
    return (
      <li key={s.name}>
        <button
          type="button"
          className={`ex-row ${on ? "is-on" : ""} ${withheld ? "is-withheld" : ""}`}
          aria-pressed={on}
          data-signal={s.name}
          onClick={() => onToggle(s.name)}
          title={say.words(s)}
        >
          <span className="ex-row-tick" aria-hidden="true" />
          <span className="ex-row-label">{textOf(s)}</span>
          <span className="ex-row-unit num">{withheld ? "" : unitText(s)}</span>
          <span className="ex-row-flags">
            {s.waiting ? <span className="ex-flag">{t("explore.flag.waiting_n", { n: s.waiting })}</span> : null}
            {s.held_from_s !== null && s.held_from_s !== undefined ? <span className="ex-flag">{t("explore.flag.held_at", { t: say.tf.full(s.held_from_s) })}</span> : null}
            {withheld || s.withheld ? <span className="ex-flag ex-flag-warn">{t("explore.flag.withheld")}</span> : null}
            {s.invalid ? <span className="ex-flag ex-flag-bad">{t("explore.flag.invalid")}</span> : null}
          </span>
        </button>
      </li>
    );
  };

  const shownGroups = groups
    .map(([body, g]) => ({ body, main: g.main.filter((s) => match(hay(s))), states: g.states.filter((s) => match(hay(s))) }))
    .filter((g) => g.main.length || g.states.length);
  const shownProfiles = profiles.filter((f) => match(`${say.quantity(f.quantity)} ${f.body ?? ""} ${f.quantity}`));
  const shownMeshes = meshes.filter((f) => match(`${say.quantity(f.quantity)} ${f.body ?? ""} ${f.quantity}`));
  const shownEvents = events.filter((e) => match(e.label));
  const nothing = !shownGroups.length && !shownProfiles.length && !shownMeshes.length && !shownEvents.length;

  return (
    <div className="ex-list" onKeyDown={onKey}>
      <SearchBox ref={search} value={q} onValue={setQ} label={t("explore.search")} placeholder={t("explore.search")} />
      <div className="ex-list-scroll" ref={list}>
        {nothing ? <p className="ex-quiet">{t("explore.search.none")}</p> : null}
        {shownGroups.map((g) => {
          const open = openStates.has(g.body) || !!q;
          return (
            <section key={g.body || "_"} className="ex-group">
              <h3 className="ex-group-title">{g.body || t("explore.group.system")}</h3>
              <ul className="ex-rows">{g.main.map(row)}</ul>
              {g.states.length ? (
                <>
                  <button
                    type="button"
                    className="ex-more"
                    aria-expanded={open}
                    onClick={() =>
                      setOpenStates((p) => {
                        const n = new Set(p);
                        if (n.has(g.body)) n.delete(g.body);
                        else n.add(g.body);
                        return n;
                      })
                    }
                  >
                    {t("explore.group.more", { n: g.states.length })}
                  </button>
                  {open ? <ul className="ex-rows">{g.states.map(row)}</ul> : null}
                </>
              ) : null}
            </section>
          );
        })}
        {shownProfiles.length ? (
          <section className="ex-group">
            <h3 className="ex-group-title">{t("explore.group.profiles")}</h3>
            <ul className="ex-rows">
              {shownProfiles.map((f) => (
                <li key={f.name}>
                  <button type="button" className={`ex-row ${chosen.has(f.name) ? "is-on" : ""}`} aria-pressed={chosen.has(f.name)} data-signal={f.name} onClick={() => onToggle(f.name)} title={say.quantity(f.quantity)}>
                    <span className="ex-row-tick" aria-hidden="true" />
                    <span className="ex-row-label">{t("explore.profile.row", { q: say.quantity(f.quantity), body: f.body ?? "" })}</span>
                    <span className="ex-row-unit num">{t("explore.profile.cells", { n: f.cells ?? 0 })}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        <section className="ex-group">
          <h3 className="ex-group-title">{t("explore.group.meshes")}</h3>
          {shownMeshes.length ? (
            <ul className="ex-rows">
              {shownMeshes.map((f) => (
                <li key={f.name}>
                  <button type="button" className={`ex-row ${chosen.has(f.name) ? "is-on" : ""}`} aria-pressed={chosen.has(f.name)} data-signal={f.name} onClick={() => onToggle(f.name)} title={say.quantity(f.quantity)}>
                    <span className="ex-row-tick" aria-hidden="true" />
                    <span className="ex-row-label">{t("explore.profile.row", { q: say.quantity(f.quantity), body: f.body ?? "" })}</span>
                    <span className="ex-row-unit num">{t("explore.field.points_n", { n: f.points ?? 0 })}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="ex-quiet ex-pad">{t("explore.meshes.none")}</p>
          )}
        </section>
        {shownEvents.length ? (
          <section className="ex-group">
            <h3 className="ex-group-title">{t("explore.group.events")}</h3>
            <ul className="ex-rows">
              {shownEvents.map((e) => (
                <li key={e.key}>
                  <button type="button" className="ex-row ex-event" disabled={e.t === null} onClick={() => e.t !== null && onEvent(e.t)}>
                    <span className="ex-row-label">{e.label}</span>
                    <span className="ex-row-unit num">{e.t === null ? t("explore.event.no_time") : say.tf.full(e.t)}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ) : null}
      </div>
    </div>
  );
}
