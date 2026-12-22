// Mirrors the backend's response models (src/astrolocator/servers/astrocartography/schemas.py and friends).

export type Objective = "career" | "love" | "home" | "growth";
export const OBJECTIVES: Objective[] = ["career", "love", "home", "growth"];

export type Body =
  | "sun" | "moon" | "mercury" | "venus" | "mars"
  | "jupiter" | "saturn" | "uranus" | "neptune" | "pluto";
export const BODIES: Body[] = [
  "sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune", "pluto",
];
export type Angle = "AC" | "DC" | "MC" | "IC";
export const ANGLES: Angle[] = ["MC", "IC", "AC", "DC"];
export type Valence = "supportive" | "challenging";

export interface BirthInput {
  birth_date: string; // YYYY-MM-DD
  birth_time: string; // HH:MM:SS
  place_name: string;
  latitude: number;
  longitude: number;
  timezone?: string | null;
  utc_offset_minutes?: number | null;
  fold?: 0 | 1 | null;
  time_accuracy: "exact" | "approximate";
  approx_window_minutes?: number | null;
}

export interface BirthWarning {
  code: string;
  message: string;
}

export interface ResolvedBirth {
  utc: string;
  timezone: string | null;
  timezone_source: string;
  utc_offset_seconds: number;
  warnings: BirthWarning[];
}

export interface PlanetaryLine {
  body: Body;
  angle: Angle;
  right_ascension_deg: number;
  declination_deg: number;
  max_abs_latitude_deg: number;
}

export interface Chart {
  chart_id: string;
  utc: string;
  gast_deg: number;
  lines: PlanetaryLine[];
}

export interface GeoJsonFeature {
  type: "Feature";
  properties: { body: Body; angle: Angle; max_abs_latitude_deg: number };
  geometry: { type: "MultiLineString"; coordinates: [number, number][][] };
}
export interface GeoJsonCollection {
  type: "FeatureCollection";
  features: GeoJsonFeature[];
}

export interface ChartResponse {
  birth: ResolvedBirth;
  chart: Chart;
  geojson: GeoJsonCollection;
}

export interface Contribution {
  evidence_id: string;
  rule_id: string;
  body: Body;
  angle: Angle;
  valence: Valence;
  theme: string;
  weight: number;
  distance_km: number;
  closest_point_latitude: number;
  closest_point_longitude: number;
  contribution: number;
}

export interface ObjectiveScore {
  objective: Objective;
  affinity: number;
  friction: number;
  net: number;
  contributions: Contribution[];
}

export interface ObjectiveResult {
  score: ObjectiveScore;
  affinity_percentile: number;
  net_percentile: number;
  tier: string;
}

export interface PlaceRef {
  key: string;
  name: string;
  country_code: string | null;
  latitude: number;
  longitude: number;
  in_reference_set: boolean;
}

export interface Proximity {
  body: Body;
  angle: Angle;
  distance_km: number;
  closest_point_latitude: number;
  closest_point_longitude: number;
  is_within_preferred_range: boolean;
}

export interface PlaceAnalysis {
  chart_id: string;
  framework_version: string;
  framework_hash: string;
  place: PlaceRef;
  objectives: Record<Objective, ObjectiveResult>;
  proximities: Proximity[];
}

export interface RankedCity {
  rank: number;
  sort_value: number;
  analysis: PlaceAnalysis;
}

export interface ParetoPoint {
  analysis: PlaceAnalysis;
  net: Record<string, number>;
}

export interface RecommendResponse {
  birth: ResolvedBirth;
  chart_id: string;
  mode: string;
  framework_version: string;
  framework_hash: string;
  ranked?: RankedCity[];
  pareto?: ParetoPoint[];
}

export interface City {
  id: string;
  name: string;
  country_code: string;
  latitude: number;
  longitude: number;
  population: number | null;
  timezone: string | null;
}

export interface GeocodedPlace {
  name: string;
  label: string;
  latitude: number;
  longitude: number;
  country_code: string | null;
  timezone: string | null;
  population: number | null;
}

export interface FrameworkRule {
  id: string;
  objective: Objective;
  body: Body;
  angle: Angle;
  valence: Valence;
  weight: number;
  theme: string;
}

export interface Framework {
  version: string;
  hash: string;
  status: string;
  decay: { kind: string; lambda_km: number };
  objectives: Record<Objective, { label: string }>;
  rules: FrameworkRule[];
  tiers: { name: string; min_percentile: number }[];
}

export interface UtcCandidate {
  fold: 0 | 1;
  utc: string;
  utc_offset_seconds: number;
}

export interface StabilityReport {
  objective: Objective;
  top_n: number;
  samples: number;
  window_minutes: number;
  mean_overlap: number;
  cities: {
    place_key: string;
    name: string;
    appearances: number;
    samples: number;
    best_rank: number;
    worst_rank: number;
  }[];
}

export interface EvidenceItem {
  n: number;
  id: string;
  label: string;
  detail: string;
}

export interface ChatResponse {
  reply: string;
  evidence: EvidenceItem[];
  a2ui: Record<string, unknown>[];
  grounded: boolean;
  /** Set when the assistant was asked for the PDF report. */
  download?: { include_birth_details: boolean } | null;
}
