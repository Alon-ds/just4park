/**
 * just4park — Mobile Design Tokens
 *
 * Visual language: clean white, Uber-inspired black/white primary interface,
 * Apple Maps cartography, elegant typography, minimal color.
 *
 * Grid: 8pt — all spacing values divisible by 4 or 8.
 * Typography: 4 sizes, 2 weights max per screen.
 * Color: 60% neutral white / 30% dark text / 10% accent (black CTAs, status).
 */

export const colors = {
  // Base surfaces
  bg: "#FFFFFF",
  bgSecondary: "#FAFAFA",
  surface: "#FFFFFF",
  surfaceRaised: "#F5F5F5",

  // Text (opacity hierarchy, per 60/30/10)
  text: "#0A0A0A",
  textSecondary: "#5A5F66",
  textTertiary: "#8A8F96",
  textOnDark: "#FFFFFF",

  // Borders — hairlines
  border: "#EDEEEF",
  borderStrong: "#DCDEE1",
  divider: "#F0F1F2",

  // Primary (Uber-style black CTA)
  primary: "#0A0A0A",
  primaryPress: "#1F2227",
  primaryOnText: "#FFFFFF",
  accentSoft: "rgba(10, 10, 10, 0.05)",

  // Parking availability (from spec)
  available: "#25965D",
  limited: "#E8B53C",
  almostFull: "#E58A39",
  full: "#D94C4C",
  unknown: "#929AA4",
  closed: "#4A4F55",

  // Map colors (Apple-inspired, from spec)
  mapLand: "#F5F4F0",
  mapRoad: "#FFFFFF",
  mapBuilding: "#E3E1DD",
  mapPark: "#E4E9DF",
  mapWater: "#C6DFED",
  mapLabel: "#697480",
  mapRoute: "#007AFF",

  // Semantic
  success: "#25965D",
  warning: "#E8B53C",
  danger: "#D94C4C",
  info: "#007AFF",

  // Overlay
  overlay: "rgba(10, 10, 10, 0.45)",
  overlaySoft: "rgba(10, 10, 10, 0.08)",
} as const;

/** 8-point grid. Access as space[0]..space[12]. */
export const space = [0, 4, 8, 12, 16, 20, 24, 32, 40, 48, 64, 80, 96] as const;

export const radius = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 24,
  pill: 999,
} as const;

/** Type scale — 4 sizes, 2 weights (regular 400, semibold 600). */
export const type = {
  display: { size: 32, line: 38, weight: "600" as const, letter: -0.5 },
  title:   { size: 22, line: 28, weight: "600" as const, letter: -0.2 },
  body:    { size: 16, line: 22, weight: "400" as const, letter: 0 },
  label:   { size: 14, line: 18, weight: "500" as const, letter: 0 },
  caption: { size: 12, line: 16, weight: "400" as const, letter: 0.1 },
  // Tabular numbers for prices/stats
  numeric: { size: 24, line: 28, weight: "600" as const, letter: -0.2, variant: "tabular-nums" as const },
};

export const shadow = {
  // Soft tinted shadows (never pure black; match base)
  card: {
    shadowColor: "#0A0A0A",
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.06,
    shadowRadius: 12,
    elevation: 2,
  },
  floating: {
    shadowColor: "#0A0A0A",
    shadowOffset: { width: 0, height: 8 },
    shadowOpacity: 0.12,
    shadowRadius: 24,
    elevation: 8,
  },
  sheet: {
    shadowColor: "#0A0A0A",
    shadowOffset: { width: 0, height: -4 },
    shadowOpacity: 0.08,
    shadowRadius: 20,
    elevation: 12,
  },
} as const;

/** Minimum touch target per Apple HIG. */
export const touch = { minTarget: 44 } as const;

/** Map parking availability status -> marker color. */
export function statusColor(
  status: "AVAILABLE" | "LIMITED" | "ALMOST_FULL" | "FULL" | "UNKNOWN" | "CLOSED" | string
): string {
  switch (status) {
    case "AVAILABLE": return colors.available;
    case "LIMITED": return colors.limited;
    case "ALMOST_FULL": return colors.almostFull;
    case "FULL": return colors.full;
    case "CLOSED": return colors.closed;
    default: return colors.unknown;
  }
}
