import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { PlacePicker } from "../components/PlacePicker";
import { useAstro } from "../lib/AstroContext";
import { ApiError, api, type PlaceInput } from "../lib/api";
import {
  OBJECTIVE_NAMES,
  TIER_NAMES,
  formatKm,
  lineName,
  roundPercentile,
} from "../lib/format";
import { OBJECTIVES, type Objective, type PlaceAnalysis } from "../lib/types";
import { placeLink } from "../components/CityRow";

const MAX_PLACES = 4;

/** URL tokens: a city id, or "@lat,lon,name" for any other place. */
function parseToken(token: string): PlaceInput {
  if (token.startsWith("@")) {
    const [lat, lon, ...name] = token.slice(1).split(",");
    return { latitude: Number(lat), longitude: Number(lon), name: decodeURIComponent(name.join(",")) };
  }
  return { city_id: token };
}

function strongest(analysis: PlaceAnalysis, objective: Objective): string {
  const top = analysis.objectives[objective].score.contributions.find(
    (c) => c.valence === "supportive" && c.contribution >= 0.03,
  );
  return top ? `${lineName(top.body, top.angle)}, ${formatKm(top.distance_km)}` : "no strong supportive line nearby";
}

export function ComparePanel() {
  const { profile } = useAstro();
  const [params, setParams] = useSearchParams();
  const tokens = params.getAll("c");
  const key = tokens.join("|");
  const [analyses, setAnalyses] = useState<PlaceAnalysis[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!profile || tokens.length < 2) {
      setAnalyses([]);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .compare(profile, tokens.map(parseToken))
      .then((a) => !cancelled && setAnalyses(a))
      .catch((e: unknown) => !cancelled && setError(e instanceof ApiError ? e.message : "Couldn't compare."))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profile, key]);

  const setTokens = (next: string[]) => setParams({ c: next });
  const addToken = (token: string) => {
    if (!tokens.includes(token) && tokens.length < MAX_PLACES) setTokens([...tokens, token]);
  };

  const names = useMemo(() => {
    const map = new Map<string, string>();
    analyses.forEach((a, i) => map.set(tokens[i], a.place.name));
    return map;
  }, [analyses, tokens]);

  return (
    <div className="h-full space-y-5 overflow-y-auto p-4">
      <div>
        <h2 className="text-xl">Compare places</h2>
        <p className="font-serif text-ink-soft">Pick two to four places, in the reference list or anywhere else.</p>
      </div>
      <div className="max-w-md">
        <PlacePicker
          mode="city"
          label="Add a place"
          placeholder="Search for a city"
          clearOnPick
          onPick={(p) =>
            addToken(p.cityId ?? `@${p.latitude.toFixed(4)},${p.longitude.toFixed(4)},${encodeURIComponent(p.label)}`)
          }
        />
      </div>
      {tokens.length > 0 && (
        <ul className="flex flex-wrap gap-2" aria-label="Places being compared">
          {tokens.map((t, i) => (
            <li key={t} className="chip chip-off flex items-center gap-2">
              {names.get(t) ?? (t.startsWith("@") ? decodeURIComponent(t.split(",").slice(2).join(",")) : t)}
              <button
                type="button"
                aria-label={`Remove ${names.get(t) ?? t}`}
                className="text-ink-soft hover:text-ink"
                onClick={() => setTokens(tokens.filter((_, j) => j !== i))}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      {tokens.length < 2 && <p className="text-ink-soft">Add at least two places to compare them.</p>}
      {error && (
        <p className="rounded-md bg-madder-wash p-3 text-madder-deep" role="alert">
          {error}
        </p>
      )}
      {loading && <p className="text-ink-soft">Comparing</p>}

      {analyses.length >= 2 && (
        <>
          <div className="overflow-x-auto" data-scroll-x>
            <table className="w-full border-collapse text-left" data-testid="compare-table">
              <thead>
                <tr className="border-b border-ink">
                  <th scope="col" className="sticky left-0 z-10 bg-paper/90 backdrop-blur-sm py-2 pr-3 font-medium">
                    Goal
                  </th>
                  {analyses.map((a) => (
                    <th key={a.place.key} scope="col" className="min-w-[7.5rem] py-2 pr-4 font-semibold">
                      <Link to={placeLink(a)} className="hover:text-lagoon-deep">
                        {a.place.name}
                      </Link>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {OBJECTIVES.map((o) => (
                  <tr key={o} className="border-b border-rule align-top">
                    <th scope="row" className="sticky left-0 z-10 w-24 bg-paper/90 backdrop-blur-sm py-3 pr-3 font-medium">
                      {OBJECTIVE_NAMES[o]}
                    </th>
                    {analyses.map((a) => {
                      const r = a.objectives[o];
                      return (
                        <td key={a.place.key} className="py-3 pr-4">
                          <p className="font-medium">{TIER_NAMES[r.tier]}</p>
                          <p className="text-xs text-ink-soft">
                            Ahead of {roundPercentile(r.affinity_percentile)}% of reference cities
                          </p>
                          {r.score.friction >= 0.15 && (
                            <p className="text-xs text-madder-deep">Some friction nearby</p>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <section aria-labelledby="why">
            <h3 id="why" className="text-lg">
              Why they differ
            </h3>
            <p className="font-serif text-ink-soft">
              The strongest supportive line near each place, for each goal.
            </p>
            <div className="mt-2 space-y-4">
              {OBJECTIVES.map((o) => (
                <div key={o}>
                  <h4 className="font-semibold">{OBJECTIVE_NAMES[o]}</h4>
                  <ul className="rule-list">
                    {analyses.map((a) => (
                      <li key={a.place.key} className="py-1.5">
                        <span className="font-medium">{a.place.name}:</span>{" "}
                        <span className="font-serif text-ink-soft">{strongest(a, o)}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
