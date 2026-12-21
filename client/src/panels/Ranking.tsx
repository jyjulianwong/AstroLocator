import { useEffect, useMemo, useState } from "react";
import { CityRow, placeLink } from "../components/CityRow";
import { GoalTabs } from "../components/GoalTabs";
import { useAstro } from "../lib/AstroContext";
import { api } from "../lib/api";
import { OBJECTIVE_NAMES, TIER_NAMES } from "../lib/format";
import { OBJECTIVES, type Objective, type PlaceAnalysis, type RecommendResponse } from "../lib/types";
import { Link } from "react-router-dom";
import { useDebounced } from "../lib/useDebounced";

type Mode = "best" | "balanced" | "custom" | "pareto";

const MODES: { mode: Mode; label: string; help: string }[] = [
  { mode: "best", label: "One goal", help: "The places your chart favours most for a single goal." },
  {
    mode: "balanced",
    label: "Balance goals",
    help: "Places where the weakest of your chosen goals is as strong as possible.",
  },
  {
    mode: "custom",
    label: "My priorities",
    help: "Weigh the goals by how much each matters to you.",
  },
  {
    mode: "pareto",
    label: "Trade-offs",
    help: "No single best place exists across goals. These are the places nothing else beats on every goal at once.",
  },
];

export function Ranking() {
  const { profile } = useAstro();
  const [mode, setMode] = useState<Mode>("best");
  const [goal, setGoal] = useState<Objective>("career");
  const [chosen, setChosen] = useState<Objective[]>(["career", "love"]);
  const [weights, setWeights] = useState<Record<Objective, number>>({
    career: 50, love: 30, home: 20, growth: 0,
  });
  const debouncedWeights = useDebounced(weights, 400);
  const [result, setResult] = useState<RecommendResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const objectives = mode === "best" ? [goal] : mode === "custom" ? OBJECTIVES : chosen;
  const objectiveKey = objectives.join(",");
  const weightKey = JSON.stringify(debouncedWeights);

  useEffect(() => {
    if (!profile) return;
    if (mode !== "best" && mode !== "custom" && chosen.length < 2) {
      setResult(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    const active = Object.fromEntries(
      Object.entries(debouncedWeights).filter(([, w]) => w > 0),
    ) as Record<string, number>;
    if (mode === "custom" && Object.keys(active).length === 0) {
      setLoading(false);
      setResult(null);
      return;
    }
    api
      .recommend(profile, mode, mode === "custom" ? (Object.keys(active) as Objective[]) : objectives, {
        limit: 15,
        ...(mode === "custom" ? { weights: active } : {}),
      })
      .then((r) => !cancelled && setResult(r))
      .catch((e: unknown) => !cancelled && setError(e instanceof Error ? e.message : "Couldn't load rankings."))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profile, mode, objectiveKey, weightKey]);

  const rows: { rank: number; analysis: PlaceAnalysis }[] = useMemo(() => {
    if (!result) return [];
    if (result.ranked) return result.ranked.map((r) => ({ rank: r.rank, analysis: r.analysis }));
    return (result.pareto ?? []).map((p, i) => ({ rank: i + 1, analysis: p.analysis }));
  }, [result]);

  const help = MODES.find((m) => m.mode === mode)?.help;
  const toggleChosen = (o: Objective) =>
    setChosen((current) => (current.includes(o) ? current.filter((x) => x !== o) : [...current, o]));

  return (
    <div className="h-full space-y-4 overflow-y-auto p-4">
      <h2 className="text-xl">Rankings</h2>
      <div role="tablist" aria-label="Ranking style" className="flex flex-wrap gap-2">
        {MODES.map((m) => (
          <button
            key={m.mode}
            role="tab"
            type="button"
            aria-selected={mode === m.mode}
            className={`rounded-md border px-3 py-1.5 font-medium ${
              mode === m.mode ? "border-ink bg-ink text-sheet" : "border-rule bg-sheet hover:border-ink"
            }`}
            onClick={() => setMode(m.mode)}
          >
            {m.label}
          </button>
        ))}
      </div>
      <p className="font-serif text-ink-soft">{help}</p>

      {mode === "best" && <GoalTabs value={goal} onChange={setGoal} />}
      {(mode === "balanced" || mode === "pareto") && (
        <fieldset>
          <legend className="mb-1 font-medium">Goals to include (pick at least two)</legend>
          <div className="flex flex-wrap gap-4">
            {OBJECTIVES.map((o) => (
              <label key={o} className="flex items-center gap-2">
                <input type="checkbox" checked={chosen.includes(o)} onChange={() => toggleChosen(o)} />
                {OBJECTIVE_NAMES[o]}
              </label>
            ))}
          </div>
        </fieldset>
      )}
      {mode === "custom" && (
        <div className="grid gap-3 sm:grid-cols-2">
          {OBJECTIVES.map((o) => (
            <label key={o} className="block">
              <span className="flex justify-between font-medium">
                {OBJECTIVE_NAMES[o]}
                <span className="tabular text-ink-soft">{weights[o]}%</span>
              </span>
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                className="w-full accent-[#0B8793]"
                value={weights[o]}
                onChange={(e) => setWeights({ ...weights, [o]: Number(e.target.value) })}
              />
            </label>
          ))}
        </div>
      )}

      {error && (
        <p className="rounded-md bg-madder-wash p-3 text-madder-deep" role="alert">
          {error}
        </p>
      )}
      {loading && <p className="text-ink-soft">Ranking places</p>}
      {!loading && rows.length === 0 && !error && (
        <p className="text-ink-soft">Choose at least two goals to see a ranking.</p>
      )}

      {mode === "best" ? (
        <ol className="rule-list">
          {rows.map((r) => (
            <CityRow key={r.analysis.place.key} rank={r.rank} analysis={r.analysis} objective={goal} />
          ))}
        </ol>
      ) : (
        <ol className="rule-list">
          {rows.map((r) => (
            <li key={r.analysis.place.key} className="grid grid-cols-[2rem_1fr] gap-3 py-3">
              <span className="tabular pt-0.5 text-lg font-semibold text-ink-soft">{r.rank}</span>
              <div>
                <Link to={placeLink(r.analysis)} className="text-lg font-semibold hover:text-lagoon-deep">
                  {r.analysis.place.name}
                  <span className="font-normal text-ink-soft">, {r.analysis.place.country_code}</span>
                </Link>
                <ul className="mt-1 flex flex-wrap gap-x-5 gap-y-1 text-ink-soft">
                  {(mode === "custom" ? OBJECTIVES.filter((o) => weights[o] > 0) : chosen).map((o) => (
                    <li key={o}>
                      {OBJECTIVE_NAMES[o]}:{" "}
                      <span className="font-medium text-ink">
                        {TIER_NAMES[r.analysis.objectives[o].tier]}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
