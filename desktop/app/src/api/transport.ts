/**
 * How the app reaches the service. Four transports behind one interface:
 *   tauri   - the desktop shell: Rust runs the service as a child (invoke "rpc")
 *   bridge  - a plain browser on the Vite dev server: POST /rpc (bridge/vite-bridge.ts)
 *   mock    - in-memory, ?api=mock
 *   fixture - read-only walk of a captured flow, ?fixture=<name> (dev)
 */
import { Refused, ServiceError, type Json, type Txt } from "./types";

export type TransportKind = "tauri" | "bridge" | "mock" | "fixture";

export interface Transport {
  readonly kind: TransportKind;
  /** one JSON-RPC call; resolves to `result`, throws Refused or ServiceError */
  call(method: string, params?: Record<string, unknown>): Promise<unknown>;
  /** stderr lines of the service */
  onLog(fn: (line: string) => void): () => void;
  /** the service process was started again (the open study is gone from it) */
  onRestart(fn: () => void): () => void;
  /**
   * The drafts folder: where the app's own studies are saved, edited in place.
   * Documents/Multiphysics/studies unless the config file says otherwise ("drafts"),
   * $MULTIPHYSICS_DRAFTS (Tauri), or ?drafts=<folder> (dev bridge: test runs). null: nowhere (mock).
   */
  draftsDir(): Promise<string | null>;
  /** native open dialog for a study file; null when cancelled */
  /** a file to open: a study by default; `what` names another kind and its extensions */
  pickOpen(what?: { title: string; name: string; extensions: string[] }): Promise<string | null>;
  /** native save dialog; null when cancelled. A study by default; `what` names another kind (a part's file: its
   * kinds as filters, the first chosen) */
  pickSave(suggested: string, what?: { title: string; kinds: { name: string; extensions: string[] }[] }): Promise<string | null>;
  /** native folder dialog (a runs folder, where a report goes); null when cancelled */
  pickFolder(suggested?: string, title?: string): Promise<string | null>;
}

interface RpcResponse {
  result?: unknown;
  error?: { code: number; message: string; data?: { code?: string; text?: Txt; [k: string]: unknown } };
}

/** Turn a JSON-RPC response object into its result, or throw the right error. */
export function unwrap(method: string, res: RpcResponse): unknown {
  if (res && "error" in res && res.error) {
    const e = res.error;
    if (e.code === -32000 && e.data?.code) {
      const text: Txt = e.data.text ?? { key: null, text: e.message, source: "app" };
      throw new Refused(String(e.data.code), text, method, (e.data as Json) ?? null);
    }
    throw new ServiceError(e.message, method, e.code, (e.data as Json) ?? null);
  }
  return res?.result;
}

export function isTauri(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

export function joinPath(dir: string, ...parts: string[]): string {
  const sep = dir.includes("\\") ? "\\" : "/";
  return [dir.replace(/[\\/]+$/, ""), ...parts].join(sep);
}
