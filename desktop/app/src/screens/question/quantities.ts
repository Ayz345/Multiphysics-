/**
 * The catalogue's quantities, read once (catalog.goal_quantities): each one's
 * catalogue unit and display units, and the help sentence. A quantity is NAMED
 * by the app's own table (i18n/quantities.ts: quantityName), never by the help
 * sentence ("How hot each body is") nor the raw id; the id stays in the Detail
 * drawer.
 */
import { useEffect, useState } from "react";
import { api, type Locale, type Txt } from "../../api";
import { loadQuantityNames, quantityName } from "../../i18n/quantities";
import type { DisplayUnit } from "./units";

export interface QuantityInfo {
  name: string;
  unit: string;
  label: Txt | null;
  help: Txt | null;
  display_units: DisplayUnit[];
}

let table: Map<string, QuantityInfo> | null = null;
let loading: Promise<Map<string, QuantityInfo>> | null = null;
const listeners = new Set<() => void>();

export function loadQuantities(): Promise<Map<string, QuantityInfo>> {
  if (table) return Promise.resolve(table);
  loading ??= api
    .call<{ groups: { quantities: QuantityInfo[] }[]; not_reachable_here?: QuantityInfo[] }>("catalog.goal_quantities")
    .then((r) => {
      const m = new Map<string, QuantityInfo>();
      for (const g of r.groups) for (const q of g.quantities) m.set(q.name, q);
      for (const q of r.not_reachable_here ?? []) if (!m.has(q.name)) m.set(q.name, q);
      table = m;
      for (const f of listeners) f();
      return m;
    })
    .catch((e) => {
      loading = null;
      throw e;
    });
  return loading;
}

/** re-render when the units (and the service's names, for a quantity the app has no name for) arrive */
export function useQuantities(): Map<string, QuantityInfo> | null {
  const [, bump] = useState(0);
  useEffect(() => {
    const f = () => bump((n) => n + 1);
    listeners.add(f);
    void loadQuantities().catch(() => undefined);
    void loadQuantityNames().then(f);
    return () => void listeners.delete(f);
  }, []);
  return table;
}

/** a quantity's name in the person's language ("Von Mises stress" for stress_vm) */
export function labelOf(name: string | null | undefined, locale: Locale): string {
  return quantityName(name, locale);
}

export function unitsOf(name: string | null | undefined): DisplayUnit[] {
  return (name && table?.get(name)?.display_units) || [];
}
