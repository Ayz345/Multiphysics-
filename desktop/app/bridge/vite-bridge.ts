/**
 * Dev bridge: a Vite dev-server plugin that starts the real Python service and
 * serves it to the browser, so the app in a plain browser (and the headless
 * screenshot script) runs against the same service the Tauri shell uses.
 *
 *   POST /rpc              {method, params} -> the JSON-RPC response object
 *   GET  /rpc/env          {documents, drafts, config}  (drafts: config "drafts", else Documents/Multiphysics/studies;
 *                          a page can override it with ?drafts=<folder> for test runs)
 *   GET  /rpc/events       server-sent events: {type: "log"|"restarted", line?}
 *   GET  /fixtures/<file>  protocol/fixtures, read-only (dev only)
 *   POST /assistant/start  {path}: the assistant's helper (assistant/helper_main.py) with a scripted stand-in
 *                          ONLY ("perfect", "careless", "replay"; the set from MULTIPHYSICS_ASSISTANT_SET):
 *                          "claude" and "local" are refused here, they run in the desktop app's shell
 *   POST /assistant/send   {line}: one line of the wire to the helper;  /assistant/stop;  /assistant/running
 *   GET  /assistant/events server-sent events: {type: "line", line} | {type: "ended"}
 *
 * The child is started on the first request, restarted if it dies, and killed
 * when the dev server closes. Run workers the service starts are detached by
 * the service and are not touched.
 */
import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join, normalize, resolve } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import type { Plugin, ViteDevServer } from "vite";
import type { IncomingMessage, ServerResponse } from "node:http";

const appRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");

export interface BridgeConfig {
  python: string;
  service: string;
  args: string[];
  /** the drafts folder; default Documents/Multiphysics/studies */
  drafts?: string;
}

export function readConfig(): BridgeConfig {
  const defaults: BridgeConfig = {
    python: "python",
    service: resolve(appRoot, "../service/mpservice_main.py"),
    args: ["-I", "-B"],
  };
  const file = process.env.MULTIPHYSICS_CONFIG ?? join(appRoot, "multiphysics.config.json");
  if (!existsSync(file)) return defaults;
  try {
    const raw = JSON.parse(readFileSync(file, "utf8"));
    return { ...defaults, ...raw };
  } catch {
    return defaults;
  }
}

type Pending = { resolve: (v: unknown) => void; timer: NodeJS.Timeout };

class ServiceChild {
  private child: ChildProcessWithoutNullStreams | null = null;
  private pending = new Map<number, Pending>();
  private seq = 0;
  private listeners = new Set<(ev: object) => void>();
  private everStarted = false;
  private closing = false;

  constructor(private cfg: BridgeConfig) {}

  on(fn: (ev: object) => void) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  private emit(ev: object) {
    for (const fn of this.listeners) fn(ev);
  }

  private start() {
    const child = spawn(this.cfg.python, [...this.cfg.args, this.cfg.service], {
      stdio: ["pipe", "pipe", "pipe"],
      windowsHide: true,
      env: { ...process.env, PYTHONIOENCODING: "utf-8" },
    });
    this.child = child;
    const restarted = this.everStarted;
    this.everStarted = true;
    createInterface({ input: child.stdout }).on("line", (line) => {
      let msg: { id?: number } | null = null;
      try {
        msg = JSON.parse(line);
      } catch {
        this.emit({ type: "log", line: `[stdout, not JSON] ${line}` });
        return;
      }
      const p = msg && typeof msg.id === "number" ? this.pending.get(msg.id) : undefined;
      if (p) {
        clearTimeout(p.timer);
        this.pending.delete(msg!.id as number);
        p.resolve(msg);
      }
    });
    createInterface({ input: child.stderr }).on("line", (line) => {
      this.emit({ type: "log", line });
      if (process.env.BRIDGE_QUIET !== "1") console.log(`  ${line}`);
    });
    child.on("exit", (code) => {
      if (this.child === child) this.child = null;
      for (const [id, p] of this.pending) {
        clearTimeout(p.timer);
        p.resolve({ jsonrpc: "2.0", id, error: { code: -32603, message: `The service stopped (exit ${code}).` } });
      }
      this.pending.clear();
      if (!this.closing) this.emit({ type: "stopped", code });
    });
    if (restarted) this.emit({ type: "restarted" });
  }

  call(method: string, params: unknown, timeoutMs = 120_000): Promise<unknown> {
    if (!this.child) this.start();
    const id = ++this.seq;
    return new Promise((res) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        res({ jsonrpc: "2.0", id, error: { code: -32603, message: `No answer to ${method} within ${timeoutMs / 1000} s.` } });
      }, timeoutMs);
      this.pending.set(id, { resolve: res, timer });
      const req: Record<string, unknown> = { jsonrpc: "2.0", id, method };
      if (params && typeof params === "object" && Object.keys(params as object).length) req.params = params;
      this.child!.stdin.write(JSON.stringify(req) + "\n", "utf8");
    });
  }

  stop() {
    this.closing = true;
    const c = this.child;
    if (!c) return;
    try {
      c.stdin.end(); // the service ends at EOF
    } catch {
      /* ignore */
    }
    setTimeout(() => {
      if (c.exitCode === null) c.kill();
    }, 1500).unref();
  }
}

function body(req: IncomingMessage): Promise<string> {
  return new Promise((res, rej) => {
    const chunks: Buffer[] = [];
    req.on("data", (c: Buffer) => chunks.push(c));
    req.on("end", () => res(Buffer.concat(chunks).toString("utf8")));
    req.on("error", rej);
  });
}

function json(res: ServerResponse, status: number, value: unknown) {
  res.statusCode = status;
  res.setHeader("Content-Type", "application/json; charset=utf-8");
  res.end(JSON.stringify(value));
}

/**
 * The assistant's helper behind the dev page: stand-ins only. Its stderr is dropped (a traceback may hold
 * the person's words); its stdout lines go to the page as events.
 */
class HelperChild {
  private child: ChildProcessWithoutNullStreams | null = null;
  private listeners = new Set<(ev: object) => void>();
  constructor(private cfg: BridgeConfig) {}
  on(fn: (ev: object) => void) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }
  private emit(ev: object) {
    for (const fn of this.listeners) fn(ev);
  }
  start(path: string): string | null {
    if (path === "claude" || path === "local") return "assistant.dev.no_model";
    if (!["perfect", "careless", "replay"].includes(path)) return "assistant.path.unknown";
    const set = process.env.MULTIPHYSICS_ASSISTANT_SET;
    if ((path === "perfect" || path === "careless") && !(set && existsSync(set))) return "assistant.dev.no_set";
    this.stop();
    const script = resolve(appRoot, "../assistant/helper_main.py");
    const replay = process.env.MULTIPHYSICS_ASSISTANT_REPLAY;
    const args = [...this.cfg.args, script, "--provider", path, ...(set ? ["--set", set] : []), ...(path === "replay" && replay ? ["--replay", replay] : [])];
    let child: ChildProcessWithoutNullStreams;
    try {
      child = spawn(this.cfg.python, args, { env: { ...process.env, PYTHONIOENCODING: "utf-8", ANTHROPIC_API_KEY: "" }, stdio: ["pipe", "pipe", "pipe"] });
    } catch {
      return "assistant.helper.start";
    }
    this.child = child;
    createInterface({ input: child.stdout }).on("line", (line) => line.trim() && this.emit({ type: "line", line }));
    child.stderr.on("data", () => undefined);
    child.on("exit", () => {
      if (this.child === child) this.child = null;
      this.emit({ type: "ended" });
    });
    child.on("error", () => this.emit({ type: "ended" }));
    return null;
  }
  send(line: string): string | null {
    if (line.includes("\n") || line.includes("\r")) return "assistant.line.shape";
    if (!this.child || this.child.exitCode !== null) return "assistant.helper.not_running";
    this.child.stdin.write(line + "\n");
    return null;
  }
  running() {
    return !!this.child && this.child.exitCode === null;
  }
  stop() {
    const c = this.child;
    this.child = null;
    if (!c) return;
    try {
      c.stdin.write('{"type": "bye"}\n');
      c.stdin.end();
    } catch {
      /* gone */
    }
    setTimeout(() => c.exitCode === null && c.kill(), 1000);
  }
}

export function devBridge(): Plugin {
  let svc: ServiceChild | null = null;
  const documents = join(homedir(), "Documents");
  const fixtures = resolve(appRoot, "../protocol/fixtures");

  return {
    name: "multiphysics-dev-bridge",
    apply: "serve",
    configureServer(server: ViteDevServer) {
      const cfg = readConfig();
      svc = new ServiceChild(cfg);
      const s = svc;
      server.httpServer?.on("close", () => s.stop());
      process.on("exit", () => s.stop());
      const helper = new HelperChild(cfg);
      server.httpServer?.on("close", () => helper.stop());
      process.on("exit", () => helper.stop());

      server.middlewares.use(async (req, res, next) => {
        const url = req.url ?? "";
        try {
          if (url === "/rpc" && req.method === "POST") {
            const { method, params } = JSON.parse(await body(req));
            return json(res, 200, await s.call(String(method), params ?? {}));
          }
          if (url === "/rpc/env") return json(res, 200, { documents, drafts: cfg.drafts ?? join(documents, "Multiphysics", "studies"), config: cfg });
          if (url === "/rpc/events") {
            res.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-cache", Connection: "keep-alive" });
            res.write(": connected\n\n");
            const off = s.on((ev) => res.write(`data: ${JSON.stringify(ev)}\n\n`));
            req.on("close", () => off());
            return;
          }
          if (url === "/assistant/events") {
            res.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-cache", Connection: "keep-alive" });
            res.write(": connected\n\n");
            const off = helper.on((ev) => res.write(`data: ${JSON.stringify(ev)}\n\n`));
            req.on("close", () => off());
            return;
          }
          if (url.startsWith("/assistant/") && req.method === "POST") {
            const b = JSON.parse((await body(req)) || "{}") as { path?: string; line?: string };
            if (url === "/assistant/start") {
              const err = helper.start(String(b.path ?? ""));
              return json(res, err ? 400 : 200, err ? { error: err } : { ok: true });
            }
            if (url === "/assistant/send") {
              const err = helper.send(String(b.line ?? ""));
              return json(res, err ? 400 : 200, err ? { error: err } : { ok: true });
            }
            if (url === "/assistant/stop") {
              helper.stop();
              return json(res, 200, { ok: true });
            }
            if (url === "/assistant/running") return json(res, 200, { running: helper.running() });
          }
          if (url.startsWith("/fixtures/")) {
            const name = decodeURIComponent(url.slice("/fixtures/".length)).replace(/[^\w.\-/]/g, "");
            const file = normalize(join(fixtures, name));
            if (!file.startsWith(fixtures) || !existsSync(file)) return json(res, 404, { error: "no such fixture" });
            res.setHeader("Content-Type", "application/json; charset=utf-8");
            return res.end(readFileSync(file));
          }
        } catch (e) {
          return json(res, 500, { jsonrpc: "2.0", id: null, error: { code: -32603, message: String(e) } });
        }
        next();
      });
    },
  };
}
