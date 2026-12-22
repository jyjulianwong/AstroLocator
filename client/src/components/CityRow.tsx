import { Link } from "react-router-dom";
import { OBJECTIVE_NAMES, lineName, formatKm } from "../lib/format";
import type { Objective, PlaceAnalysis } from "../lib/types";
import { friction, influenceSummary, TierMeter } from "./Influence";

export function placeLink(analysis: PlaceAnalysis): string {
  const p = analysis.place;
  return p.in_reference_set
    ? `/city/${p.key}`
    : `/place?lat=${p.latitude}&lon=${p.longitude}&name=${encodeURIComponent(p.name)}`;
}

interface Props {
  rank: number;
  analysis: PlaceAnalysis;
  objective: Objective;
  selected?: boolean;
  onHover?: (key: string | null) => void;
  onToggleCompare?: (analysis: PlaceAnalysis) => void;
}

export function CityRow({ rank, analysis, objective, selected, onHover, onToggleCompare }: Props) {
  const result = analysis.objectives[objective];
  const watch = friction(result.score.contributions);
  return (
    <li
      className={`flex flex-wrap items-start gap-x-3 gap-y-2 py-3 transition-colors ${selected ? "bg-lagoon-wash/50" : ""}`}
      onMouseEnter={() => onHover?.(analysis.place.key)}
      onMouseLeave={() => onHover?.(null)}
      data-testid="city-row"
    >
      <span className="tabular w-8 shrink-0 pt-0.5 text-lg font-semibold text-ink-soft">{rank}</span>
      <div className="min-w-0 flex-1 basis-[12rem]">
        <Link to={placeLink(analysis)} className="text-lg font-semibold hover:text-lagoon-deep">
          {analysis.place.name}
          {analysis.place.country_code && (
            <span className="font-normal text-ink-soft">, {analysis.place.country_code}</span>
          )}
        </Link>
        <p className="font-serif text-ink-soft">{influenceSummary(result.score.contributions)}</p>
        {watch && (
          <p className="text-madder-deep">
            Watch for {lineName(watch.body, watch.angle)} at {formatKm(watch.distance_km)}
          </p>
        )}
        {onToggleCompare && (
          <button
            type="button"
            className="mt-1 py-1 text-left text-ink-soft underline decoration-rule underline-offset-2 hover:text-ink"
            onClick={() => onToggleCompare(analysis)}
          >
            Add {analysis.place.name} to comparison
          </button>
        )}
      </div>
      <div className="ml-11">
        <TierMeter result={result} />
      </div>
      <span className="sr-only">{OBJECTIVE_NAMES[objective]} ranking</span>
    </li>
  );
}
