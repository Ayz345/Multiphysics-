/**
 * The panel's five views: the invitation (first step), the questions, words -> card, the check-up and
 * the settings view. Each draws its body (which scrolls inside the glass when it must, with the cards'
 * fade) and its foot (which stays: Send, Apply, the one-line correction).
 */
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import type { MessageKey } from "../i18n";
import { HostError, inShell, keyClear, keySet, keyStatus } from "./host";
import { useSettings } from "../app/settings";
import { api } from "../api";
import type { Txt } from "../api/types";
import { FieldLine, NumberBox, Pill, PillMenu, PillSet, TextBox, Times } from "../ui/thought";
import type { ThoughtCardId } from "../screens/thought/types";
import { assistantHandlers } from "./actions";
import { plural } from "./marks";
import { Icon, type IconName } from "../screens/parts/icons";
import { dispatch, getAssistant, getClaim, useClaim, writePrefs, type AssistantState, type Finding, type ModelPath, type Question } from "./state";

/* ---------------------------------------------------------------- frame pieces */

/** the scrolling body: "more below" on scroll and on any change of size, never in a loop */
export function Body({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const read = () => {
      el.classList.toggle("can-scroll", el.scrollHeight - el.clientHeight > 2);
      el.classList.toggle("is-more", el.scrollHeight - el.clientHeight - el.scrollTop > 2);
    };
    read();
    el.addEventListener("scroll", read, { passive: true });
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(read);
    ro?.observe(el);
    for (const c of el.children) ro?.observe(c);
    return () => {
      el.removeEventListener("scroll", read);
      ro?.disconnect();
    };
  }, []);
  return (
    <div ref={ref} className="ya-body">
      {children}
    </div>
  );
}

export function useCardName() {
  const { t } = useSettings();
  return (card: ThoughtCardId) => t(`assistant.card.${card}`);
}

/** Enter inside a text area writes a new line; it never reaches the shell's Continue */
const keepEnter = (e: KeyboardEvent<HTMLElement>) => {
  if (e.key === "Enter" && !e.ctrlKey && !e.metaKey) e.stopPropagation();
};

/** where the words would go, with the in-place link to change it */
function WhereLine({ s, children }: { s: AssistantState; children?: ReactNode }) {
  const { t } = useSettings();
  const path = s.path === "off" ? "none" : s.path;
  const to: Record<Exclude<ModelPath, "off">, { line: string; link: string; go: () => void }> = {
    api: { line: t("assistant.where.api"), link: t("assistant.where.api.switch"), go: () => dispatch({ type: "path", path: "local" }) },
    local: { line: t("assistant.where.local"), link: t("assistant.where.local.switch"), go: () => dispatch({ type: "path", path: "api" }) },
    none: { line: t("assistant.where.none"), link: t("assistant.where.none.switch"), go: () => dispatch({ type: "settings" }) },
  };
  const w = to[path];
  return (
    <div className="ya-where">
      <span>
        {w.line}
        {path !== "none" && !s.connected ? ` ${t("assistant.where.unconnected")}` : ""}{" "}
        <button type="button" className="ya-link" onClick={w.go}>
          {w.link}
        </button>
      </span>
      {children}
    </div>
  );
}

/* ---------------------------------------------------------------- 1. the invitation */

export function InviteView({ s }: { s: AssistantState }) {
  const { t } = useSettings();
  // on the part screen the words are about that part
  const onPart = useClaim()?.where.kind === "part";
  // connected: a turn can start (a path, a host, on the Claude path a stored key)
  const can = s.connected && !!s.draft.trim();
  const send = () => {
    if (can) assistantHandlers().send(s.draft.trim());
  };
  return (
    <>
      <Body>
        {s.path === "none" || s.path === "off" ? (
          <p className="ya-p">{t("assistant.invite.off")}</p>
        ) : (
          <p className="ya-p">{t(onPart ? "assistant.part.invite" : "assistant.invite.a")}</p>
        )}
        <textarea
          className="ya-write"
          data-autofocus=""
          value={s.draft}
          placeholder={t(onPart ? "assistant.part.placeholder" : "assistant.invite.placeholder")}
          aria-label={t("assistant.invite.label")}
          spellCheck={false}
          onChange={(e) => dispatch({ type: "draft", text: e.target.value })}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
              e.preventDefault();
              e.stopPropagation();
              send();
            } else keepEnter(e);
          }}
        />
      </Body>
      <div className="ya-foot">
        <WhereLine s={s}>
          <button type="button" className="ya-send" disabled={!can} title={s.connected ? undefined : t("assistant.send.off")} onClick={send}>
            {t("assistant.send")} <kbd>{t("assistant.send.key")}</kbd>
          </button>
        </WhereLine>
      </div>
    </>
  );
}

/* ---------------------------------------------------------------- 1b. discovery: once ever, while no path is chosen */

export function DiscoverView({ onLater }: { onLater: () => void }) {
  const { t } = useSettings();
  return (
    <>
      <Body>
        <p className="ya-p">
          <b>{t("assistant.discover.a")}</b> {t("assistant.discover.b")}
        </p>
      </Body>
      <div className="ya-foot">
        <div className="ya-where">
          <button type="button" className="ya-later" onClick={onLater}>
            {t("assistant.discover.later")}
          </button>
          <button type="button" className="ya-send" data-autofocus="" onClick={() => dispatch({ type: "settings" })}>
            {t("assistant.discover.choose")}
          </button>
        </div>
      </div>
    </>
  );
}

/* ---------------------------------------------------------------- 2. the questions */

function QuestionItem({ q, n, s, onEnter, onGo }: { q: Question; n: number; s: AssistantState; onEnter: () => void; onGo: (f: Finding) => void }) {
  const { t } = useSettings();
  const cardName = useCardName();
  const a = s.answers[q.id] ?? [];
  const set = (i: number) => (text: string) => dispatch({ type: "answer", id: q.id, index: i, text });
  const enter = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.altKey) {
      e.preventDefault();
      onEnter();
    }
  };
  const title = `${n}. ${q.title}`;
  let input: ReactNode = null;
  if (q.input.kind === "size") {
    const { unit, units } = q.input;
    input = (
      <FieldLine>
        <NumberBox value={a[0] ?? ""} label={t("assistant.ask.box", { q: title, i: 1 })} onText={set(0)} onKeyDown={enter} />
        <Times />
        <NumberBox value={a[1] ?? ""} label={t("assistant.ask.box", { q: title, i: 2 })} onText={set(1)} onKeyDown={enter} />
        <Times />
        <NumberBox value={a[2] ?? ""} unit={unit} units={units} label={t("assistant.ask.box", { q: title, i: 3 })} onText={set(2)} onKeyDown={enter} />
      </FieldLine>
    );
  } else if (q.input.kind === "number") {
    input = (
      <FieldLine>
        <NumberBox value={a[0] ?? ""} unit={q.input.unit} units={q.input.units} label={title} onText={set(0)} onKeyDown={enter} />
      </FieldLine>
    );
  } else if (q.input.kind === "words") {
    input = (
      <FieldLine>
        <TextBox value={a[0] ?? ""} onChange={set(0)} label={title} onKeyDown={enter} />
      </FieldLine>
    );
  } else if (!q.input.options?.length) {
    // the library's materials, searched as the person types (catalog.search: at most 12 ids, a closed list)
    input = <MaterialSearch title={title} value={a[0] ?? ""} onPick={set(0)} onOwn={() => onGo({ id: q.id, kind: "attention", text: q.title, card: q.card, row: q.row ?? null, section: "material", actions: ["go"] })} />;
  } else {
    input = (
      <FieldLine>
        <PillMenu
          aria-label={`${title}: ${t("assistant.ask.pick")}`}
          label={q.input.options?.find((o) => o.id === a[0])?.label ?? t("assistant.ask.pick")}
          selected={!!a[0]}
          value={a[0] || null}
          options={q.input.options ?? []}
          onChange={(id) => set(0)(id)}
        />
        <Pill plain onClick={() => onGo({ id: q.id, kind: "attention", text: q.title, card: q.card, row: q.row ?? null, section: "material", actions: ["go"] })}>
          {t("assistant.ask.own")}
        </Pill>
      </FieldLine>
    );
  }
  return (
    <li className="ya-q">
      <div className="ya-q-head">
        <span>{title}</span>
        <em>{[q.card ? cardName(q.card) : "", q.rows].filter(Boolean).join(" · ")}</em>
      </div>
      {input}
      {q.note ? <small>{q.note}</small> : null}
    </li>
  );
}

/** a material answer: search the library, pick one of its ids; or describe your own on the card */
function MaterialSearch({ title, value, onPick, onOwn }: { title: string; value: string; onPick: (id: string) => void; onOwn: () => void }) {
  const { t, tx } = useSettings();
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<{ id: string; label: Txt; hint?: string | null; note?: Txt | null }[]>([]);
  useEffect(() => {
    const q = query.trim();
    if (q.length < 2 || api.transport.kind === "mock") {
      setFound([]);
      return;
    }
    let dead = false;
    const id = window.setTimeout(() => {
      api
        .call<{ results: { id: string; label: Txt; hint?: string | null; note?: Txt | null }[] }>("catalog.search", { kind: "material", query: q })
        // a starter recipe first (a stand-in from the program's own study, its properties estimates)
        .then((r) => !dead && setFound([...(r.results ?? [])].sort((x, y) => Number(y.hint === "starter") - Number(x.hint === "starter")).slice(0, 6)))
        .catch(() => !dead && setFound([]));
    }, 180);
    return () => {
      dead = true;
      window.clearTimeout(id);
    };
  }, [query]);
  return (
    <>
      <FieldLine>
        <TextBox
          value={query}
          onChange={setQuery}
          label={`${title}: ${t("assistant.ask.pick")}`}
          placeholder={t("assistant.ask.search")}
          onKeyDown={(e) => {
            if (e.key !== "Enter") return;
            e.preventDefault();
            if (found[0]) onPick(found[0].id);
          }}
        />
        <Pill plain onClick={onOwn}>
          {t("assistant.ask.own")}
        </Pill>
      </FieldLine>
      {found.find((m) => m.hint === "starter")?.note ? (
        <small className="ya-starter-note" title={tx(found.find((m) => m.hint === "starter")!.note!)}>
          {tx(found.find((m) => m.hint === "starter")!.note!)}
        </small>
      ) : null}
      {found.length || value ? (
        <PillSet label={t("assistant.ask.pick")}>
          {(found.length ? found : [{ id: value, label: { key: null, text: value, source: "study" } as Txt }]).map((m) => (
            <Pill key={m.id} plain pressed={value === m.id} onClick={() => onPick(m.id)}>
              {tx(m.label)}
            </Pill>
          ))}
        </PillSet>
      ) : null}
    </>
  );
}

export function AskingView({ s, onGo }: { s: AssistantState; onGo: (f: Finding) => void }) {
  const { t } = useSettings();
  const turn = s.turn;
  if (!turn) return null;
  const apply = () => assistantHandlers().apply(s.answers);
  return (
    <>
      <Body>
        {turn.words ? <Said words={turn.words} /> : null}
        <p className="ya-p">
          {turn.did ? `${turn.did} ` : null}
          <b>{t("assistant.ask.lead", { n: turn.questions.length })}</b>
        </p>
        <ol className="ya-qs">
          {turn.questions.map((q, i) => (
            <QuestionItem key={q.id} q={q} n={i + 1} s={s} onEnter={apply} onGo={onGo} />
          ))}
        </ol>
      </Body>
      <div className="ya-foot">
        <div className="ya-where">
          <button type="button" className="ya-send" onClick={apply}>
            {t("assistant.ask.apply")} <kbd>↵</kbd>
          </button>
        </div>
      </div>
    </>
  );
}

function Said({ words }: { words: string }) {
  const { t } = useSettings();
  return (
    <div className="ya-said">
      <small>{t("assistant.words")}</small>
      {words}
    </div>
  );
}

/* ---------------------------------------------------------------- 3. words -> card */

/** the one line under the list (a correction) or under the check-up (a last touch) */
function OneLine({ s, placeholder, label }: { s: AssistantState; placeholder: string; label: string }) {
  const { t } = useSettings();
  const [text, setText] = useState("");
  const can = s.connected && !!text.trim();
  const go = () => {
    if (!can) return;
    assistantHandlers().correct(text.trim());
    setText("");
  };
  return (
    <div className="ya-line">
      <input
        value={text}
        placeholder={placeholder}
        aria-label={label}
        spellCheck={false}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            go();
          }
        }}
      />
      <button type="button" className="ya-line-go" disabled={!can} title={s.connected ? undefined : t("assistant.send.off")} onClick={go}>
        {t("assistant.apply")}
      </button>
    </div>
  );
}

/** the part screen: what the turn would do to the part; nothing is done before it is applied */
export function ProposalView({ s }: { s: AssistantState }) {
  const { t } = useSettings();
  const refused = (s.turn?.phrases ?? []).filter((p) => p.kind === "refused" || p.kind === "asked");
  const done = (apply: boolean) => {
    const side = getClaim()?.draft;
    if (apply) side?.apply();
    else side?.drop();
    dispatch({ type: "seed", state: { proposal: null, turn: null, view: "invite" } });
  };
  return (
    <>
      <Body>
        {s.turn?.words ? <Said words={s.turn.words} /> : null}
        <ul className="ya-proposal">
          {(s.proposal ?? []).map((r, i) => (
            <li key={i} className={r.name ? "" : "is-more"}>
              {r.name ? <Icon name={r.icon as IconName} /> : null}
              {r.name ? <b>{r.name}</b> : null}
              <span className="num">{r.text}</span>
              {r.source ? <em>{t(r.source === "said" ? "assistant.source.said" : "assistant.source.rule")}</em> : null}
            </li>
          ))}
        </ul>
        {refused.length ? (
          <ul className="ya-map">
            {refused.map((p, i) => (
              <li key={i} className={`ya-map-row is-${p.kind}`}>
                <span className="ya-words">{p.words}</span>
                <span className="ya-arrow" aria-hidden="true">
                  {p.kind === "refused" ? "✕" : "?"}
                </span>
                <span className="ya-to">{p.to}</span>
              </li>
            ))}
          </ul>
        ) : null}
      </Body>
      <div className="ya-foot">
        <div className="ya-where">
          <button type="button" className="ya-later" onClick={() => done(false)}>
            {t("assistant.part.drop")}
          </button>
          <button type="button" className="ya-send" data-autofocus="" onClick={() => done(true)}>
            {t("assistant.part.apply")}
          </button>
        </div>
      </div>
    </>
  );
}

export function MapView({ s }: { s: AssistantState }) {
  const { t } = useSettings();
  const turn = s.turn;
  if (!turn) return null;
  return (
    <>
      <Body>
        {turn.phrases.length ? null : <p className="ya-p">{t("assistant.map.none")}</p>}
        <ul className="ya-map">
          {turn.phrases.map((p, i) => (
            <li key={i} className={`ya-map-row ${p.kind === "went" ? "" : `is-${p.kind}`}`} title={`${p.words} → ${p.to}`}>
              <span className="ya-words">{p.words}</span>
              <span className="ya-arrow" aria-hidden="true">
                {p.kind === "refused" ? "✕" : p.kind === "asked" ? "?" : "→"}
              </span>
              <span className="ya-to">
                {p.kind !== "went" ? <span className="sr-only">{t(p.kind === "refused" ? "assistant.map.refused" : p.kind === "asked" ? "assistant.mark.waiting" : "assistant.map.proposed")}: </span> : null}
                {p.to}
              </span>
            </li>
          ))}
        </ul>
        {/* the model's own words, only as a quoted block under a fixed heading (dropped if it holds a claim) */}
        {s.redirect ? (
          <div className="ya-redirect">
            <p className="ya-split">{t("assistant.redirect.title")}</p>
            <blockquote>
              {[s.redirect.request, s.redirect.limit, s.redirect.offer].filter(Boolean).map((x, i) => (
                <p key={i}>{x}</p>
              ))}
            </blockquote>
          </div>
        ) : null}
      </Body>
      <div className="ya-foot">
        <OneLine s={s} placeholder={t("assistant.map.fix")} label={t("assistant.map.fix.label")} />
      </div>
    </>
  );
}

/* ---------------------------------------------------------------- 4. the check-up */

function FindingItem({ f, onGo }: { f: Finding; onGo: (f: Finding) => void }) {
  const { t } = useSettings();
  const cardName = useCardName();
  const h = assistantHandlers();
  const where = f.kind === "view" ? `${t("assistant.checkup.kind.view")} · ${cardName(f.card)}` : [cardName(f.card), f.rows].filter(Boolean).join(" · ");
  return (
    <li className={`ya-find is-${f.kind}`}>
      <i aria-hidden="true" />
      <span className="ya-find-text" title={f.core}>
        <span className="sr-only">{t(`assistant.checkup.kind.${f.kind}`)}: </span>
        {f.text}
        <small>{where}</small>
      </span>
      <span className="ya-find-acts">
        {f.actions.map((a) => (
          <Pill
            key={a}
            plain
            selected={a === "confirm"}
            onClick={() => {
              if (a === "go") onGo(f);
              else if (a === "confirm" || a === "apply") h.confirm(f.id);
              else if (a === "change") (h.change ?? onGo)(f);
              else onGo(f);
            }}
          >
            {a === "apply" ? t("assistant.apply") : t(`assistant.checkup.${a}`)}
          </Pill>
        ))}
      </span>
    </li>
  );
}

export function CheckupView({ s, findings, onGo }: { s: AssistantState; findings: Finding[]; onGo: (f: Finding) => void }) {
  const { t } = useSettings();
  const free = findings.filter((f) => f.kind !== "view");
  const view = findings.filter((f) => f.kind === "view");
  const blocks = free.filter((f) => f.kind === "blocks").length;
  const confirm = free.filter((f) => f.kind === "confirm").length;
  const n = free.length + view.length;
  return (
    <>
      <Body>
        {free.length ? (
          <p className="ya-p">
            <b>{plural(t, "assistant.checkup.n", n)}</b> {blocks ? plural(t, "assistant.checkup.blocks", blocks) : t("assistant.checkup.blocks.none")}
            {confirm ? `; ${plural(t, "assistant.checkup.confirm", confirm)}.` : "."}
          </p>
        ) : (
          <p className="ya-p">{t("assistant.checkup.none")}</p>
        )}
        {free.length ? (
          <ul className="ya-finds">
            {free.map((f) => (
              <FindingItem key={f.id} f={f} onGo={onGo} />
            ))}
          </ul>
        ) : null}
        {/* the assistant's own notes, set apart from the card checks above; nothing when it has none */}
        {s.connected && view.length ? (
          <>
            <p className="ya-p ya-split">{t("assistant.checkup.split")}</p>
            <ul className="ya-finds">
              {view.map((f) => (
                <FindingItem key={f.id} f={f} onGo={onGo} />
              ))}
            </ul>
          </>
        ) : null}
      </Body>
      {s.connected ? (
        <div className="ya-foot">
          <OneLine s={s} placeholder={t("assistant.checkup.touch")} label={t("assistant.checkup.touch.label")} />
        </div>
      ) : null}
    </>
  );
}

/* ---------------------------------------------------------------- 5. the settings view */

export function SettingsView({ s }: { s: AssistantState }) {
  const { t } = useSettings();
  const shell = inShell();
  const opts: { id: Exclude<ModelPath, "none">; title: string; text: string; note?: string }[] = [
    { id: "api", title: t("assistant.settings.api"), text: t("assistant.settings.api.text"), note: t("assistant.settings.api.note") },
    { id: "local", title: t("assistant.settings.local"), text: t("assistant.settings.local.text") },
    { id: "off", title: t("assistant.settings.off"), text: t("assistant.settings.off.text") },
  ];
  const ids = opts.map((o) => o.id);
  const pick = (id: Exclude<ModelPath, "none">) => dispatch({ type: "path", path: id });
  const onKey = (e: KeyboardEvent<HTMLButtonElement>, i: number) => {
    const d = e.key === "ArrowDown" || e.key === "ArrowRight" ? 1 : e.key === "ArrowUp" || e.key === "ArrowLeft" ? -1 : 0;
    if (!d) return;
    e.preventDefault();
    const j = (i + d + ids.length) % ids.length;
    pick(ids[j]);
    (e.currentTarget.closest(".ya-opts")?.querySelectorAll<HTMLButtonElement>(".ya-opt-pick")[j] ?? null)?.focus();
  };
  // nothing is chosen until the person picks (owner, 2 Dec)
  const on = s.path === "none" ? null : s.path;
  return (
    <Body>
      <ul className="ya-opts" role="radiogroup" aria-label={t("assistant.settings.label")}>
        {opts.map((o, i) => (
          <li key={o.id} className={`ya-opt ${on === o.id ? "is-on" : ""}`}>
            <button
              type="button"
              role="radio"
              aria-checked={on === o.id}
              tabIndex={on === o.id || (!on && i === 0) ? 0 : -1}
              data-autofocus={on === o.id || (!on && i === 0) ? "" : undefined}
              className="ya-opt-pick"
              onClick={() => pick(o.id)}
              onKeyDown={(e) => onKey(e, i)}
            >
              <i aria-hidden="true" />
              <strong>{o.title}</strong>
              <small>{o.text}</small>
            </button>
            {o.id === "api" ? (shell ? <KeyRow s={s} /> : <PlaceholderRow label={t("assistant.settings.api.key")} />) : null}
            {o.id === "api" && shell ? <ModelRow value={s.models.claude} label={t("assistant.settings.model")} onSet={(v) => setModels({ claude: v })} /> : null}
            {o.id === "local" ? (
              shell ? (
                <>
                  <ModelRow value={s.models.endpoint} label={t("assistant.settings.endpoint")} onSet={(v) => setModels({ endpoint: v })} />
                  <ModelRow value={s.models.local} label={t("assistant.settings.model")} placeholder="qwen2.5:7b" onSet={(v) => setModels({ local: v })} />
                </>
              ) : (
                <PlaceholderRow label={t("assistant.settings.local.server")} />
              )
            ) : null}
            {o.note ? <span className="ya-opt-note">{o.note}</span> : null}
          </li>
        ))}
      </ul>
    </Body>
  );
}

/** the model names and the local address: this machine's settings (never the key) */
function setModels(patch: Partial<AssistantState["models"]>) {
  const m = { ...getAssistant().models, ...patch };
  dispatch({ type: "seed", state: { models: m } });
  writePrefs({ claudeModel: m.claude, localModel: m.local, endpoint: m.endpoint });
}

/** a row the browser page cannot fill (no shell): said, not offered */
function PlaceholderRow({ label }: { label: string }) {
  const { t } = useSettings();
  return (
    <span className="ya-opt-row" aria-disabled="true">
      <span>{label}</span>
      <span>{t("assistant.settings.unconnected")}</span>
    </span>
  );
}

function ModelRow({ value, label, placeholder, onSet }: { value: string; label: string; placeholder?: string; onSet: (v: string) => void }) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  return (
    <label className="ya-opt-row ya-opt-field">
      <span>{label}</span>
      <input value={v} placeholder={placeholder} spellCheck={false} onChange={(e) => setV(e.target.value)} onBlur={() => v.trim() !== value && onSet(v.trim())} onKeyDown={(e) => e.key === "Enter" && onSet(v.trim())} />
    </label>
  );
}

/**
 * The hosted path's key, in the shell only: typed once into a password box, handed to the shell
 * (assistant_key_set: Windows Credential Manager) and the box cleared at once; never read back, never in
 * the panel's state, storage, a log or an error. Its status ("stored" / "none") and Remove.
 */
function KeyRow({ s }: { s: AssistantState }) {
  const { t } = useSettings();
  const box = useRef<HTMLInputElement>(null);
  const [err, setErr] = useState<string | null>(null);
  const save = async () => {
    const el = box.current;
    if (!el) return;
    const key = el.value;
    el.value = "";
    setErr(null);
    try {
      await keySet(key);
    } catch (e) {
      setErr(e instanceof HostError ? (e.key.startsWith("key.") ? `assistant.${e.key}` : e.key) : "assistant.key.store");
    }
    dispatch({ type: "seed", state: { keyStored: await keyStatus() } });
  };
  return (
    <>
      <span className="ya-opt-row ya-opt-field">
        <span>{t("assistant.settings.key.label")}</span>
        <input ref={box} type="password" autoComplete="off" spellCheck={false} aria-label={t("assistant.settings.key.label")} onKeyDown={(e) => e.key === "Enter" && void save()} />
        <button type="button" className="ya-line-go" onClick={() => void save()}>
          {t("assistant.settings.key.save")}
        </button>
      </span>
      <span className="ya-opt-row">
        <span>{s.keyStored ? t("assistant.settings.key.stored") : t("assistant.settings.key.none")}</span>
        {s.keyStored ? (
          <button
            type="button"
            className="ya-link"
            onClick={() =>
              void keyClear().then(async () => dispatch({ type: "seed", state: { keyStored: await keyStatus() } }))
            }
          >
            {t("assistant.settings.key.remove")}
          </button>
        ) : null}
      </span>
      {err ? <span className="ya-opt-note">{t(err as MessageKey)}</span> : null}
    </>
  );
}

/* ---------------------------------------------------------------- the first turn on the Claude path */

export function ConsentView({ onAnswer }: { onAnswer: (yes: boolean) => void }) {
  const { t } = useSettings();
  return (
    <>
      <Body>
        <p className="ya-p">
          <b>{t("assistant.consent.text")}</b>
        </p>
      </Body>
      <div className="ya-foot">
        <div className="ya-where">
          <button type="button" className="ya-later" onClick={() => onAnswer(false)}>
            {t("assistant.consent.later")}
          </button>
          <button type="button" className="ya-send" data-autofocus="" onClick={() => onAnswer(true)}>
            {t("assistant.consent.go")}
          </button>
        </div>
      </div>
    </>
  );
}
