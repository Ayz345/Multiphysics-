/**
 * The contents of a run: Explore's landing when nothing is chosen yet (or from
 * the Answer page's "Open all data"). Every quantity the run kept, grouped by
 * part, each row with its unit, its range (°C first for a temperature) and a
 * small line of its course; what is spread through a part (along it, or on a
 * mesh) marked as such. One click opens it in the trace, profile or field
 * view. Rows read a few dozen samples each, and only when they scroll into
 * view. "Take it with you" writes everything out and says where.
 */
import { motion } from "motion/react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { handoff } from "../../app/transitions";
import { motionTokens } from "../../design/tokens";
import { useSettings } from "../../app/settings";
import { Button, SearchBox, TextInput } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { joinPath } from "../../api/transport";
import type { Txt } from "../../api";
import { call, isPlain, sparkOf, txtOf, useAsk, type EngineCalls, type FieldInfo, type ProfileData, type RunData, type SeriesData, type SignalInfo } from "./data";
import { digitsFor, fmtNum, shownUnit, toShown } from "./format";
import type { Say } from "./say";

interface Props {
  run: RunData;
  say: Say;
  onOpen(name: string): void;
  /** back to the chosen traces, when there are any */
  onClose?: () => void;
}

interface Group {
  part: string;
  main: SignalInfo[];
  more: SignalInfo[];
  spread: FieldInfo[];
}

const partOf = (s: { body?: string | null; name: string }) => s.body ?? (s.name.includes("@") ? s.name.slice(s.name.lastIndexOf("@") + 1) : "");

export function Contents({ run, say, onOpen, onClose }: Props) {
  const { t, tx } = useSettings();
  const m = useMotionPresets();
  // Answer -> All the data: the panel starts where the Answer's card stood and grows into place
  const panel = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    const from = handoff.allDataFrom;
    handoff.allDataFrom = null;
    const el = panel.current;
    if (!from || !el || m.reduce || typeof el.animate !== "function") return;
    const to = el.getBoundingClientRect();
    if (!to.width || !to.height) return;
    const start = `translate(${from.left - to.left}px, ${from.top - to.top}px) scale(${from.width / to.width}, ${from.height / to.height})`;
    el.animate(
      [
        { transformOrigin: "0 0", transform: start, opacity: 0.55 },
        { transformOrigin: "0 0", transform: "none", opacity: 1 },
      ],
      { duration: motionTokens.camera * 0.6, easing: "cubic-bezier(0.65, 0, 0.35, 1)" },
    );
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const [q, setQ] = useState("");
  const [openMore, setOpenMore] = useState<Set<string>>(new Set());
  const scroll = useRef<HTMLDivElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const calls = useAsk(() => call<EngineCalls>(run.folder, "result.engine_calls"), [run.folder]);

  const goalSet = useMemo(() => new Set(run.open.goals.flatMap((g) => g.bodies.map((b) => b.signal ?? ""))), [run]);
  const recorded = run.signals.filter((s) => s.recorded !== false);
  const spreadAll = run.fields.filter((f) => (f.on === "profile" && f.rank === "profile") || f.on === "mesh");
  const counts = {
    signals: typeof run.open.all_data?.signals === "number" ? run.open.all_data.signals : recorded.length,
    profiles: typeof run.open.all_data?.profiles === "number" ? run.open.all_data.profiles : run.fields.filter((f) => f.on === "profile" && f.rank === "profile").length,
    fields: typeof run.open.all_data?.fields === "number" ? run.open.all_data.fields : run.fields.filter((f) => f.on === "mesh").length,
    calls: typeof run.open.all_data?.engine_calls === "number" ? run.open.all_data.engine_calls : (calls.data?.calls.length ?? null),
  };

  const groups = useMemo<Group[]>(() => {
    const by = new Map<string, Group>();
    const g = (part: string) => {
      let x = by.get(part);
      if (!x) by.set(part, (x = { part, main: [], more: [], spread: [] }));
      return x;
    };
    for (const s of run.signals) {
      // a part's own temperature (a lumped part's state) is among its main outputs, not under "More";
      // a node of a solved part ("Tube:T1") stays there
      const own = s.kind === "state" && !s.internal && s.quantity === "temperature" && !!s.body && !s.name.includes(":");
      const main = s.recorded === false || own || (s.kind !== "state" && !s.internal && (isPlain(s) || goalSet.has(s.name)));
      (main ? g(partOf(s)).main : g(partOf(s)).more).push(s);
    }
    for (const f of spreadAll) g(f.body ?? "").spread.push(f);
    return [...by.values()].sort((a, b) => (a.part === "" ? 1 : b.part === "" ? -1 : 0));
  }, [run, goalSet]); // eslint-disable-line react-hooks/exhaustive-deps

  // "/" goes to the search (not while typing elsewhere)
  useEffect(() => {
    const onSlash = (e: KeyboardEvent) => {
      const a = document.activeElement as HTMLElement | null;
      if (e.key === "/" && !(a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA"))) {
        e.preventDefault();
        search.current?.focus();
      }
    };
    window.addEventListener("keydown", onSlash);
    return () => window.removeEventListener("keydown", onSlash);
  }, []);

  const match = (text: string) => !q || text.toLowerCase().includes(q.trim().toLowerCase());
  const shown = groups
    .map((g) => ({
      ...g,
      main: g.main.filter((s) => match(`${say.words(s)} ${s.name} ${g.part}`)),
      more: g.more.filter((s) => match(`${say.words(s)} ${s.name} ${g.part}`)),
      spread: g.spread.filter((f) => match(`${say.quantity(f.quantity)} ${f.name} ${g.part}`)),
    }))
    .filter((g) => g.main.length || g.more.length || g.spread.length);

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const rows = [...(scroll.current?.querySelectorAll<HTMLElement>(".ex-c-row, .ex-more") ?? [])];
    if (!rows.length) return;
    e.preventDefault();
    const i = rows.indexOf(document.activeElement as HTMLElement);
    const n = e.key === "ArrowDown" ? (i < 0 ? 0 : Math.min(rows.length - 1, i + 1)) : i <= 0 ? -1 : i - 1;
    if (n < 0) search.current?.focus();
    else {
      rows[n].focus();
      rows[n].scrollIntoView({ block: "nearest" });
    }
  };

  return (
    // grown out of the Answer's All the data card when opened from it; leaving, it draws back in
    <motion.section
      ref={panel}
      className="ex-contents glass"
      exit={m.reduce ? { opacity: 0, transition: m.react } : { opacity: 0, scale: 0.97, y: 12, transition: { duration: 0.22, ease: [0.4, 0, 1, 1] } }}
      aria-label={t("explore.all.title")}
      onKeyDown={onKey}
      data-contents
    >
      <header className="ex-c-head">
        <div className="ex-c-title">
          <h2 className="ex-page-title">{t("explore.all.title")}</h2>
          <p className="ex-quiet ex-c-counts num" data-counts={JSON.stringify(counts)}>
            {[
              t(counts.signals === 1 ? "explore.all.n_signals.one" : "explore.all.n_signals", { n: counts.signals }),
              counts.profiles ? t("explore.all.n_profiles", { n: counts.profiles }) : null,
              counts.fields ? t(counts.fields === 1 ? "explore.all.n_fields.one" : "explore.all.n_fields", { n: counts.fields }) : null,
              // the service's counted sentence where it gives one (all_data.engine_calls_words)
              counts.calls ? (run.open.all_data?.engine_calls_words ? tx(run.open.all_data.engine_calls_words) : t(counts.calls === 1 ? "explore.all.n_calls.one" : "explore.all.n_calls", { n: counts.calls })) : null,
              t(run.open.samples === 1 ? "explore.all.clock.one" : "explore.all.clock", { from: say.tf.full(run.t0), to: say.tf.full(run.t1), n: run.open.samples }),
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <SearchBox ref={search} value={q} onValue={setQ} label={t("explore.search")} placeholder={t("explore.all.search", { n: counts.signals })} />
        </div>
        <TakeAway run={run} hasFields={spreadAll.length > 0} />
        {onClose ? (
          <button type="button" className="btn btn-quiet ex-c-close" onClick={onClose}>
            {t("explore.all.back")}
          </button>
        ) : null}
      </header>
      <div className="ex-c-scroll" ref={scroll}>
        {!shown.length ? <p className="ex-quiet ex-pad">{t("explore.search.none")}</p> : null}
        {shown.map((g) => {
          const more = openMore.has(g.part) || !!q;
          return (
            <section key={g.part || "_"} className="ex-c-group" data-part={g.part}>
              <h3 className="ex-group-title">{g.part || t("explore.group.system")}</h3>
              <ul className="ex-rows">
                {g.main.map((s) => (
                  <SignalRow key={s.name} run={run} sig={s} say={say} root={scroll} onOpen={onOpen} />
                ))}
                {g.spread.map((f) => (
                  <SpreadRow key={f.name} run={run} field={f} say={say} root={scroll} onOpen={onOpen} />
                ))}
              </ul>
              {g.more.length ? (
                <>
                  <button
                    type="button"
                    className="ex-more"
                    aria-expanded={more}
                    onClick={() =>
                      setOpenMore((p) => {
                        const n = new Set(p);
                        if (n.has(g.part)) n.delete(g.part);
                        else n.add(g.part);
                        return n;
                      })
                    }
                  >
                    {t("explore.group.more", { n: g.more.length })}
                  </button>
                  {more ? (
                    <ul className="ex-rows">
                      {g.more.map((s) => (
                        <SignalRow key={s.name} run={run} sig={s} say={say} root={scroll} onOpen={onOpen} />
                      ))}
                    </ul>
                  ) : null}
                </>
              ) : null}
            </section>
          );
        })}
      </div>
    </motion.section>
  );
}

/** true once the element has scrolled into view (and stays true) */
function useSeen(root: React.RefObject<HTMLElement>) {
  const ref = useRef<HTMLButtonElement>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || seen) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setSeen(true);
          io.disconnect();
        }
      },
      { root: root.current, rootMargin: "120px 0px" },
    );
    io.observe(el);
    return () => io.disconnect();
  }, [root, seen]);
  return { ref, seen };
}

function Range({ min, max, unit }: { min: number | null; max: number | null; unit: string | null | undefined }) {
  const { t, locale } = useSettings();
  if (min === null || max === null) return <span className="ex-quiet">–</span>;
  const c = toShown(unit);
  const d = Math.max(digitsFor(c(min), unit), digitsFor(c(max), unit));
  const u = unit === "" ? t("explore.unit.dimensionless") : shownUnit(unit, t("explore.unit.none"));
  const same = min === max;
  return (
    <span className="ex-c-range num" title={`${fmtNum(min, locale, 12)} – ${fmtNum(max, locale, 12)} ${unit ?? ""}`}>
      {same ? fmtNum(c(min), locale, d) : `${fmtNum(c(min), locale, d)} – ${fmtNum(c(max), locale, d)}`} <span className="ex-c-u">{u}</span>
      {unit === "K" ? <span className="ex-alt"> {same ? fmtNum(min, locale, 6) : `${fmtNum(min, locale, 5)} – ${fmtNum(max, locale, 5)}`} K</span> : null}
    </span>
  );
}

/** a small line of a course: values over time, the vertical range the row's own */
function Spark({ t, v }: { t: number[]; v: (number | null)[] }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const dpr = devicePixelRatio || 1;
    const w = c.clientWidth;
    const h = c.clientHeight;
    c.width = Math.round(w * dpr);
    c.height = Math.round(h * dpr);
    const ctx = c.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const fin = v.filter((x): x is number => x !== null && Number.isFinite(x));
    if (!fin.length || !t.length) return;
    const lo = Math.min(...fin);
    const hi = Math.max(...fin);
    const t0 = t[0];
    const t1 = t[t.length - 1] || t0 + 1;
    const X = (x: number) => 1 + ((x - t0) / (t1 - t0 || 1)) * (w - 2);
    const Y = (y: number) => (hi === lo ? h / 2 : 2 + (1 - (y - lo) / (hi - lo)) * (h - 4));
    ctx.strokeStyle = "#c4c4cc";
    ctx.lineWidth = 1.25;
    ctx.beginPath();
    let pen = false;
    t.forEach((x, i) => {
      const y = v[i];
      if (y === null || !Number.isFinite(y)) {
        pen = false;
        return;
      }
      if (pen) ctx.lineTo(X(x), Y(y));
      else ctx.moveTo(X(x), Y(y));
      pen = true;
    });
    ctx.stroke();
  }, [t, v]);
  return <canvas ref={ref} className="ex-c-spark" aria-hidden="true" />;
}

function SignalRow({ run, sig, say, root, onOpen }: { run: RunData; sig: SignalInfo; say: Say; root: React.RefObject<HTMLElement>; onOpen(n: string): void }) {
  const { t, tx } = useSettings();
  const { ref, seen } = useSeen(root);
  const [s, setS] = useState<SeriesData | null | "error">(null);
  const withheld = sig.recorded === false;
  useEffect(() => {
    if (!seen || withheld) return;
    let live = true;
    sparkOf(run.folder, sig.name).then(
      (x) => live && setS(x),
      () => live && setS("error"),
    );
    return () => {
      live = false;
    };
  }, [seen, withheld, run.folder, sig.name]);
  const unit = say.unit(sig);
  const ok = s && s !== "error" && !s.refused ? s : null;
  return (
    <li>
      <button ref={ref} type="button" className="ex-c-row" data-signal={sig.name} data-min={ok?.min ?? ""} data-max={ok?.max ?? ""} title={say.words(sig)} onClick={() => onOpen(sig.name)}>
        <span className="ex-c-name">{say.short(sig)}</span>
        <span className="ex-c-rangecell">
          {withheld ? (
            <span className="ex-flag ex-flag-warn" title={tx(sig.withheld)}>
              {t("explore.flag.withheld")}
            </span>
          ) : ok ? (
            ok.t.length ? <Range min={ok.min} max={ok.max} unit={unit} /> : <span className="ex-flag">{t("explore.read.never", { n: ok.waiting })}</span>
          ) : s === "error" ? (
            <span className="ex-quiet">–</span>
          ) : (
            <span className="ex-c-wait" aria-hidden="true" />
          )}
        </span>
        {ok && ok.t.length ? <Spark t={ok.t} v={ok.v} /> : <span className="ex-c-spark" />}
        <span className="ex-c-kind">
          {sig.invalid ? <span className="ex-flag ex-flag-bad">{t("explore.flag.invalid")}</span> : null}
          {sig.waiting ? <span className="ex-flag">{t("explore.flag.waiting_n", { n: sig.waiting })}</span> : null}
        </span>
      </button>
    </li>
  );
}

function SpreadRow({ run, field, say, root, onOpen }: { run: RunData; field: FieldInfo; say: Say; root: React.RefObject<HTMLElement>; onOpen(n: string): void }) {
  const { t } = useSettings();
  const { ref, seen } = useSeen(root);
  const profile = field.on === "profile";
  const [p, setP] = useState<ProfileData | null>(null);
  useEffect(() => {
    if (!seen || !profile) return;
    let live = true;
    call<ProfileData>(run.folder, "result.profile", { signal: field.name, max_steps: 24 }).then(
      (x) => live && setP(x),
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [seen, profile, run.folder, field.name]);
  // the hottest cell at each kept time, for the line; the range over every cell and time kept
  const course = useMemo(() => {
    if (!p) return null;
    const all = p.carpet.values.flat().filter((x) => Number.isFinite(x));
    return { t: p.carpet.times, v: p.carpet.values.map((r) => Math.max(...r)), min: all.length ? Math.min(...all) : null, max: all.length ? Math.max(...all) : null };
  }, [p]);
  return (
    <li>
      <button ref={ref} type="button" className="ex-c-row is-spread" data-signal={field.name} onClick={() => onOpen(field.name)}>
        <span className="ex-c-name">{say.quantity(field.quantity)}</span>
        <span className="ex-c-rangecell">
          {profile ? course ? <Range min={course.min} max={course.max} unit={p?.unit} /> : <span className="ex-c-wait" aria-hidden="true" /> : <span className="ex-quiet">{t("explore.all.in_paraview")}</span>}
        </span>
        {course ? <Spark t={course.t} v={course.v} /> : <span className="ex-c-spark" />}
        <span className="ex-c-kind">
          <span className="ex-flag">{profile ? t("explore.all.spread_along", { n: field.cells ?? 0 }) : t("explore.all.spread_mesh", { n: field.points ?? 0 })}</span>
        </span>
      </button>
    </li>
  );
}

/** everything out of the app: CSV of every output, ParaView files where there are fields, the report */
function TakeAway({ run, hasFields }: { run: RunData; hasFields: boolean }) {
  const [editing, setEditing] = useState(false);
  const { t, tx } = useSettings();
  const suggested = useMemo(() => joinPath(run.open.run_folder ?? run.folder, "exports"), [run]);
  const [out, setOut] = useState(suggested);
  const [state, setState] = useState<{ busy: string | null; written: string[]; error: string | null }>({ busy: null, written: [], error: null });
  const absolute = /^([a-zA-Z]:[\\/]|\\\\|\/)/.test(out.trim());
  const write = async (what: string) => {
    setState((p) => ({ ...p, busy: what, error: null }));
    try {
      const r = await call<{ written: string[] }>(run.folder, "result.export", { out: out.trim(), what });
      setState((p) => ({ busy: null, written: [...p.written, ...r.written.filter((w) => !p.written.includes(w))], error: r.written.length ? null : t("explore.export.nothing") }));
    } catch (e) {
      const tt: Txt | null = txtOf(e);
      setState((p) => ({ ...p, busy: null, error: tt ? tx(tt) : String(e) }));
    }
  };
  return (
    <div className="ex-take" data-take>
      <p className="ex-k">{t("explore.all.take")}</p>
      {/* the folder whole while it is edited; otherwise shortened in the middle, never cut mid-word at its end, and whole on hover */}
      <TextInput
        id="ex-take-out"
        label={t("explore.export.folder")}
        hideLabel
        value={editing ? out : middle(out, 46)}
        title={out}
        onFocus={() => setEditing(true)}
        onBlur={() => setEditing(false)}
        onChange={(e) => editing && setOut(e.target.value)}
        error={absolute ? null : t("explore.export.absolute")}
      />
      <div className="ex-actions">
        <Button variant="secondary" busy={state.busy === "csv"} disabled={!absolute || !!state.busy} onClick={() => void write("csv")}>
          {t("explore.all.csv")}
        </Button>
        {hasFields ? (
          <Button variant="secondary" busy={state.busy === "paraview"} disabled={!absolute || !!state.busy} onClick={() => void write("paraview")}>
            {t("explore.all.paraview")}
          </Button>
        ) : null}
        <Button variant="secondary" busy={state.busy === "report"} disabled={!absolute || !!state.busy} onClick={() => void write("report")}>
          {t("explore.all.report")}
        </Button>
      </div>
      {state.error ? <p className="refusal">{state.error}</p> : null}
      {state.written.length ? (
        <div className="ex-take-said" data-written={state.written.length}>
          <p className="ex-quiet">{t("explore.all.written", { n: state.written.length, folder: out.trim() })}</p>
          <ul className="ex-written num">
            {state.written.map((w) => (
              <li key={w} title={w}>
                {relative(w, out.trim())}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

/** a written file's path below the folder it was written into */
function relative(path: string, folder: string): string {
  const norm = (x: string) => x.replace(/[\\/]+/g, "/").replace(/\/$/, "").toLowerCase();
  const f = norm(folder);
  return norm(path).startsWith(f + "/") ? path.slice(folder.replace(/[\\/]+$/, "").length + 1) : path;
}

/** a long path shortened in its middle: its drive and its last folder stay readable */
function middle(path: string, max: number): string {
  if (path.length <= max) return path;
  const keep = max - 1;
  const head = Math.ceil(keep * 0.4);
  return `${path.slice(0, head)}…${path.slice(path.length - (keep - head))}`;
}
