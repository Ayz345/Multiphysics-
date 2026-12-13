/**
 * How the page reaches the assistant's helper process (assistant/PROTOCOL.md): one interface, two ways.
 *
 *   tauri   the shell's commands assistant_start {path, model, endpoint} / assistant_send {line} /
 *           assistant_stop / assistant_running and its events assistant-line, assistant-ended
 *           (app/src-tauri/src/helper.rs); paths "claude", "local", and a scripted stand-in only under a
 *           shot or a walk (or MULTIPHYSICS_ASSISTANT_STUBS=1)
 *   dev     the dev bridge (bridge/vite-bridge.ts, /assistant/*): the scripted stand-ins ONLY
 *           ("perfect", "careless", "replay"); it refuses "claude" and "local"
 *
 * Errors come back as keyed strings (assistant.key.missing, assistant.local.not_this_computer, ...): a
 * HostError carries the key; the panel has a line for each in both languages.
 */

export type HelperPath = "claude" | "local" | "perfect" | "careless" | "replay";

export interface HelperHost {
  readonly kind: "tauri" | "dev" | "fake";
  start(path: HelperPath, model?: string | null, endpoint?: string | null): Promise<void>;
  send(obj: object): Promise<void>;
  onLine(cb: (line: string) => void): () => void;
  onEnded(cb: () => void): () => void;
  running(): Promise<boolean>;
  stop(): Promise<void>;
}

/** a keyed failure (the shell's or the bridge's string) */
export class HostError extends Error {
  constructor(public readonly key: string) {
    super(key);
    this.name = "HostError";
  }
}

const keyOf = (e: unknown): string => {
  const s = typeof e === "string" ? e : e instanceof Error ? e.message : String(e ?? "");
  return /^[a-z][a-z0-9_.]+$/.test(s) ? s : "assistant.helper.start";
};

const isTauri = () => typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

/* ---------------------------------------------------------------- the shell */

function tauriHost(): HelperHost {
  const lines = new Set<(l: string) => void>();
  const ends = new Set<() => void>();
  let wired: Promise<void> | null = null;
  const wire = () =>
    (wired ??= import("@tauri-apps/api/event").then(async ({ listen }) => {
      await listen<string>("assistant-line", (e) => lines.forEach((f) => f(String(e.payload))));
      await listen("assistant-ended", () => ends.forEach((f) => f()));
    }));
  const invoke = async <T>(cmd: string, args?: Record<string, unknown>): Promise<T> => {
    const { invoke: inv } = await import("@tauri-apps/api/core");
    try {
      return await inv<T>(cmd, args);
    } catch (e) {
      throw new HostError(keyOf(e));
    }
  };
  return {
    kind: "tauri",
    async start(path, model, endpoint) {
      await wire();
      await invoke("assistant_start", { path, model: model ?? null, endpoint: endpoint ?? null });
    },
    async send(obj) {
      await invoke("assistant_send", { line: JSON.stringify(obj) });
    },
    onLine(cb) {
      lines.add(cb);
      void wire();
      return () => lines.delete(cb);
    },
    onEnded(cb) {
      ends.add(cb);
      void wire();
      return () => ends.delete(cb);
    },
    running: () => invoke<boolean>("assistant_running"),
    stop: () => invoke<void>("assistant_stop"),
  };
}

/* ---------------------------------------------------------------- the dev bridge */

function devHost(): HelperHost {
  const lines = new Set<(l: string) => void>();
  const ends = new Set<() => void>();
  let source: EventSource | null = null;
  const listen = () => {
    if (source) return;
    source = new EventSource("/assistant/events");
    source.onmessage = (e) => {
      try {
        const ev = JSON.parse(e.data) as { type: string; line?: string };
        if (ev.type === "line" && ev.line) lines.forEach((f) => f(ev.line!));
        else if (ev.type === "ended") ends.forEach((f) => f());
      } catch {
        /* a line that is not ours */
      }
    };
  };
  const post = async (url: string, body?: object) => {
    const r = await fetch(url, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body ?? {}) });
    const j = (await r.json().catch(() => ({}))) as { ok?: boolean; error?: string; running?: boolean };
    if (!r.ok || j.error) throw new HostError(keyOf(j.error ?? "assistant.helper.start"));
    return j;
  };
  return {
    kind: "dev",
    async start(path, model, endpoint) {
      listen();
      await post("/assistant/start", { path, model: model ?? null, endpoint: endpoint ?? null });
    },
    async send(obj) {
      await post("/assistant/send", { line: JSON.stringify(obj) });
    },
    onLine(cb) {
      lines.add(cb);
      listen();
      return () => lines.delete(cb);
    },
    onEnded(cb) {
      ends.add(cb);
      listen();
      return () => ends.delete(cb);
    },
    running: async () => !!(await post("/assistant/running")).running,
    stop: async () => {
      await post("/assistant/stop").catch(() => undefined);
    },
  };
}

let chosen: HelperHost | null | undefined;

/** the shell in the desktop app, the dev bridge in a development page, none in a built page outside the shell */
export function helperHost(): HelperHost | null {
  if (chosen !== undefined) return chosen;
  chosen = isTauri() ? tauriHost() : import.meta.env.DEV ? devHost() : null;
  return chosen;
}

/** tests: a host of their own (a recorded wire) */
export function setHelperHost(h: HelperHost | null) {
  chosen = h;
}

export const inShell = isTauri;

/* ---------------------------------------------------------------- the key (the shell only) */

/** whether a key is stored (the key itself never comes back) */
export async function keyStatus(): Promise<boolean | null> {
  if (!isTauri()) return null;
  const { invoke } = await import("@tauri-apps/api/core");
  return invoke<boolean>("assistant_key_status").catch(() => null);
}

/** store the key the person typed; the caller clears its input at once */
export async function keySet(key: string): Promise<void> {
  const { invoke } = await import("@tauri-apps/api/core");
  try {
    await invoke("assistant_key_set", { key });
  } catch (e) {
    throw new HostError(keyOf(e));
  }
}

export async function keyClear(): Promise<boolean> {
  const { invoke } = await import("@tauri-apps/api/core");
  return invoke<boolean>("assistant_key_clear").catch(() => false);
}
