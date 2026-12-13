/** Fine-line drawings for the shape tiles. */
export function ShapeDrawing({ shape }: { shape: string }) {
  const common = {
    width: 72,
    height: 52,
    viewBox: "0 0 72 52",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.15,
    strokeLinejoin: "round" as const,
    strokeLinecap: "round" as const,
    "aria-hidden": true,
  };
  switch (shape) {
    case "box":
      return (
        <svg {...common}>
          <path d="M18 18 L36 10 L56 17 L38 25 Z" />
          <path d="M18 18 L18 38 L38 46 L38 25" />
          <path d="M38 46 L56 37 L56 17" />
          <path d="M18 38 L36 30 L56 37" strokeOpacity="0.28" strokeDasharray="2 2.5" />
          <path d="M36 10 L36 30" strokeOpacity="0.28" strokeDasharray="2 2.5" />
        </svg>
      );
    case "tube":
      return (
        <svg {...common}>
          <ellipse cx="36" cy="12" rx="17" ry="5.5" />
          <ellipse cx="36" cy="12" rx="8" ry="2.6" />
          <path d="M19 12 L19 40" />
          <path d="M53 12 L53 40" />
          <path d="M19 40 A17 5.5 0 0 0 53 40" />
          <path d="M19 40 A17 5.5 0 0 1 53 40" strokeOpacity="0.28" strokeDasharray="2 2.5" />
          <path d="M28 12.6 L28 38" strokeOpacity="0.28" strokeDasharray="2 2.5" />
          <path d="M44 12.6 L44 38" strokeOpacity="0.28" strokeDasharray="2 2.5" />
        </svg>
      );
    case "sphere":
      return (
        <svg {...common}>
          <circle cx="36" cy="26" r="19" />
          <path d="M17 26 A19 6 0 0 0 55 26" />
          <path d="M17 26 A19 6 0 0 1 55 26" strokeOpacity="0.28" strokeDasharray="2 2.5" />
          <circle cx="36" cy="26" r="9" strokeOpacity="0.4" strokeDasharray="2 2.5" />
        </svg>
      );
    case "layered":
      return (
        <svg {...common}>
          <path d="M12 42 A24 24 0 0 1 60 42" />
          <path d="M20 42 A16 16 0 0 1 52 42" />
          <path d="M27 42 A9 9 0 0 1 45 42" />
          <path d="M8 42 L64 42" strokeOpacity="0.35" />
        </svg>
      );
    case "file":
    default:
      return (
        <svg {...common}>
          <path d="M24 7 L42 7 L50 15 L50 45 L24 45 Z" />
          <path d="M42 7 L42 15 L50 15" />
          <path d="M30 37 L37 24 L44 37 Z" strokeOpacity="0.6" />
          <path d="M37 24 L37 33 L30 37 M37 33 L44 37" strokeOpacity="0.35" />
        </svg>
      );
  }
}
