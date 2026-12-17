/** The Vite dev bridge: the real service behind POST /rpc (bridge/vite-bridge.ts). */
import { ServiceError } from "../types";
import { unwrap, type Transport } from "../transport";

/**
 * Dev evidence only: `?slow=<card or method>:<ms>` holds that one answer (flow.answer of the card,
 * or any call of the method) back by ms, so a transition that a fast answer skips can be seen
 * (`?slow=C0.resolve:1800`: the model being built on a tiny study).
 */
function slowFor(method: string, params: unknown): number {
  const q = new URLSearchParams(location.search).get("slow");
  if (!q) return 0;
  const [what, ms] = q.split(":");
  const card = method === "flow.answer" && params && typeof params === "object" ? (params as { card?: string }).card : null;
  return what === method || (card && what === card) ? Number(ms) || 0 : 0;
}

export function bridgeTransport(): Transport {
  const logs = new Set<(l: string) => void>();
  const restarts = new Set<() => void>();
  let es: EventSource | null = null;
  const listen = () => {
    if (es || typeof EventSource === "undefined") return;
    es = new EventSource("/rpc/events");
    es.onmessage = (m) => {
      try {
        const ev = JSON.parse(m.data);
        if (ev.type === "log") logs.forEach((f) => f(ev.line));
        if (ev.type === "restarted") restarts.forEach((f) => f());
      } catch {
        /* ignore */
      }
    };
  };
  let env: Promise<{ documents: string | null; drafts: string | null }> | null = null;

  return {
    kind: "bridge",
    async call(method, params) {
      const hold = slowFor(method, params);
      if (hold > 0) await new Promise((r) => setTimeout(r, hold));
      let res: Response;
      try {
        res = await fetch("/rpc", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ method, params: params ?? {} }) });
      } catch (e) {
        throw new ServiceError(`The dev bridge is not reachable: ${String(e)}`, method);
      }
      if (!res.ok && res.status !== 500) throw new ServiceError(`The dev bridge answered ${res.status}.`, method);
      return unwrap(method, await res.json());
    },
    onLog(fn) {
      listen();
      logs.add(fn);
      return () => logs.delete(fn);
    },
    onRestart(fn) {
      listen();
      restarts.add(fn);
      return () => restarts.delete(fn);
    },
    async draftsDir() {
      // a test or screenshot run points the drafts elsewhere: ?drafts=<absolute folder>
      const q = new URLSearchParams(location.search).get("drafts");
      if (q) return q;
      env ??= fetch("/rpc/env").then((r) => r.json());
      return (await env).drafts;
    },
    // A plain browser has no file dialog that returns a path: ask for one.
    async pickOpen(what) {
      const p = window.prompt(what?.title ?? "Path of the study file to open");
      return p?.trim() || null;
    },
    async pickSave(suggested, what) {
      const p = window.prompt(what?.title ?? "Save the study as", suggested);
      return p?.trim() || null;
    },
    async pickFolder(suggested, title) {
      const p = window.prompt(title ?? "Folder", suggested ?? "");
      return p?.trim() || null;
    },
  };
}
