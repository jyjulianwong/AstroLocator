import type { Angle, Body, Objective } from "./types";

export const OBJECTIVE_NAMES: Record<Objective, string> = {
  career: "Career",
  love: "Love",
  home: "Home and family",
  growth: "Personal growth",
};

export const OBJECTIVE_BLURBS: Record<Objective, string> = {
  career: "Recognition, opportunity and professional momentum",
  love: "Romance and close partnership",
  home: "Belonging, family and emotional security",
  growth: "Identity, reinvention and self-discovery",
};

export const BODY_NAMES: Record<Body, string> = {
  sun: "Sun", moon: "Moon", mercury: "Mercury", venus: "Venus", mars: "Mars",
  jupiter: "Jupiter", saturn: "Saturn", uranus: "Uranus", neptune: "Neptune", pluto: "Pluto",
};

// Plain-language names for the four angles, with the astrological abbreviation in brackets.
export const ANGLE_NAMES: Record<Angle, string> = {
  MC: "Midheaven",
  IC: "Lower midheaven",
  AC: "Rising",
  DC: "Setting",
};

export const ANGLE_EXPLAINERS: Record<Angle, string> = {
  MC: "The planet is at its highest point overhead. Traditionally tied to career and public life.",
  IC: "The planet is at its lowest point, beneath your feet. Traditionally tied to home and roots.",
  AC: "The planet is rising on the eastern horizon. Traditionally tied to identity and how you come across.",
  DC: "The planet is setting on the western horizon. Traditionally tied to partnerships and relationships.",
};

export const lineName = (body: Body, angle: Angle): string =>
  `${BODY_NAMES[body]} ${ANGLE_NAMES[angle].toLowerCase()}`;

export const TIER_NAMES: Record<string, string> = {
  strong: "Strong",
  moderate: "Moderate",
  subtle: "Subtle",
  not_indicated: "Not indicated",
};

export function formatKm(km: number): string {
  if (km < 10) return `${km.toFixed(1)} km`;
  return `${Math.round(km).toLocaleString("en-GB")} km`;
}

/** Whole-number percentile, never claiming 0 or 100: no place is "better than everything". */
export const roundPercentile = (percentile: number): number =>
  Math.max(0, Math.min(99, Math.round(percentile)));

export function percentileSentence(percentile: number): string {
  const rounded = roundPercentile(percentile);
  return rounded < 1
    ? "Weaker than nearly every reference city"
    : `Stronger than ${rounded}% of reference cities`;
}

export function formatDate(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-GB", {
    day: "numeric", month: "long", year: "numeric", timeZone: "UTC",
  });
}

export const WINDOW_OPTIONS = [
  { minutes: 15, label: "Within 15 minutes" },
  { minutes: 30, label: "Within 30 minutes" },
  { minutes: 60, label: "Within an hour" },
  { minutes: 120, label: "Within two hours" },
];

// One hue per planet; chosen to stay distinguishable on the dark base map.
export const BODY_COLOURS: Record<Body, string> = {
  sun: "#FFC633", moon: "#D5DCEB", mercury: "#C9A06A", venus: "#FF7AB0", mars: "#FF5A48",
  jupiter: "#A98BFF", saturn: "#8FA8A0", uranus: "#3FD9F5", neptune: "#5C8CFF", pluto: "#D06A5C",
};

/** How far the Earth turns in the given number of minutes of birth time, in degrees of longitude. */
export const degreesForMinutes = (minutes: number): number => (minutes / 60) * 15;
