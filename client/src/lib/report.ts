import { friction } from "../components/Influence";
import { type Body, type Angle, type BirthInput, OBJECTIVES, type Objective, type RankedCity } from "./types";
import { OBJECTIVE_BLURBS, OBJECTIVE_NAMES, TIER_NAMES, formatDate, formatKm, lineName, percentileSentence } from "./format";

// What goes in the shareable report, decided here so it can be tested without drawing anything.

export const PLACES_PER_GOAL = 5;

export interface ReportPlace {
  rank: number;
  name: string;
  latitude: number;
  longitude: number;
  strength: string;
  percentile: number;
  lines: { body: Body; angle: Angle; text: string }[];
  watch: string | null;
}

export interface Report {
  /** Empty if the person didn't give one. */
  name: string;
  /** Null unless the person asked for their birth details to be in the file. */
  birth: string | null;
  goals: { objective: Objective; title: string; blurb: string; places: ReportPlace[] }[];
}

export function buildReport(
  top: Record<Objective, RankedCity[]>,
  profile: BirthInput,
  includeBirth: boolean,
  name = "",
): Report {
  return {
    name,
    birth: includeBirth
      ? `Born ${formatDate(profile.birth_date)} at ${profile.birth_time.slice(0, 5)} in ${profile.place_name}`
      : null,
    goals: OBJECTIVES.map((objective) => ({
      objective,
      title: OBJECTIVE_NAMES[objective],
      blurb: OBJECTIVE_BLURBS[objective],
      places: top[objective].slice(0, PLACES_PER_GOAL).map(({ rank, analysis }) => {
        const result = analysis.objectives[objective];
        const watch = friction(result.score.contributions);
        const { place } = analysis;
        return {
          rank,
          name: place.country_code ? `${place.name}, ${place.country_code}` : place.name,
          latitude: place.latitude,
          longitude: place.longitude,
          strength: TIER_NAMES[result.tier] ?? result.tier,
          percentile: result.affinity_percentile,
          lines: result.score.contributions
            .filter((c) => c.valence === "supportive" && c.contribution >= 0.03)
            .slice(0, 2)
            .map((c) => ({
              body: c.body,
              angle: c.angle,
              text: `${lineName(c.body, c.angle)}, ${formatKm(c.distance_km)}: ${c.theme}`,
            })),
          watch: watch ? `Watch for ${lineName(watch.body, watch.angle)} at ${formatKm(watch.distance_km)}` : null,
        };
      }),
    })),
  };
}

export const reportSummary = (place: ReportPlace): string =>
  `${place.strength}. ${percentileSentence(place.percentile)}`;
