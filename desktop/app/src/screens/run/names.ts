/**
 * Quantities by their short name (catalog.quantity_names: the catalogue's own
 * words, else the id with spaces), cached for the window. A screen asks for
 * the ids it shows; until the names arrive, the id with spaces stands in.
 */
import { useEffect, useState, useSyncExternalStore } from "react";
import { api } from "../../api";
import { currentQuantityLocale, quantityName } from "../../i18n/quantities";

const names = new Map<string, string>();
const asked = new Set<string>();
const subs = new Set<() => void>();
let version = 0;

function notify() {
  version++;
  subs.forEach((f) => f());
}

/** the short name of a quantity id (the id with spaces until it is known) */
export function qname(id: string): string {
  // the app's own EN/TR table first (i18n/quantities), the service's name after
  return quantityName(id, currentQuantityLocale(), "inside") || (names.get(id) ?? id.replace(/_/g, " "));
}

/** ask once for these ids; re-renders when their names arrive */
export function useQuantityNames(ids: string[]): (id: string) => string {
  useSyncExternalStore(
    (f) => {
      subs.add(f);
      return () => subs.delete(f);
    },
    () => version,
  );
  const key = [...new Set(ids)].sort().join("|");
  const [, setTick] = useState(0);
  useEffect(() => {
    const missing = key.split("|").filter((id) => id && !asked.has(id));
    if (!missing.length) return;
    missing.forEach((id) => asked.add(id));
    api.call<{ quantities: { id: string; name: string }[] }>("catalog.quantity_names", { ids: missing }).then(
      (r) => {
        for (const q of r.quantities ?? []) if (q.name) names.set(q.id, q.name);
        notify();
        setTick((n) => n + 1);
      },
      () => undefined,
    );
  }, [key]);
  return qname;
}
