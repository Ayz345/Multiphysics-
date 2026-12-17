/**
 * The one place the app gets its service from. Chosen at start:
 *   ?api=mock         the in-memory mock
 *   ?fixture=<name>   a read-only walk of protocol/fixtures/<name>.flow.json (dev)
 *   in the Tauri shell  the Rust bridge
 *   otherwise          the Vite dev bridge (the real service behind POST /rpc)
 */
import { Service } from "./service";
import { isTauri, type Transport } from "./transport";
import { bridgeTransport } from "./transports/bridge";
import { tauriTransport } from "./transports/tauri";
import { mockTransport } from "./transports/mock";
import { fixtureTransport } from "./transports/fixture";

function choose(): Transport {
  const q = typeof location !== "undefined" ? new URLSearchParams(location.search) : new URLSearchParams();
  if (q.get("api") === "mock") return mockTransport();
  const fx = q.get("fixture");
  if (fx) return fixtureTransport(fx);
  if (isTauri()) return tauriTransport();
  return bridgeTransport();
}

export const api = new Service(choose());
export * from "./types";
export type { AddBody, BodyChanges } from "./service";
