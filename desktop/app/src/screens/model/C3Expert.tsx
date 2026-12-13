/**
 * C3 in Expert (the Detail drawer's Expert switch): the doors kept
 * there. A domain's method is changed (model.methods -> model.set_method), a
 * phenomenon added (catalog.phenomena -> model.add_phenomenon), and every
 * setting of every domain edited in the Detail drawer (model.constants ->
 * model.set_params) with its value, unit, kind, help, default and whose it is;
 * the core's refusal stands under the field. Outside Expert none of this shows.
 */
import { useEffect, useState, type KeyboardEvent } from "react";
import { api, Refused, type Flow, type Json, type Txt } from "../../api";
import { useFlow } from "../../app/flow";
import { useSettings } from "../../app/settings";
import { costWord, levelWord } from "../../i18n/levels";
import { useDigits } from "../../app/shell";
import { EmptyState, ErrorState, LoadingState, OptionList, OptionRow } from "../../components";
import { fmt, isTxt } from "./shapes";

/* ------------------------------------------------------------ the shapes */

export interface ParamSpec {
  name: string;
  label: Txt | null;
  kind: "float" | "int" | "bool" | "choice" | "text" | "table" | string;
  unit: string;
  default: Json;
  value: Json;
  choices: string[];
  minimum: number | null;
  maximum: number | null;
  help: Txt | null;
  from: "library" | "stated" | string;
  method?: string;
  undeclared?: boolean;
  belongs_to?: { domain: number; capability: string; method: string; label: Txt; where: string[] };
}
export interface MethodRow {
  id: string;
  label: Txt;
  tier: string | null;
  cost: string | null;
  ready: boolean;
  current: boolean;
  limits: Txt | null;
  engine: string | null;
  engine_label: Txt | null;
  params: ParamSpec[];
}
interface Methods {
  domain: number;
  capability: string;
  question: Txt | null;
  off_means: Txt | null;
  methods: MethodRow[];
}
interface Capability {
  id: string;
  label: Txt;
  provides: string[];
  applies_to: string[];
  applies_when: string;
  question: Txt | null;
  off_means: Txt | null;
  built: boolean;
  in_study: boolean;
}

type Load<T> = { state: "loading" } | { state: "error"; message: string } | { state: "ready"; data: T };

function useCall<T>(method: string, params: Record<string, unknown> | undefined, key: string): [Load<T>, () => void] {
  const [s, setS] = useState<Load<T>>({ state: "loading" });
  const [n, setN] = useState(0);
  useEffect(() => {
    let live = true;
    setS((p) => (p.state === "ready" ? p : { state: "loading" }));
    api.call<T>(method, params).then(
      (data) => live && setS({ state: "ready", data }),
      (e) => live && setS({ state: "error", message: e instanceof Error ? e.message : String(e) }),
    );
    return () => {
      live = false;
    };
  }, [method, key, n]); // eslint-disable-line react-hooks/exhaustive-deps
  return [s, () => setN((x) => x + 1)];
}

/* ------------------------------------------------------------ change a method (in the C3 card) */

export interface MethodPick {
  /** the domain's index in study.domains (summary order) */
  domain: number;
  what: string;
}

/**
 * The methods of one domain's capability; a pick is kept with Continue
 * ("Use this method"). `register` hands the C3 card its Continue.
 */
export function MethodChooser({
  pickFor,
  register,
  onDone,
  immediate = false,
}: {
  pickFor: MethodPick;
  register?(go: (() => void) | null, label: string | null, can: boolean): void;
  onDone(): void;
  /** a pick is kept at once (a field question's way out), not with Continue */
  immediate?: boolean;
}) {
  const { t, tx } = useSettings();
  const flow = useFlow();
  const [list, reload] = useCall<Methods>("model.methods", { domain: pickFor.domain }, String(pickFor.domain));
  const [pick, setPick] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const rows = list.state === "ready" ? list.data.methods : [];
  const current = rows.find((r) => r.current)?.id ?? null;
  const chosen = pick ?? current;

  const go = async (id: string | null = chosen) => {
    if (!id || id === current || flow.busy) return onDone();
    setRefusal(null);
    try {
      await flow.geometry(() => api.call<{ domain: number; flow: Flow }>("model.set_method", { domain: pickFor.domain, method: id }));
      onDone();
    } catch (e) {
      if (e instanceof Refused) setRefusal(tx(e.text));
    }
  };
  const goRef = useLatest(go);
  useEffect(() => {
    register?.(() => void goRef.current(), t("model.c3.method.use"), !!chosen);
    return () => register?.(null, null, false);
  }, [chosen]); // eslint-disable-line react-hooks/exhaustive-deps
  const choose = (id: string) => {
    setPick(id);
    if (immediate) void go(id);
  };
  useDigits((n) => {
    const r = rows[n - 1];
    if (r && r.ready) choose(r.id);
  });

  return (
    <div className="mdl-edit">
      <p className="mdl-edit-k">{t("model.c3.method.title", { what: pickFor.what })}</p>
      <p className="mdl-quiet">{t("model.c3.method.why")}</p>
      {list.state === "loading" ? <LoadingState label={t("model.const.loading")} /> : null}
      {list.state === "error" ? <ErrorState title={t("state.error.title")} detail={list.message} retryLabel={t("state.retry")} onRetry={reload} /> : null}
      {rows.length ? (
        <OptionList label={t("model.c3.method.title", { what: pickFor.what })}>
          {rows.map((r, i) => (
            <OptionRow
              key={r.id}
              index={i + 1}
              label={tx(r.label)}
              hint={isTxt(r.limits) ? tx(r.limits) : undefined}
              aside={
                <span className="tags">
                  {r.current ? <span className="tag tag-now">{t("model.c3.method.current")}</span> : null}
                  {r.tier ? <span className="tag">{levelWord(r.tier, t)}</span> : null}
                  {r.cost ? <span className="tag">{costWord(r.cost, t)}</span> : null}
                </span>
              }
              disabled={!r.ready}
              reason={t("model.c1.not_built")}
              selected={chosen === r.id}
              onSelect={() => choose(r.id)}
            />
          ))}
        </OptionList>
      ) : null}
      {refusal ? (
        <p className="refusal" role="alert">
          {refusal}
        </p>
      ) : null}
    </div>
  );
}

/* ------------------------------------------------------------ add a phenomenon (in the C3 card) */

export function PhenomenonChooser({ register, onDone }: { register(go: (() => void) | null, label: string | null, can: boolean): void; onDone(): void }) {
  const { t, tx } = useSettings();
  const flow = useFlow();
  const [cat, reload] = useCall<{ fields: { id: string; label: Txt; capabilities: Capability[] }[] }>("catalog.phenomena", undefined, "phen");
  const [pick, setPick] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const rows = cat.state === "ready" ? cat.data.fields.flatMap((f) => f.capabilities.filter((c) => c.built && !c.in_study && c.applies_to.length)) : [];
  const shown = rows.slice(0, 9);

  const go = async () => {
    if (!pick || flow.busy) return;
    setRefusal(null);
    try {
      await flow.geometry(() => api.call<{ flow: Flow }>("model.add_phenomenon", { capability: pick }));
      onDone();
    } catch (e) {
      if (e instanceof Refused) setRefusal(tx(e.text));
    }
  };
  const goRef = useLatest(go);
  useEffect(() => {
    register(() => void goRef.current(), t("model.c3.add.use"), !!pick);
    return () => register(null, null, false);
  }, [pick]); // eslint-disable-line react-hooks/exhaustive-deps
  useDigits((n) => {
    const r = shown[n - 1];
    if (r) setPick(r.id);
  });

  return (
    <div className="mdl-edit">
      <p className="mdl-edit-k">{t("model.c3.add.title")}</p>
      <p className="mdl-quiet">{t("model.c3.add.why")}</p>
      {cat.state === "loading" ? <LoadingState label={t("model.const.loading")} /> : null}
      {cat.state === "error" ? <ErrorState title={t("state.error.title")} detail={cat.message} retryLabel={t("state.retry")} onRetry={reload} /> : null}
      {cat.state === "ready" && !rows.length ? <EmptyState text={t("model.c3.add.none")} /> : null}
      {shown.length ? (
        <div className="mdl-edit-list">
          <OptionList label={t("model.c3.add.title")}>
            {shown.map((c, i) => (
              <OptionRow
                key={c.id}
                index={i + 1}
                label={tx(c.label)}
                hint={`${c.question ? tx(c.question) : ""}${c.question ? " " : ""}${t("model.c3.add.where", { parts: c.applies_to.slice(0, 4).join(", ") + (c.applies_to.length > 4 ? " …" : "") })}`}
                selected={pick === c.id}
                onSelect={() => setPick(c.id)}
              />
            ))}
          </OptionList>
        </div>
      ) : null}
      {refusal ? (
        <p className="refusal" role="alert">
          {refusal}
        </p>
      ) : null}
    </div>
  );
}

/* ------------------------------------------------------------ every setting (the Detail drawer) */

interface Constants {
  constants: ParamSpec[];
  engine_settings: Json[];
  counts: { total: number; from_library: number; stated: number };
}

/**
 * The C3 drawer's settings: every domain's, as model.constants lists them,
 * with value, unit, default and whose it is. In Expert each is a field kept
 * with Enter (model.set_params on its domain); the core's refusal is said
 * under it. Outside Expert they are read.
 */
export function Settings({ flowKey }: { flowKey: string }) {
  const { t, tx, expert } = useSettings();
  const [list, reload] = useCall<Constants>("model.constants", undefined, flowKey);
  if (list.state === "loading") return <LoadingState label={t("model.const.loading")} />;
  if (list.state === "error") return <ErrorState title={t("state.error.title")} detail={list.message} retryLabel={t("state.retry")} onRetry={reload} />;
  const groups = new Map<string, { label: Txt; domain: number; rows: ParamSpec[] }>();
  for (const c of list.data.constants) {
    const b = c.belongs_to;
    const key = b ? `${b.domain}` : "-";
    const g = groups.get(key) ?? { label: b?.label ?? { key: null, text: "-", source: "study" }, domain: b?.domain ?? -1, rows: [] };
    g.rows.push(c);
    groups.set(key, g);
  }
  return (
    <>
      <p className="facts-title">{t("model.const.title", { n: list.data.counts.total })}</p>
      {!expert ? <p className="facts-empty">{t("model.const.expert")}</p> : null}
      {[...groups.values()].map((g) => (
        <div key={g.domain} className="mdl-const">
          <p className="mdl-const-d">{tx(g.label)}</p>
          <ul className="mdl-const-list mdl-const-edit">
            {g.rows.map((c) => (
              <ParamRow key={`${g.domain}-${c.name}`} p={c} domain={g.domain} editable={expert && g.domain >= 0} onKept={reload} />
            ))}
          </ul>
        </div>
      ))}
    </>
  );
}

function shownValue(v: Json): string {
  if (v === null || v === undefined) return "–";
  if (typeof v === "number") return fmt(v);
  if (typeof v === "boolean") return v ? "yes" : "no";
  if (typeof v === "string") return v;
  return JSON.stringify(v);
}

function ParamRow({ p, domain, editable, onKept }: { p: ParamSpec; domain: number; editable: boolean; onKept(): void }) {
  const { t, tx } = useSettings();
  const flow = useFlow();
  const [text, setText] = useState(typeof p.value === "object" && p.value !== null ? JSON.stringify(p.value) : String(p.value ?? ""));
  const [refusal, setRefusal] = useState<string | null>(null);
  const [kept, setKept] = useState(false);
  const yours = p.from !== "library";
  const label = p.label ? tx(p.label) : p.name;

  const keep = async (value: Json) => {
    setRefusal(null);
    setKept(false);
    try {
      await flow.geometry(() => api.call<{ flow: Flow }>("model.set_params", { domain, params: { [p.name]: value } }));
      setKept(true);
      onKept();
    } catch (e) {
      if (e instanceof Refused) setRefusal(tx(e.text));
    }
  };
  const typed = (): Json => {
    if (p.kind === "float" || p.kind === "int") {
      const v = Number(text.replace(",", ".").trim());
      return text.trim() && Number.isFinite(v) ? v : text.trim(); // a non-number goes as typed: the core says why not
    }
    if (p.kind === "table") {
      try {
        return JSON.parse(text) as Json;
      } catch {
        return text;
      }
    }
    return text;
  };
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.preventDefault();
      e.stopPropagation();
      void keep(typed());
    }
  };

  return (
    <li className={`mdl-param ${refusal ? "has-error" : ""}`}>
      <div className="mdl-param-head">
        <span className="mdl-const-n" title={p.name}>
          {label}
        </span>
        <span className={`mdl-const-s ${yours ? "is-yours" : ""}`}>{yours ? t("model.const.yours") : t("model.const.library")}</span>
      </div>
      {editable ? (
        p.kind === "bool" ? (
          <div className="segmented mdl-param-seg" role="radiogroup" aria-label={label}>
            {[true, false].map((b) => (
              <button key={String(b)} type="button" role="radio" aria-checked={p.value === b} className={`seg ${p.value === b ? "is-on" : ""}`} onClick={() => void keep(b)}>
                {b ? "yes" : "no"}
              </button>
            ))}
          </div>
        ) : p.kind === "choice" && p.choices.length ? (
          <div className="segmented mdl-param-seg" role="radiogroup" aria-label={label}>
            {p.choices.map((c) => (
              <button key={c} type="button" role="radio" aria-checked={p.value === c} className={`seg num ${p.value === c ? "is-on" : ""}`} onClick={() => void keep(c)}>
                {c}
              </button>
            ))}
          </div>
        ) : (
          <div className="mdl-param-in">
            <input
              className="text-input num"
              value={text}
              aria-label={label}
              aria-invalid={!!refusal || undefined}
              spellCheck={false}
              onChange={(e) => {
                setText(e.target.value);
                setKept(false);
              }}
              onKeyDown={onKey}
            />
            {p.unit ? <span className="mdl-u">{p.unit}</span> : null}
            <button type="button" className="mdl-link" onClick={() => void keep(typed())}>
              {t("model.const.keep")}
            </button>
          </div>
        )
      ) : (
        <span className="mdl-const-v num">
          {shownValue(p.value)} {p.unit ? <span className="mdl-u">{p.unit}</span> : null}
        </span>
      )}
      <p className="mdl-param-note">
        {t("model.const.default", { v: `${shownValue(p.default)}${p.unit ? ` ${p.unit}` : ""}` })}
        {p.minimum !== null || p.maximum !== null ? ` · ${p.minimum !== null ? fmt(p.minimum) : "…"} – ${p.maximum !== null ? fmt(p.maximum) : "…"}` : ""}
        {p.undeclared ? ` · ${t("model.const.undeclared")}` : ""}
        {kept ? ` · ${t("model.const.kept")}` : ""}
      </p>
      {editable && p.help ? <p className="mdl-param-help">{tx(p.help)}</p> : null}
      {refusal ? (
        <p className="refusal" role="alert">
          {refusal}
        </p>
      ) : null}
    </li>
  );
}

function useLatest<T>(v: T) {
  const [r] = useState(() => ({ current: v }));
  r.current = v;
  return r;
}

/* ------------------------------------------------------------ which domain gives a quantity */

let phenomena: Promise<Map<string, string[]>> | null = null;
/** capability -> the quantities it provides (catalog.phenomena), read once */
export function providesTable(): Promise<Map<string, string[]>> {
  phenomena ??= api
    .call<{ fields: { capabilities: Capability[] }[] }>("catalog.phenomena")
    .then((r) => new Map(r.fields.flatMap((f) => f.capabilities.map((c) => [c.id, c.provides] as [string, string[]]))))
    .catch((e) => {
      phenomena = null;
      throw e;
    });
  return phenomena;
}
