import { useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { CityRow } from "../components/CityRow";
import { GoalTabs } from "../components/GoalTabs";
import { LazyMap, type Waypoint } from "../components/LazyMap";
import { useAstro } from "../lib/AstroContext";
import { OBJECTIVE_BLURBS, OBJECTIVE_NAMES } from "../lib/format";
import { useRelevantLines } from "../lib/useRelevantLines";
import { OBJECTIVES, type Objective } from "../lib/types";

export function goalFromParams(params: URLSearchParams): Objective {
  const goal = params.get("goal") as Objective | null;
  return goal && OBJECTIVES.includes(goal) ? goal : "career";
}

export function Overview() {
  const { top, chart, name } = useAstro();
  const [params, setParams] = useSearchParams();
  const goal = goalFromParams(params);
  const navigate = useNavigate();
  const [hover, setHover] = useState<string | null>(null);
  const relevant = useRelevantLines(goal);
  const ranked = top?.[goal] ?? [];
  const shown = ranked.slice(0, 6);

  const waypoints: Waypoint[] = useMemo(
    () =>
      shown.map((r) => ({
        key: r.analysis.place.key,
        name: r.analysis.place.name,
        latitude: r.analysis.place.latitude,
        longitude: r.analysis.place.longitude,
      })),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [top, goal],
  );

  return (
    <div className="flex h-full flex-col overflow-y-auto short:landscape:flex-row short:landscape:overflow-hidden">
      <div className="h-[38%] min-h-[200px] shrink-0 border-b border-rule split:h-[44%] split:min-h-[240px] short:landscape:h-full short:landscape:w-1/2 short:landscape:border-r">
        <LazyMap
          label={`World map showing the best places for ${OBJECTIVE_NAMES[goal]}`}
          geojson={chart?.geojson ?? null}
          visible={relevant ?? undefined}
          waypoints={waypoints}
          selectedKey={hover}
          cooperative
          onSelect={(key) => navigate(`/city/${key}`)}
        />
      </div>
      <div className="space-y-4 p-4 short:landscape:w-1/2 short:landscape:overflow-y-auto">
        <div>
          <h2 className="text-xl">
            Where {name ? `${name}’s` : "your"} chart points for {OBJECTIVE_NAMES[goal].toLowerCase()}
          </h2>
          <p className="font-serif text-ink-soft">{OBJECTIVE_BLURBS[goal]}.</p>
        </div>
        <GoalTabs value={goal} onChange={(g) => setParams({ goal: g })} />
        <ol key={goal} className="rule-list rise-list" aria-label={`Top places for ${OBJECTIVE_NAMES[goal]}`}>
          {shown.map((r) => (
            <CityRow
              key={r.analysis.place.key}
              rank={r.rank}
              analysis={r.analysis}
              objective={goal}
              selected={hover === r.analysis.place.key}
              onHover={setHover}
            />
          ))}
        </ol>
        <p className="text-xs text-ink-soft">
          Rankings compare places within your own chart. They describe a traditional astrological
          reading, not a prediction of how life will go there.
        </p>
      </div>
    </div>
  );
}
