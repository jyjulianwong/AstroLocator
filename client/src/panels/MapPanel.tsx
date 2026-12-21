import { useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { GoalTabs } from "../components/GoalTabs";
import { LazyMap, type Waypoint } from "../components/LazyMap";
import { useAstro } from "../lib/AstroContext";
import { ANGLE_NAMES, BODY_COLOURS, BODY_NAMES, OBJECTIVE_NAMES } from "../lib/format";
import { ANGLES, BODIES, type Angle, type Body } from "../lib/types";
import { useRelevantLines } from "../lib/useRelevantLines";
import { goalFromParams } from "./Overview";

export function MapPanel() {
  const { chart, top } = useAstro();
  const [params, setParams] = useSearchParams();
  const goal = goalFromParams(params);
  const navigate = useNavigate();
  const [onlyGoal, setOnlyGoal] = useState(true);
  const [bodies, setBodies] = useState<Set<Body>>(new Set(BODIES));
  const [angles, setAngles] = useState<Set<Angle>>(new Set(ANGLES));

  const relevant = useRelevantLines(goal);

  const visible = useMemo(() => {
    const keys = new Set<string>();
    for (const body of bodies) {
      for (const angle of angles) {
        const key = `${body}:${angle}`;
        if (!onlyGoal || !relevant || relevant.has(key)) keys.add(key);
      }
    }
    return keys;
  }, [bodies, angles, onlyGoal, relevant]);

  const waypoints: Waypoint[] = useMemo(
    () =>
      (top?.[goal] ?? []).slice(0, 8).map((r) => ({
        key: r.analysis.place.key,
        name: r.analysis.place.name,
        latitude: r.analysis.place.latitude,
        longitude: r.analysis.place.longitude,
      })),
    [top, goal],
  );

  const toggle = <T,>(set: Set<T>, value: T, update: (next: Set<T>) => void) => {
    const next = new Set(set);
    if (next.has(value)) next.delete(value);
    else next.add(value);
    update(next);
  };

  return (
    <div className="flex h-full flex-col">
      <div className="space-y-3 border-b border-rule p-4">
        <GoalTabs value={goal} onChange={(g) => setParams({ goal: g })} />
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={onlyGoal} onChange={(e) => setOnlyGoal(e.target.checked)} />
          Only show lines that matter for {OBJECTIVE_NAMES[goal].toLowerCase()}
        </label>
        <fieldset>
          <legend className="sr-only">Planets</legend>
          <div className="flex flex-wrap gap-1.5">
            {BODIES.map((body) => (
              <button
                key={body}
                type="button"
                aria-pressed={bodies.has(body)}
                onClick={() => toggle(bodies, body, setBodies)}
                className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 ${
                  bodies.has(body) ? "border-ink bg-sheet" : "border-rule text-ink-soft line-through"
                }`}
              >
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: BODY_COLOURS[body] }} />
                {BODY_NAMES[body]}
              </button>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="sr-only">Angles</legend>
          <div className="flex flex-wrap gap-1.5">
            {ANGLES.map((angle) => (
              <button
                key={angle}
                type="button"
                aria-pressed={angles.has(angle)}
                onClick={() => toggle(angles, angle, setAngles)}
                className={`rounded-full border px-2.5 py-1 ${
                  angles.has(angle) ? "border-ink bg-sheet" : "border-rule text-ink-soft line-through"
                }`}
              >
                {ANGLE_NAMES[angle]}
              </button>
            ))}
          </div>
          <p className="mt-2 text-xs text-ink-soft">
            Line styles: solid for midheaven, dotted for lower midheaven, long dashes for rising,
            short dashes for setting.
          </p>
        </fieldset>
      </div>
      <div className="min-h-0 flex-1">
        <LazyMap
          label="Planetary lines across the world"
          geojson={chart?.geojson ?? null}
          visible={visible}
          waypoints={waypoints}
          onSelect={(key) => navigate(`/city/${key}`)}
        />
      </div>
    </div>
  );
}
