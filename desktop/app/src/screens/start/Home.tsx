/**
 * Home, "Cam Dizin". No question heading, no field.
 *
 *   the left block   "New study" in the page's largest type with the only white thing on the
 *                    screen, a round plus (N), and at the row's right end a quiet "Open a file"
 *                    (O). Under it ONE sheet of glass: "Continue" (runs and unfinished studies,
 *                    newest first, at most 4) and "Examples" (4, the ones that run here first),
 *                    then "All examples, 56", which grows the sheet in place with a search.
 *   pointing         one row is always pointed at (hover, focus or the arrow keys): the stage
 *                    shows its system (tinted glass when it has a finished run) and the plaque
 *                    at the lower right says what it is; Enter or a click opens it, digits open
 *                    a row, N starts a study (the plus becomes A1's caret), Esc closes All examples.
 *   narrow (<1100)   the block takes the width, the stage stays behind it dimmed, no plaque,
 *                    no drag hint; the pointed row shows its Enter.
 *   failures         a failed call quiets its own part: no runs, Continue shows the studies;
 *                    no examples, one line says so with Try again.
 *
 * First paint never waits for the service; typing on Home does nothing.
 */
import { motion } from "motion/react";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { api, type Example, type RunStatus, type SceneBody, type Station } from "../../api";
import { useFlow } from "../../app/flow";
import { rememberScene, recentStudies, shelfStudies, fileName, type MiniBody, type RecentStudy } from "../../app/recent";
import { useSettings } from "../../app/settings";
import { useBottom, useDigits, useShell } from "../../app/shell";
import { handoff } from "../../app/transitions";
import { ErrorState, formatValue } from "../../components";
import { useMotionPresets } from "../../design/motion";
import { easeInOut } from "../../design/tokens";
import type { MessageKey } from "../../i18n";
import { stage } from "../../stage/Stage";
import { stageBodyFromScene, type StageBody } from "../../stage/types";
import type { BodyStyle } from "../../stage/layers";
import type { ScreenProps } from "../types";
import { Plaque, Row, agoText, clockWhen, shownValue, since, type Item, type PlaqueData } from "./HomeSheet";
import { isLive, profileOf, quantityName, runAsk, sceneBodies, sparkOf, useHomeData, type RunScene } from "./homeData";
import { moment } from "../run/format";
import { runOpener } from "./runRows";
import { requestMachine } from "../model/handoff";
import { openPartAlone } from "../parts/store";
import { exampleText } from "../../i18n/examples";
import "./home.css";

/** shipped examples worth a first look, in order; shown when the catalog lists them */
const CURATED = ["krusty_free_run_study.json", "17_pressure_vessel.json", "05_dry_cask.json", "fuelrod_study.json", "06_battery_runaway.json", "01_msr.json", "21_lifetime_farm.json"];
const ROTATED = "mp.home.rotated";
const CONTINUE_MAX = 4;
const EXAMPLES_MAX = 4;

/** what stands on the stage */
interface Subject {
  key: string;
  bodies: (MiniBody | SceneBody)[];
  scene: RunScene | null;
}

export function HomeScreen(_: ScreenProps) {
  const flow = useFlow();
  const shell = useShell();
  const { t, tx, locale } = useSettings();
  const m = useMotionPresets();
  const root = useRef<HTMLDivElement>(null);
  const left = useRef<HTMLElement>(null);
  const rowsRef = useRef(new Map<string, HTMLButtonElement>());
  const [all, setAll] = useState(() => new URLSearchParams(location.search).get("home") === "examples");
  const [q, setQ] = useState("");
  const [point, setPoint] = useState<string | null>(null);
  const [cut, setCut] = useState<Record<string, boolean>>({});
  const [leaving, setLeaving] = useState(false);
  // All examples opening: the sheet's height grows (240 ms) while Continue fades (the first 120 ms)
  const [growing, setGrowing] = useState(false);
  const [sheetH, setSheetH] = useState<number | null>(null);
  const sheetRef = useRef<HTMLElement>(null);
  const [overflow, setOverflow] = useState(false);
  const [runNote, setRunNote] = useState(false);
  const [width, setWidth] = useState(() => window.innerWidth);
  const [rotated, setRotated] = useState(() => {
    try {
      return localStorage.getItem(ROTATED) === "1";
    } catch {
      return false;
    }
  });

  /* ---------------- what the person left: keep the system's parts with the recent entry */
  const [recent] = useState<RecentStudy[]>(() => {
    if (flow.flow && flow.path && flow.scene) rememberScene(flow.path, flow.scene.bodies ?? []);
    return recentStudies();
  });

  /* ---------------- data */
  const peekPaths = useMemo(() => recent.slice(0, 10).map((r) => r.path), [recent]);
  const d = useHomeData({ peekPaths });
  const exList = d.examples.status === "ready" ? d.examples.value : [];

  /* ---------------- the stage is Home's */
  useEffect(() => {
    stage.setMode("home");
  }, []);
  useEffect(() => {
    if (flow.cursor !== "home") stage.setShowcase(null);
  }, [flow.cursor]);
  useEffect(() => () => stage.setShowcase(null), []);
  useEffect(
    () =>
      stage.onRotate(() => {
        setRotated(true);
        try {
          localStorage.setItem(ROTATED, "1");
        } catch {
          /* a convenience only */
        }
      }),
    [],
  );
  useLayoutEffect(() => {
    const on = () => setWidth(window.innerWidth);
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, []);
  const narrow = width < 1100;
  const wide = width >= 1500;
  // the narrow window: the stage stays behind the block, dimmed (shell.css)
  useEffect(() => {
    document.documentElement.dataset.homeNarrow = String(narrow);
    return () => {
      delete document.documentElement.dataset.homeNarrow;
    };
  }, [narrow]);

  /* ---------------- Continue: runs and studies, newest first */
  const runs = d.runs.status === "ready" ? d.runs.value : [];
  const lastDone = runs.find((r) => r.state === "done") ?? null;
  const runRows = useMemo(() => {
    // every live run; of the others, the newest of each sentence
    const seen = new Set<string>();
    return runs.filter((r) => {
      if (isLive(r)) return true;
      const k = (runAsk(r) ?? r.folder ?? "").trim().toLowerCase();
      if (seen.has(k)) return false;
      seen.add(k);
      return true;
    });
  }, [runs]);
  // the study's own sentence; none: the row says "Untitled study" (never the file's name)
  const askOfStudy = (r: RecentStudy) => d.peekOf(r.path)?.ask || r.ask || "";
  const bodiesOfStudy = (r: RecentStudy): MiniBody[] | null => sceneBodies(d.peekOf(r.path)?.scene) ?? (r.bodies?.length ? r.bodies : null);
  // a study whose own run is newer than its last change: the run stands for it
  const shadowed = (r: RecentStudy) => {
    const s = askOfStudy(r).trim().toLowerCase();
    return !!s && runRows.some((x) => (runAsk(x) ?? "").trim().toLowerCase() === s && (Date.parse(x.started ?? "") || 0) >= (Date.parse(d.peekOf(r.path)?.modified ?? r.modified) || 0));
  };
  const gone = (p: string) => d.peekOf(p)?.exists === false;
  const studies = useMemo(() => shelfStudies(recent, gone).filter((s) => !shadowed(s)), [recent, d.peek, runRows.map((r) => r.folder).join("|")]); // eslint-disable-line react-hooks/exhaustive-deps

  const continueItems: Item[] = useMemo(() => {
    const out: Item[] = [];
    for (const r of runRows) {
      const live = isLive(r);
      out.push({ kind: "run", key: `run:${r.folder}`, run: r, sentence: runAsk(r) ?? r.title ?? fileName(r.folder ?? ""), live, headline: d.headlineOf(r), spark: sparkOf(r), at: Date.parse((live ? r.started : (r.finished ?? r.heartbeat ?? r.started)) ?? "") || 0 });
    }
    for (const s of studies) {
      const pk = d.peekOf(s.path);
      out.push({ kind: "study", key: `study:${s.path}`, ref: s, sentence: askOfStudy(s), station: (pk?.station ?? s.station ?? null) as Station | null, at: Date.parse(pk?.modified ?? s.modified) || 0 });
    }
    return out.sort((a, b) => ((b as { at: number }).at ?? 0) - ((a as { at: number }).at ?? 0)).slice(0, CONTINUE_MAX);
  }, [runRows, studies, d.peek, d.headlineOf]); // eslint-disable-line react-hooks/exhaustive-deps

  /* ---------------- Examples: the ones known to run here first */
  const exampleItems: Item[] = useMemo(() => {
    const curated = CURATED.map((f) => exList.find((x) => x.file === f)).filter((x): x is Example => !!x);
    const rest = exList.filter((x) => !curated.includes(x));
    const rank = (x: Example) => {
      const k = d.exampleCheck(x)?.kind ?? null;
      return k === "ready" ? 0 : k === null ? 1 : k === "switch_on" ? 2 : 3;
    };
    const ordered = [...curated, ...rest].map((x, i) => ({ x, i })).sort((a, b) => rank(a.x) - rank(b.x) || a.i - b.i).map((e) => e.x);
    return ordered.map((x) => ({ kind: "example" as const, key: `ex:${x.path}`, ex: x, check: d.exampleCheck(x) }));
  }, [exList, d.exChecks]); // eslint-disable-line react-hooks/exhaustive-deps

  const kindLabel = useCallback((id: string | null | undefined) => (id ? (d.kinds[id] ? tx(d.kinds[id]) : id.replace(/_/g, " ")) : ""), [d.kinds, tx]);
  const found = useMemo(() => {
    const s = q.trim().toLocaleLowerCase(locale);
    if (!s) return exampleItems;
    // both languages' titles and questions: a Turkish window finds an example by its English name too
    return exampleItems.filter((it) => it.kind === "example" && [...exampleText(it.ex, locale).words, it.ex.description?.text ?? "", kindLabel(it.ex.study_type), it.ex.file].some((f) => f.toLocaleLowerCase(locale).includes(s)));
  }, [q, exampleItems, kindLabel, locale]);

  const firstTime = recent.length === 0 && d.runs.status === "ready" && runs.length === 0;
  const shownCont = all || firstTime ? [] : continueItems;
  const shownEx = all ? found : exampleItems.slice(0, EXAMPLES_MAX);
  const items = [...shownCont, ...shownEx];

  /* ---------------- one row is always pointed at */
  const pointedByHand = useRef(false);
  const fallbackKey = useMemo(() => {
    if (firstTime) {
      // among the rows shown (a search narrows them): the first that runs here, else the first
      const ready = items.find((x) => x.kind === "example" && d.exampleCheck(x.ex)?.kind === "ready");
      return (ready ?? items[0])?.key ?? null;
    }
    return items[0]?.key ?? null;
  }, [firstTime, exampleItems, items.map((i) => i.key).join("|"), d.exChecks]); // eslint-disable-line react-hooks/exhaustive-deps
  const pointKey = point && items.some((i) => i.key === point) ? point : fallbackKey;
  const pointed = items.find((i) => i.key === pointKey) ?? null;
  const pointAt = (key: string, byHand = true) => {
    if (byHand) pointedByHand.current = true;
    setPoint(key);
  };
  useEffect(() => {
    if (!pointedByHand.current && fallbackKey) setPoint(fallbackKey);
  }, [fallbackKey]);

  // the systems and answers of the rows on the sheet, asked once each
  useEffect(() => {
    for (const it of shownCont)
      if (it.kind === "run") {
        d.wantScene(it.run);
        d.wantHeadline(it.run);
      }
  }, [shownCont.map((i) => i.key).join("|")]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    for (const it of exampleItems.slice(0, EXAMPLES_MAX))
      if (it.kind === "example") {
        d.wantExampleScene(it.ex);
        d.wantExampleCheck(it.ex);
      }
  }, [exampleItems.slice(0, EXAMPLES_MAX).map((i) => i.key).join("|")]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (pointed?.kind === "example") d.wantExampleScene(pointed.ex);
    if (pointed?.kind === "run") d.wantScene(pointed.run);
  }, [pointed?.key]); // eslint-disable-line react-hooks/exhaustive-deps

  /* ---------------- opening */
  function openRun(r: RunStatus) {
    const fn = runOpener();
    if (fn) fn(r);
    else setRunNote(true);
  }
  /** a run's study: the person's own file when Home knows it, else a copy of the run's own snapshot */
  const editRun = (r: RunStatus) => {
    const ask = (runAsk(r) ?? "").trim().toLowerCase();
    const own = recent.find((s) => !gone(s.path) && askOfStudy(s).trim().toLowerCase() === ask);
    if (own) return void flow.openStudy(own.path);
    if (r.folder) void flow.openStudy(`${r.folder}${r.folder.includes("\\") ? "\\" : "/"}study.json`, { as: "copy" });
  };
  const openItem = (it: Item) => {
    if (it.kind === "run") openRun(it.run);
    else if (it.kind === "study") void flow.openStudy(it.ref.path);
    else void flow.openStudy(it.ex.path, { example: true });
  };
  const newStudy = () => {
    if (leaving || flow.busy) return;
    // the white circle becomes A1's caret (the existing button-to-caret morph)
    handoff.morphToCaret = !m.reduce;
    setLeaving(true);
    window.setTimeout(() => void flow.newStudy(), m.reduce ? 0 : 120);
  };
  /** a part on its own: the part screen in a study saved nowhere, until its part is put in one */
  const designPart = () => {
    if (leaving || flow.busy) return;
    void openPartAlone(flow);
  };
  useEffect(() => {
    if (flow.error && leaving) setLeaving(false);
  }, [flow.error]); // eslint-disable-line react-hooks/exhaustive-deps

  const openAll = () => {
    // the sheet grows in place: the block's top stays where it is
    const r = left.current?.getBoundingClientRect();
    const sheet = left.current?.querySelector(".home-sheet")?.getBoundingClientRect();
    if (r && sheet && root.current) {
      root.current.style.setProperty("--left-top", `${Math.round(r.top)}px`);
      root.current.style.setProperty("--sheet-top", `${Math.round(sheet.top)}px`);
    }
    setQ("");
    pointedByHand.current = false;
    if (m.reduce || !sheet) {
      setAll(true);
      return;
    }
    const target = Math.max(sheet.height, window.innerHeight - sheet.top - 40);
    setGrowing(true);
    setSheetH(sheet.height);
    requestAnimationFrame(() => requestAnimationFrame(() => setSheetH(target)));
    window.setTimeout(() => setAll(true), 120);
    window.setTimeout(() => setGrowing(false), 260);
  };
  // All examples: the sheet hugs its rows, at most down to 40 px above the window's bottom, and its
  // height eases (160 ms) as a search narrows or widens them (the KARSILASTIRMA review)
  useLayoutEffect(() => {
    if (!all || growing) return;
    const sheet = sheetRef.current;
    const head = sheet?.querySelector<HTMLElement>(".home-all-head");
    const rows = sheet?.querySelector<HTMLElement>(".home-sheet-body > .home-rows, .home-sheet-body > .home-failed");
    if (!sheet || !head) return;
    const fit = () => {
      const top = sheet.getBoundingClientRect().top;
      const max = Math.max(120, window.innerHeight - top - 40);
      const natural = 16 + head.offsetHeight + (rows ? rows.scrollHeight : 0) + 8;
      setOverflow(natural > max);
      setSheetH(Math.round(Math.min(max, natural)));
    };
    fit();
    const ro = new ResizeObserver(fit);
    if (rows) ro.observe(rows);
    window.addEventListener("resize", fit);
    return () => {
      ro.disconnect();
      window.removeEventListener("resize", fit);
    };
  }, [all, growing, found.length]);
  const closeAll = () => {
    setSheetH(null);
    setOverflow(false);
    setAll(false);
    setQ("");
    pointedByHand.current = false;
    setPoint(null);
  };

  useDigits((n) => {
    const it = items[n - 1];
    if (it) openItem(it);
  });
  useBottom({
    showBack: false,
    showContinue: false,
    hints: [],
    onContinue: () => {
      if (pointed) openItem(pointed);
    },
    onBack: () => {
      if (all) closeAll();
    },
  });

  // arrows point, N starts a study, O opens a file; typing on Home does nothing else
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || shell.settingsOpen || shell.drawerOpen) return;
      const a = document.activeElement as HTMLElement | null;
      const typing = !!a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA" || a.isContentEditable);
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        if (!items.length) return;
        e.preventDefault();
        const i = Math.max(0, items.findIndex((x) => x.key === pointKey));
        const next = items[Math.max(0, Math.min(items.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))];
        pointAt(next.key);
        const el = rowsRef.current.get(next.key);
        if (!typing) el?.focus({ preventScroll: false });
        else el?.scrollIntoView({ block: "nearest" });
        return;
      }
      if (typing) return;
      if (e.key === "n" || e.key === "N") {
        e.preventDefault();
        newStudy();
      } else if (e.key === "o" || e.key === "O") {
        e.preventDefault();
        void flow.openStudy();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [items.map((i) => i.key).join("|"), pointKey, shell.settingsOpen, shell.drawerOpen, leaving]); // eslint-disable-line react-hooks/exhaustive-deps

  /* ---------------- the stage follows the pointed row */
  const subjectOf = (it: Item | null): Subject | null => {
    if (!it) return null;
    if (it.kind === "run") {
      const sc = d.sceneOf(it.run);
      return sc ? { key: it.key, bodies: sc.bodies, scene: sc.tinted ? sc : null } : null;
    }
    if (it.kind === "study") {
      const b = bodiesOfStudy(it.ref);
      return b ? { key: it.key, bodies: b, scene: null } : null;
    }
    const b = d.exampleBodies(it.ex);
    return b ? { key: it.key, bodies: b, scene: null } : null;
  };
  const subject = subjectOf(pointed);
  const [colRight, setColRight] = useState<number | null>(null);
  useLayoutEffect(() => {
    const r = left.current?.getBoundingClientRect();
    setColRight(r ? Math.round(r.right) : null);
  }, [width, all]);
  useEffect(() => {
    if (!subject || flow.cursor !== "home") return;
    const bodies = subject.bodies.map((b) => stageBodyFromScene(b as SceneBody, { id: b.name })).filter((b): b is StageBody => !!b);
    const sc = subject.scene;
    const styles: Record<string, BodyStyle> = {};
    if (sc)
      for (const b of sc.bodies) {
        const pf = profileOf(b);
        styles[b.name] = b.tint && b.tint.value !== null ? { value: b.tint.value, profile: pf ? { values: pf.values, widths: pf.widths, along: pf.along, from: pf.from, fromEnd: pf.from_end ?? null } : null } : { emphasis: 0.4 };
      }
    stage.setShowcase({
      key: subject.key,
      bodies,
      styles,
      scale: sc?.range ? { min: sc.range.min, max: sc.range.max > sc.range.min ? sc.range.max : sc.range.min + 1e-9, unit: "", label: sc.quantity ?? "" } : null,
      cx: wide ? 0.73 : 0.75,
      cy: 0.47,
      // about the share of the height the mockup's systems take (half of it, a little more)
      zoom: wide ? 2.3 : 2.45,
      clearLeft: narrow ? null : colRight,
    });
  }, [subject?.key, subject?.scene, wide, narrow, colRight]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => d.wantQuantity(subject?.scene?.quantity ?? null), [subject?.scene?.quantity]); // eslint-disable-line react-hooks/exhaustive-deps
  const liveCount = runs.filter(isLive).length;
  useEffect(() => {
    stage.setLeanBlocked(liveCount > 0);
    return () => stage.setLeanBlocked(false);
  }, [liveCount > 0]); // eslint-disable-line react-hooks/exhaustive-deps

  /* ---------------- the plaque: what the pointed row is */
  const plaque: PlaqueData | null = useMemo(() => {
    const it = pointed;
    if (!it) return null;
    const whole = cut[it.key] ? (it.kind === "example" ? exampleText(it.ex, locale).title : it.sentence) : null;
    if (it.kind === "run") {
      const r = it.run;
      const sc = d.sceneOf(r);
      const parts = sc ? sc.bodies.length : null;
      if (it.live)
        return {
          kind: t("start.v3.kind.live", { d: since(r.started, locale, true) }),
          parts,
          sentence: whole,
          line: t("start.v3.line.live"),
          result: null,
          primary: { label: t("start.v3.see_run"), act: () => openRun(r) },
          second: { label: t("start.v3.stop"), act: () => r.folder && void api.run.cancel(r.folder).then(() => d.loadRuns(), () => d.loadRuns()) },
        };
      if (r.state !== "done")
        return {
          kind: t(r.state === "failed" ? "start.v3.kind.failed" : "start.v3.kind.stopped", { when: clockWhen(r.finished ?? r.heartbeat ?? r.started, locale, t) }),
          parts,
          sentence: whole,
          line: "",
          result: null,
          primary: { label: t("start.v3.see_run"), act: () => openRun(r) },
          second: { label: t("start.v3.edit"), act: () => editRun(r) },
        };
      const h = it.headline;
      const q = sc?.quantity ? (d.quantities[sc.quantity] ?? null) : null;
      const unit = q?.unit ?? (h && h.unit && (!h.quantity || h.quantity === sc?.quantity) ? h.unit : "");
      const kelvin = unit === "K";
      const v = (x: number) => formatValue(kelvin ? x - 273.15 : x, locale, 4);
      const qn = sc?.quantity ? quantityName(sc.quantity, q?.name ? tx(q.name) : null, locale) : "";
      return {
        kind: t(r.folder === lastDone?.folder ? "start.v3.kind.last_run" : "start.v3.kind.run", { when: clockWhen(r.finished ?? r.started, locale, t) }),
        parts,
        sentence: whole,
        line: sc?.quantity && sc.t !== null ? t("start.v3.line.run", { quantity: qn, t: moment(sc.t, locale) }) : qn,
        result:
          h && h.value !== null
            ? { value: shownValue(h, locale), title: "", min: sc?.range ? v(sc.range.min) : "", max: sc?.range ? v(sc.range.max) : "", unit: kelvin ? "°C" : unit, spark: it.spark }
            : null,
        primary: { label: t("start.v3.open_answer"), act: () => openRun(r) },
        second: { label: t("start.v3.edit"), act: () => editRun(r) },
      };
    }
    if (it.kind === "study") {
      const pk = d.peekOf(it.ref.path);
      const b = bodiesOfStudy(it.ref);
      return {
        kind: t("start.v3.kind.study", { ago: agoText(pk?.modified ?? it.ref.modified, locale) }),
        parts: pk ? pk.bodies : (b?.length ?? null),
        sentence: whole,
        line: it.station ? t(`start.v3.line.at.${it.station}` as MessageKey) : "",
        result: null,
        primary: { label: t("start.v3.continue_study"), act: () => openItem(it) },
        second: { label: t("start.v3.open_copy"), act: () => void flow.openStudy(it.ref.path, { as: "copy" }) },
      };
    }
    const x = it.ex;
    // an example that does not run here as things are (the mockup's tum_engelli): the service's reason,
    // its summary card and This machine
    const kindWord = it.check?.kind ?? null;
    if (kindWord === "missing" || kindWord === "not_wired" || kindWord === "switch_on")
      return {
        kind: `${t("start.v3.kind.example")} · ${t(`start.v3.wont.${kindWord}` as MessageKey)}`,
        parts: x.bodies,
        sentence: whole,
        line: it.check?.kind_words ? tx(it.check.kind_words) : t("start.v3.wont"),
        result: null,
        primary: { label: t("start.v3.see_summary"), act: () => openItem(it) },
        second: { label: t("shell.machine.title"), act: () => void requestMachine() },
      };
    return {
      kind: t("start.v3.kind.example"),
      parts: x.bodies,
      sentence: whole,
      line: exampleText(x, locale).ask || (x.description && x.description.text !== x.title ? tx(x.description) : ""),
      result: null,
      primary: { label: t("start.v3.open_example"), act: () => openItem(it) },
      second: {
        label: t("start.v3.walk"),
        // from the start: the copy's System card (as the model card's "Look through it from the start")
        act: () => void flow.openStudy(x.path, { example: true, at: "system" }),
      },
    };
  }, [pointed, cut, d.sceneOf, d.peek, d.quantities, lastDone?.folder, locale, t, tx]); // eslint-disable-line react-hooks/exhaustive-deps

  /* ---------------- words */
  const onCut = (key: string) => (c: boolean) => setCut((p) => (!!p[key] === c ? p : { ...p, [key]: c }));
  const rowOf = (it: Item, i: number) => (
    <Row
      key={it.key}
      ref={(el) => {
        if (el) rowsRef.current.set(it.key, el);
        else rowsRef.current.delete(it.key);
      }}
      it={it}
      on={it.key === pointKey}
      digit={i < 9 ? i + 1 : null}
      showEnter={narrow}
      onPoint={() => pointAt(it.key)}
      onOpen={() => openItem(it)}
      onCut={onCut(it.key)}
    />
  );
  const examplesFailed = d.examples.status === "error";

  return (
    <div ref={root} className={`home ${narrow ? "is-narrow" : ""} ${all ? "is-all" : ""} ${growing ? "is-growing" : ""} ${leaving ? "is-leaving" : ""}`}>
      <section ref={left} className="home-left" aria-label={t("start.v3.label")}>
        <div className="home-start">
          <button type="button" className="home-new" onClick={newStudy}>
            <h1 className="home-new-t">{t("start.v3.new")}</h1>
          </button>
          <motion.button
            layoutId="primary-morph"
            type="button"
            className="home-plus"
            aria-label={t("start.v3.new.aria")}
            onClick={newStudy}
            style={{ borderRadius: 999 }}
            transition={{ layout: { duration: 0.56, ease: easeInOut } }}
          >
            <span className="home-plus-glyph" aria-hidden="true" />
          </motion.button>
          <kbd className="home-key" aria-hidden="true">
            N
          </kbd>
          <button type="button" className="home-q home-part" onClick={designPart} title={t("start.v3.part.hint")}>
            <svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.35" strokeLinejoin="round" aria-hidden="true">
              <path d="M10 2.5 17 6v8l-7 3.5L3 14V6zM3 6l7 3.5L17 6M10 9.5v8" />
            </svg>
            {t("start.v3.part")}
          </button>
          <button type="button" className="home-q home-open" onClick={() => void flow.openStudy()} title={t("home.open.hint")}>
            {t("start.v3.open")}
          </button>
        </div>

        <nav ref={sheetRef} className={`home-sheet glass ${overflow ? "is-overflow" : ""}`} aria-label={t("start.v3.sheet")} style={sheetH !== null ? { height: sheetH } : undefined}>
          {all ? (
            <div className="home-all-head">
              <span className="home-search-box">
                <svg className="home-search-icon" width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.3" aria-hidden="true">
                  <circle cx="6" cy="6" r="4.4" />
                  <path d="M9.4 9.4 L12.6 12.6" strokeLinecap="round" />
                </svg>
                <input
                className="home-search"
                type="search"
                value={q}
                autoFocus
                placeholder={exList.length ? t("start.v3.search_n", { n: exList.length }) : t("start.examples.search")}
                aria-label={t("start.examples.search")}
                onChange={(e) => {
                  setQ(e.target.value);
                  pointedByHand.current = false;
                  setPoint(null);
                }}
              />
              </span>
              <button type="button" className="home-q home-close" onClick={closeAll}>
                {t("start.v3.close")}
                <kbd>Esc</kbd>
              </button>
            </div>
          ) : null}
          <div className="home-sheet-body">
            {shownCont.length ? (
              <div className="home-continue">
                <p className="home-sec">
                  <span>{t("start.v3.continue")}</span>
                  {runNote ? <span>{t("start.run.open")}</span> : null}
                </p>
                <div className="home-rows">{shownCont.map((it, i) => rowOf(it, i))}</div>
                <div className="home-rule" aria-hidden="true" />
              </div>
            ) : null}
            {!all ? <p className="home-sec">{firstTime ? t("start.v3.first") : t("start.v3.examples")}</p> : null}
            {examplesFailed ? (
              <p className="home-failed" role="status">
                {t("start.v3.examples_failed")}{" "}
                <button type="button" className="home-link" onClick={() => void d.loadExamples()}>
                  {t("state.retry")}
                </button>
              </p>
            ) : (
              <div className={`home-rows ${all ? "is-all" : ""}`}>
                {shownEx.map((it, i) => rowOf(it, shownCont.length + i))}
                {all && !found.length && q ? <p className="home-none">{t("start.examples.none", { q })}</p> : null}
              </div>
            )}
          </div>
          {!all && !examplesFailed ? (
            <button type="button" className="home-row home-more" onClick={openAll}>
              <span className="home-row-name">{exList.length ? t("start.v3.all", { n: exList.length }) : t("start.v3.all.plain")}</span>
            </button>
          ) : null}
        </nav>
        {flow.error && !leaving ? (
          <div className="home-error glass">
            <ErrorState title={t("state.error.title")} detail={flow.error.message} retryLabel={t("state.retry")} onRetry={flow.error.retry} />
          </div>
        ) : null}
      </section>

      {!narrow && plaque ? <Plaque key={pointKey ?? ""} p={plaque} /> : null}
      {subject && !rotated && !narrow ? <p className="home-drag">{t("shell.drag")}</p> : null}
    </div>
  );
}
