/**
 * The service's own captured answers (protocol/fixtures/examples/<method>.json,
 * each {request, response}), served read-only by the dev bridge. The mock and
 * the fixture walk answer from them for every method they do not speak
 * themselves (catalog.quantity_names, result.open with its forms and all_data,
 * result.series, model.*, machine.check ...), so ?api=mock and ?fixture= walks
 * reach every screen. A method with no capture fails as it did before.
 */
import { ServiceError } from "../types";

const cache = new Map<string, Promise<unknown>>();

export function exampleResult(method: string): Promise<unknown> {
  let p = cache.get(method);
  if (!p) {
    p = fetch(`/fixtures/examples/${encodeURIComponent(method)}.json`).then(async (r) => {
      if (!r.ok) throw new ServiceError(`No capture of ${method} to answer from.`, method, -32601);
      const body = (await r.json()) as { response?: { result?: unknown; error?: { message?: string } } };
      if (body.response?.error) throw new ServiceError(body.response.error.message ?? `${method} failed in its capture.`, method);
      return body.response?.result ?? null;
    });
    p.catch(() => cache.delete(method));
    cache.set(method, p);
  }
  return p.then((x) => structuredClone(x));
}
