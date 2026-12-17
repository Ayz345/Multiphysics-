import type { ComponentType } from "react";
import type { Card, Flow } from "../api/types";

export interface ScreenProps {
  /** the card under the cursor; null on Home (no study open) */
  card: Card | null;
  flow: Flow | null;
}

export interface ScreenDef {
  /** screens with the same key are one mounted screen: their cards slide inside it */
  key: string;
  /** cursor is a card id, or "home" */
  match(cursor: string, card: Card | null): boolean;
  component: ComponentType<ScreenProps>;
}
