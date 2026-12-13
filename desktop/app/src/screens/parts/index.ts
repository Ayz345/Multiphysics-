import type { ScreenDef } from "../types";
import { PartScreen } from "./PartScreen";
import { PART_CURSOR } from "./store";

export const screens: ScreenDef[] = [{ key: "part", match: (cursor) => cursor === PART_CURSOR, component: PartScreen }];
