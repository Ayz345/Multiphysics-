/** The desktop shell: Rust runs the service as a child process (src-tauri/src/bridge.rs). */
import { ServiceError } from "../types";
import { unwrap, type Transport } from "../transport";

export function tauriTransport(): Transport {
  const core = import("@tauri-apps/api/core");
  const event = import("@tauri-apps/api/event");
  const sub = (name: string, fn: (payload: unknown) => void) => {
    let off: (() => void) | null = null;
    let dead = false;
    void event.then(({ listen }) =>
      listen(name, (e) => fn(e.payload)).then((u) => {
        if (dead) u();
        else off = u;
      }),
    );
    return () => {
      dead = true;
      off?.();
    };
  };

  return {
    kind: "tauri",
    async call(method, params) {
      const { invoke } = await core;
      let res: unknown;
      try {
        res = await invoke("rpc", { method, params: params ?? {} });
      } catch (e) {
        throw new ServiceError(String(e), method);
      }
      return unwrap(method, res as never);
    },
    onLog: (fn) => sub("service-log", (p) => fn(String(p))),
    onRestart: (fn) => sub("service-restarted", () => fn()),
    async draftsDir() {
      const { invoke } = await core;
      return invoke<string>("drafts_dir");
    },
    async pickOpen(what) {
      const { open } = await import("@tauri-apps/plugin-dialog");
      const filters = what ? [{ name: what.name, extensions: what.extensions }, { name: "*", extensions: ["*"] }] : [{ name: "Study", extensions: ["json"] }];
      const r = await open({ multiple: false, directory: false, title: what?.title, filters });
      return typeof r === "string" ? r : null;
    },
    async pickSave(suggested, what) {
      const { save } = await import("@tauri-apps/plugin-dialog");
      return (await save({ defaultPath: suggested, title: what?.title, filters: what ? what.kinds : [{ name: "Study", extensions: ["json"] }] })) ?? null;
    },
    async pickFolder(suggested, title) {
      const { open } = await import("@tauri-apps/plugin-dialog");
      const r = await open({ multiple: false, directory: true, defaultPath: suggested, title });
      return typeof r === "string" ? r : null;
    },
  };
}
