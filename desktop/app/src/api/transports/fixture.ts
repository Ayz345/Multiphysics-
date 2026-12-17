/**
 * A read-only walk through a captured flow (?fixture=new_study_3_resolved).
 * Every card is the service's own capture; answering just moves on. Used to
 * check that every card kind renders, without driving the service there.
 */
import { ServiceError, type Card, type Flow } from "../types";
import type { Transport } from "../transport";
import { exampleResult } from "./examples";

export function fixtureTransport(name: string): Transport {
  let flow: Promise<Flow> | null = null;
  const load = () => (flow ??= fetch(`/fixtures/${encodeURIComponent(name)}.flow.json`).then((r) => {
    if (!r.ok) throw new ServiceError(`No fixture ${name}.`, "fixture");
    return r.json();
  }));
  return {
    kind: "fixture",
    async call(method, p) {
      const f = await load();
      switch (method) {
        case "study.new":
          return { flow: f };
        case "study.open":
          return { path: p?.path ?? null, flow: f };
        case "flow.get":
          return f;
        case "flow.answer":
          return { flow: f };
        case "geometry.scene":
          return f.cards.find((c: Card) => c.id === "A2.parts")?.scene ?? { bodies: [], contacts: [], world: {} };
        case "study.save":
          return { path: p?.path };
        case "service.hello":
          return { service: "fixture", version: name, protocol: "mpservice/1", core: "-", python: "-", bytecode: false, probes: "none" };
        default:
          // everything else as the service answered it once (protocol/fixtures/examples): study.peek,
          // catalog.quantity_names, catalog.example_scene, result.open with its forms, run.list's headline
          return exampleResult(method).catch(() => {
            throw new ServiceError(`A fixture walk does not offer ${method}.`, method, -32601);
          });
      }
    },
    onLog: () => () => {},
    onRestart: () => () => {},
    draftsDir: async () => null,
    pickOpen: async () => null,
    pickSave: async () => null,
    pickFolder: async () => null,
  };
}
