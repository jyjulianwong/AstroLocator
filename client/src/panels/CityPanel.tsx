import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ContributionRow, TierMeter } from "../components/Influence";
import { useAstro } from "../lib/AstroContext";
import { ApiError, api, type PlaceInput } from "../lib/api";
import { ANGLE_EXPLAINERS, ANGLE_NAMES, OBJECTIVE_BLURBS, OBJECTIVE_NAMES, formatKm, lineName } from "../lib/format";
import { OBJECTIVES, type PlaceAnalysis } from "../lib/types";

/** City detail for a reference city (/city/:id) or any place (/place?lat&lon&name). */
export function CityPanel() {
  const { profile } = useAstro();
  const { id } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [analysis, setAnalysis] = useState<PlaceAnalysis | null>(null);
  const [error, setError] = useState<string | null>(null);

  const lat = params.get("lat");
  const lon = params.get("lon");
  const name = params.get("name");
  const placeKey = id ?? `${lat},${lon}`;

  useEffect(() => {
    if (!profile) return;
    let cancelled = false;
    setAnalysis(null);
    setError(null);
    const place: PlaceInput = id
      ? { city_id: id }
      : { latitude: Number(lat), longitude: Number(lon), name: name ?? undefined };
    api
      .analyse(profile, place)
      .then((a) => !cancelled && setAnalysis(a))
      .catch((e: unknown) => {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Couldn't load this place.");
      });
    return () => {
      cancelled = true;
    };
  }, [profile, id, lat, lon, name, placeKey]);

  if (error) {
    return (
      <div className="p-4">
        <p className="rounded-md bg-madder-wash p-3 text-madder-deep" role="alert">
          {error}
        </p>
        <button type="button" className="btn-quiet mt-3" onClick={() => navigate("/")}>
          Back to overview
        </button>
      </div>
    );
  }
  if (!analysis) return <p className="p-4 text-ink-soft">Reading your chart at this place</p>;

  const compareTarget = analysis.place.in_reference_set
    ? `/compare?c=${analysis.place.key}`
    : `/compare?c=@${analysis.place.latitude},${analysis.place.longitude},${encodeURIComponent(analysis.place.name)}`;

  return (
    <article className="h-full overflow-y-auto p-4" data-testid="city-detail">
      <Link to="/" className="text-ink-soft underline decoration-rule underline-offset-2 hover:text-ink">
        Back to overview
      </Link>
      <h2 className="mt-2 text-2xl">
        {analysis.place.name}
        {analysis.place.country_code && (
          <span className="font-normal text-ink-soft">, {analysis.place.country_code}</span>
        )}
      </h2>
      <p className="tabular text-ink-soft">
        {analysis.place.latitude.toFixed(2)}, {analysis.place.longitude.toFixed(2)}
        {!analysis.place.in_reference_set && ", not one of the reference cities"}
      </p>
      <Link to={compareTarget} className="btn-quiet mt-3">
        Compare with other places
      </Link>

      <div className="mt-6 space-y-8">
        {OBJECTIVES.map((objective) => {
          const result = analysis.objectives[objective];
          const helpful = result.score.contributions.filter((c) => c.contribution >= 0.03);
          return (
            <section key={objective} aria-labelledby={`h-${objective}`}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 id={`h-${objective}`} className="text-lg">
                    {OBJECTIVE_NAMES[objective]}
                  </h3>
                  <p className="font-serif text-ink-soft">{OBJECTIVE_BLURBS[objective]}</p>
                </div>
                <TierMeter result={result} />
              </div>
              {helpful.length === 0 ? (
                <p className="mt-2 font-serif text-ink-soft">
                  None of the lines that matter for this goal pass close to {analysis.place.name}.
                </p>
              ) : (
                <ul className="rule-list mt-2">
                  {helpful.map((c) => (
                    <ContributionRow key={c.evidence_id} c={c} />
                  ))}
                </ul>
              )}
            </section>
          );
        })}
      </div>

      <details className="mt-8">
        <summary className="cursor-pointer font-medium">All nearby lines</summary>
        <ul className="rule-list mt-2">
          {analysis.proximities.slice(0, 12).map((p) => (
            <li key={`${p.body}-${p.angle}`} className="py-2">
              <span className="font-medium">{lineName(p.body, p.angle)}</span>
              <span className="text-ink-soft"> at {formatKm(p.distance_km)}</span>
              <p className="font-serif text-ink-soft">{ANGLE_EXPLAINERS[p.angle]}</p>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-ink-soft">
          Angles: {Object.values(ANGLE_NAMES).join(", ")}. Distances are measured to the nearest point
          on each line.
        </p>
      </details>
    </article>
  );
}
