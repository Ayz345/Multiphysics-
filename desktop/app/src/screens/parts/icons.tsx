/** The part screen's drawings: one 20 px line set (the mockup's). */
const PATHS = {
  box: "M10 2.5 17 6v8l-7 3.5L3 14V6zM3 6l7 3.5L17 6M10 9.5v8",
  cylinder: "M4 5a6 2.5 0 1 0 12 0a6 2.5 0 1 0-12 0M4 5v10c0 1.4 2.7 2.5 6 2.5s6-1.1 6-2.5V5",
  tube: "M4 5a6 2.5 0 1 0 12 0a6 2.5 0 1 0-12 0M7.2 5a2.8 1.1 0 1 0 5.6 0a2.8 1.1 0 1 0-5.6 0M4 5v10c0 1.4 2.7 2.5 6 2.5s6-1.1 6-2.5V5",
  sphere: "M3 10a7 7 0 1 0 14 0a7 7 0 1 0-14 0M3 10c0 1.6 3.1 2.8 7 2.8s7-1.2 7-2.8",
  fuse: "M3 3h9v5h5v9H8v-5H3z",
  cut: "M3 3h9v5H8v4H3zM12 8h5v2M17 12v5h-2M13 17H8v-2",
  common: "M8 8h4v4H8zM8 12H3V3h9v5M12 8h5v9H8v-5",
  row: "M2.5 7h3v6h-3zM8.5 7h3v6h-3zM14.5 7h3v6h-3z",
  ring: "M8.1 3.6a1.9 1.9 0 1 0 3.8 0a1.9 1.9 0 1 0-3.8 0M14.1 13.4a1.9 1.9 0 1 0 3.8 0a1.9 1.9 0 1 0-3.8 0M2.1 13.4a1.9 1.9 0 1 0 3.8 0a1.9 1.9 0 1 0-3.8 0M13 4.5a7 7 0 0 1 3.7 6M13.4 15.8a7 7 0 0 1-6.8 0M3.3 10.5A7 7 0 0 1 7 4.5",
  mirror: "M10 2.5v3M10 7.5v3M10 12.5v3M7 5v10H2.5zM13 5v10h4.5z",
  file: "M5 2.5h6l4 4v11H5zM11 2.5v4h4",
  sketch: "M3 17l1-4L14 3l3 3L7 16zM12 5l3 3",
  extrude: "M3 13l7 3.5 7-3.5M3 13l7-3 7 3M10 10V3M10 3 7.8 5.2M10 3l2.2 2.2",
  revolve: "M10 2.5v3M10 8v4M10 14.5v3M12 5h4v8h-4M4 8.5c0 2 2 3 5 3M9 11.5l-2-1.4M9 11.5l-1.6 1.8",
  fillet: "M3 17V10a7 7 0 0 1 7-7h7",
  chamfer: "M3 17v-8l6-6h8",
  pick: "M5 3l10 7-4.6.9L8 15.5z",
  face: "M10 2.5 17 6v8l-7 3.5L3 14V6zM3 6l7 3.5L17 6",
  move: "M10 2v16M2 10h16M10 2 8 4.2M10 2l2 2.2M10 18l-2-2.2M10 18l2-2.2M2 10l2.2-2M2 10l2.2 2M18 10l-2.2-2M18 10l-2.2 2",
  turn: "M16.5 10a6.5 6.5 0 1 1-2-4.7M16.5 2.5v3.4h-3.4",
  size: "M4 16 16 4M11.5 4H16v4.5M8.5 16H4v-4.5",
  measure: "M2.5 13 13 2.5l4.5 4.5L7 17.5zM6 9.5l2 2M9 6.5l2 2M12 3.5l2 2",
  snap: "M3 7h14M3 13h14M7 3v14M13 3v14",
  undo: "M7.5 4 3.5 8l4 4M4 8h8a4.5 4.5 0 0 1 0 9H9",
  redo: "M12.5 4l4 4-4 4M16 8H8a4.5 4.5 0 0 0 0 9h3",
  fit: "M3 7V3h4M13 3h4v4M17 13v4h-4M7 17H3v-4M8 8h4v4H8z",
  section: "M10 2.5 17 6v8l-7 3.5M10 2.5v15L3 14V6z",
  clear: "M3 10a7 7 0 1 0 14 0a7 7 0 1 0-14 0M10 3v14M10 7l5-2M10 11l7-2M10 15l5-2",
  centreX: "M10 2.5v15M4 7h12v6H4z",
  centreY: "M2.5 10h15M7 4h6v12H7z",
  remove: "M4 6h12M8 6V3.5h4V6M6 6l.7 10.5h6.6L14 6",
  line: "M4 16 16 4M2.5 16a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0M14.5 4a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0",
  arc: "M4 15A11 11 0 0 1 15 4M2.5 15.5a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0M14 4a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0",
  rect: "M3.5 5.5h13v9h-13z",
  circle: "M3.4 10a6.6 6.6 0 1 0 13.2 0a6.6 6.6 0 1 0-13.2 0M9.3 10a.7.7 0 1 0 1.4 0a.7.7 0 1 0-1.4 0",
  parallel: "M4 17 9 3M8 17l5-14M12 17l5-14",
  export: "M10 12.5V2.5M10 2.5 6.8 5.7M10 2.5l3.2 3.2M5.5 9H3.5v8.5h13V9h-2",
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.35" strokeLinejoin="round" strokeLinecap="round" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}
