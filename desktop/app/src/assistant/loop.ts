/**
 * The host side of one assistant turn over the helper's wire (assistant/PROTOCOL.md, mphelper/1), as
 * assistant/mphelper/host/driver.py does it: the app is the host. Pure: everything it touches comes in
 * through LoopDeps (the transport, the service, the cards, the panel), so a recorded wire can be played
 * against it (scripts/test-assistant-loop.mjs).
 *
 *   begin(text)        snapshot, then turn.start {turn, text, language, digests, tools}
 *   line(json)         tool.call -> the service's ONE guarded entry, assistant.apply {tool, input, text, turn},
 *                                   answered with tool.result; the card re-read
 *                      ask       -> assistant.ask, the panel's questions; answer() sends person.answer
 *                      say       -> mapping rows; a redirect (dropped when it holds a claim word)
 *                      turn.end  -> the strip and the rail (snapshot_summary); cancelled: the snapshot back
 *                      error     -> one keyed line
 *   cancel()           turn.cancel; the snapshot is restored when the turn ends
 *
 * The locks live in the service: nothing here checks a value. `text` is everything the person wrote in this
 * conversation, held in memory only and handed to assistant.apply; never stored, never logged.
 */
import { claimHits } from "./claims";

export type WireMsg = { type: string } & Record<string, unknown>;

export interface AskedQuestion {
  id: string;
  fields: string[];
  [k: string]: unknown;
}
export interface AskRefused {
  question?: number;
  field?: string;
  text?: unknown;
}
export interface MappingRow {
  words: string | null;
  to: string | string[];
  status: "went" | "proposed" | "refused" | "asked";
  source?: string;
  code?: string;
  text?: unknown;
  by?: string;
}
export interface Redirect {
  request: string;
  limit: string;
  offer: string;
}
export interface TurnSummary {
  stop?: string;
  [k: string]: unknown;
}
export type AnswerStatus = "applied" | "given" | "left" | "refused" | "not_asked";

export interface LoopUi {
  /** the turn's phase: running (calls going), asking (the person's answers wanted), idle (ended) */
  phase(p: "running" | "asking" | "idle"): void;
  /** one keyed line in the panel (vars fill it); null clears it */
  notice(key: string | null, vars?: Record<string, string>): void;
  asked(questions: AskedQuestion[], refused: AskRefused[]): void;
  mapping(rows: MappingRow[]): void;
  redirect(r: Redirect | null): void;
  /** the turn is over: its stop reason; restored: the snapshot was put back */
  ended(info: { stop: string; restored: boolean; snapshot: string | null }): void;
}

export interface LoopDeps {
  send(m: WireMsg): Promise<void>;
  call<T = unknown>(method: string, params: Record<string, unknown>): Promise<T>;
  /** JSON-RPC -32601: the service has no such method yet */
  missing(e: unknown): boolean;
  snapshot(label: string): Promise<string | null>;
  restore(id: string): Promise<boolean>;
  digests(): Promise<Record<string, unknown>>;
  tools(): Promise<unknown[]>;
  /** the card that changed, read again (it updates live) */
  reload(): void;
  /** one answer written as the person's own edit (no source) */
  write(q: AskedQuestion, answer: string[]): Promise<{ status: AnswerStatus; value?: string }>;
  language(): string;
  ui: LoopUi;
}

export class TurnLoop {
  private n = 0;
  private turnId: string | null = null;
  private snap: string | null = null;
  private askId: string | null = null;
  private questions: AskedQuestion[] = [];
  private refusedAsks: AskRefused[] = [];
  private cancelled = false;
  private stopped = false;
  /** everything the person wrote in this conversation (memory only) */
  private said: string[] = [];

  constructor(private d: LoopDeps) {}

  get running(): boolean {
    return this.turnId !== null;
  }
  get asking(): boolean {
    return this.askId !== null;
  }
  get snapshotId(): string | null {
    return this.snap;
  }

  /** a new study: the conversation starts over */
  forget() {
    this.said = [];
  }

  async begin(text: string): Promise<boolean> {
    if (this.turnId) return false;
    const words = text.trim();
    if (!words) return false;
    this.d.ui.notice(null);
    const id = `t${++this.n}`;
    const snap = await this.d.snapshot(`turn ${this.n}`).catch(() => null);
    if (!snap) {
      this.d.ui.notice("assistant.turn.no_snapshot");
      return false;
    }
    this.said.push(words);
    this.turnId = id;
    this.snap = snap;
    this.cancelled = false;
    this.stopped = false;
    this.d.ui.redirect(null);
    this.d.ui.phase("running");
    const [digests, tools] = await Promise.all([this.d.digests().catch(() => ({})), this.d.tools().catch(() => [])]);
    await this.d.send({ type: "turn.start", turn: id, text: words, language: this.d.language(), digests, tools });
    return true;
  }

  /** one line from the helper */
  async line(raw: string): Promise<void> {
    let m: WireMsg;
    try {
      m = JSON.parse(raw) as WireMsg;
    } catch {
      return;
    }
    if (!m || typeof m.type !== "string") return;
    switch (m.type) {
      case "tool.call":
        return this.toolCall(m);
      case "ask":
        return this.ask(m);
      case "say":
        return this.say(m);
      case "turn.end":
        return this.end(m);
      case "error":
        return this.error(m);
      default:
        return;
    }
  }

  private async toolCall(m: WireMsg) {
    if (!this.turnId || this.stopped) return;
    let r: Record<string, unknown>;
    try {
      r = await this.d.call<Record<string, unknown>>("assistant.apply", { tool: m.tool, input: m.input, text: this.said.join("\n\n"), turn: this.snap });
    } catch (e) {
      if (this.d.missing(e)) {
        // no guarded entry on this service: nothing is written another way; the turn stops
        this.stopped = true;
        this.d.ui.notice("assistant.apply.missing");
        await this.cancel();
        return;
      }
      r = { ok: false, refused: { code: "service.error", text: e instanceof Error ? e.name : "error" } };
    }
    const out: WireMsg = { type: "tool.result", id: m.id, ok: !!r?.ok };
    for (const k of ["digest", "refused", "result", "opened", "marks"]) if (r?.[k] !== undefined && r?.[k] !== null) out[k] = r[k];
    await this.d.send(out);
    this.d.reload();
  }

  private async ask(m: WireMsg) {
    if (!this.turnId) return;
    let r: { questions?: AskedQuestion[]; refused?: AskRefused[] } = {};
    try {
      r = await this.d.call("assistant.ask", { questions: m.questions });
    } catch {
      r = { questions: [], refused: ((m.questions as { fields?: string[] }[]) ?? []).flatMap((q, i) => (q.fields ?? []).map((f) => ({ question: i + 1, field: f }))) };
    }
    this.askId = String(m.id);
    this.questions = r.questions ?? [];
    this.refusedAsks = r.refused ?? [];
    if (!this.questions.length) {
      // nothing the service could ask: answered at once, every field not asked
      await this.answer({});
      return;
    }
    this.d.ui.asked(this.questions, this.refusedAsks);
    this.d.ui.phase("asking");
    this.d.reload();
  }

  /** "Apply to the cards": each answer as the person's own edit, then person.answer */
  async answer(answers: Record<string, string[]>): Promise<void> {
    if (!this.askId) return;
    const out: { question: string; fields: string[]; status: AnswerStatus; value?: string }[] = [];
    for (const q of this.questions) {
      const a = answers[q.id] ?? [];
      if (!a.some((x) => x && x.trim())) {
        out.push({ question: q.id, fields: q.fields, status: "left" });
        continue;
      }
      const w = await this.d.write(q, a).catch(() => ({ status: "refused" as AnswerStatus }));
      // words no edit carries are the person's own: a later edit may quote them
      if (w.status === "given" && "value" in w && w.value) this.said.push(w.value);
      out.push({ question: q.id, fields: q.fields, status: w.status, ...("value" in w && w.value ? { value: w.value } : {}) });
    }
    for (const r of this.refusedAsks) out.push({ question: `r${r.question ?? ""}`, fields: r.field ? [r.field] : [], status: "not_asked" });
    const id = this.askId;
    this.askId = null;
    this.questions = [];
    this.refusedAsks = [];
    this.d.ui.phase("running");
    this.d.reload();
    const digests = await this.d.digests().catch(() => ({}));
    await this.d.send({ type: "person.answer", id, answers: out, digests });
  }

  private say(m: WireMsg) {
    if (m.kind === "mapping") this.d.ui.mapping((m.rows as MappingRow[]) ?? []);
    else if (m.kind === "refusal") {
      const r = ((m.rows as Redirect[]) ?? [])[0];
      // the model's words, shown only as a quoted block, and not at all when they hold a claim
      if (r && ![r.request, r.limit, r.offer].some((x) => claimHits(x).length)) this.d.ui.redirect({ request: String(r.request ?? ""), limit: String(r.limit ?? ""), offer: String(r.offer ?? "") });
    }
  }

  private async end(m: WireMsg) {
    const summary = (m.summary as TurnSummary) ?? {};
    const stop = String(summary.stop ?? "no_calls");
    const snap = this.snap;
    let restored = false;
    if ((stop === "cancelled" || this.cancelled) && snap) restored = await this.d.restore(snap).catch(() => false);
    this.turnId = null;
    this.askId = null;
    this.d.ui.phase("idle");
    this.d.reload();
    this.d.ui.ended({ stop, restored, snapshot: restored ? null : snap });
  }

  private error(m: WireMsg) {
    const code = String(m.code ?? "internal");
    const detail = typeof m.detail === "string" ? m.detail : "";
    if (code === "provider") this.d.ui.notice(PROVIDER_KEYS[detail] ?? "assistant.error.provider", { detail });
    else this.d.ui.notice(`assistant.error.${WIRE_CODES.includes(code) ? code : "internal"}`, { detail });
  }

  /** Stop: turn.cancel; the helper ends the turn (stop: cancelled) and the snapshot is restored */
  async cancel(): Promise<void> {
    if (!this.turnId) return;
    this.cancelled = true;
    if (this.askId) {
      // an open question is left: the helper is waiting for person.answer
      this.askId = null;
      this.questions = [];
    }
    await this.d.send({ type: "turn.cancel", turn: this.turnId });
  }

  /** the helper went away mid-turn: the turn is over, the snapshot put back */
  async lost(): Promise<void> {
    if (!this.turnId) return;
    this.cancelled = true;
    await this.end({ type: "turn.end", summary: { stop: "ended" } });
  }
}

/** the wire's own error codes (mphelper/wire.py ERRORS) */
export const WIRE_CODES = ["bad_line", "bad_message", "no_turn", "busy", "provider", "turn_limit", "cancelled", "internal"];

/** a provider error's type (never the person's words) -> its keyed line */
export const PROVIDER_KEYS: Record<string, string> = {
  AuthenticationError: "assistant.provider.auth",
  PermissionDeniedError: "assistant.provider.auth",
  RateLimitError: "assistant.provider.rate",
  APIConnectionError: "assistant.provider.connection",
  APITimeoutError: "assistant.provider.connection",
  ModelDeclined: "assistant.provider.declined",
  StepCutOff: "assistant.provider.cut_off",
  NoValidCall: "assistant.provider.no_call",
  ImportError: "assistant.provider.not_installed",
  ModuleNotFoundError: "assistant.provider.not_installed",
  LocalNotBuilt: "assistant.provider.local_not_built",
};
