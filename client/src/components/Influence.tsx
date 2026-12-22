import { ANGLE_NAMES, BODY_NAMES, TIER_NAMES, formatKm, lineName, percentileSentence } from "../lib/format";
import type { Contribution, ObjectiveResult } from "../lib/types";

/** Strength as words plus a thin meter; the meter is decoration, the words carry the meaning. */
export function TierMeter({ result }: { result: ObjectiveResult }) {
  const pct = Math.max(2, Math.min(100, result.affinity_percentile));
  return (
    <div className="min-w-[9rem]">
      <p className="font-medium">{TIER_NAMES[result.tier] ?? result.tier}</p>
      <div className="mt-1 h-1.5 w-full rounded-full bg-rule" aria-hidden="true">
        <div className="meter-fill h-1.5 rounded-full" style={{ width: `${pct}%` }} />
      </div>
      <p className="mt-1 text-xs text-ink-soft">{percentileSentence(result.affinity_percentile)}</p>
    </div>
  );
}

/** "Sun midheaven, 97 km: visibility, recognition and authority". */
export function ContributionRow({ c }: { c: Contribution }) {
  const supportive = c.valence === "supportive";
  return (
    <li className="flex gap-3 py-2" data-testid="contribution">
      <span
        className={`mt-1 h-2.5 w-2.5 shrink-0 ${supportive ? "rounded-full bg-lagoon" : "rotate-45 bg-madder"}`}
        aria-hidden="true"
      />
      <div>
        <p>
          <span className="font-medium">{lineName(c.body, c.angle)}</span>
          <span className="text-ink-soft">
            {" "}
            at {formatKm(c.distance_km)}, {supportive ? "supportive" : "friction"}
          </span>
        </p>
        <p className="font-serif text-ink-soft">
          Traditionally linked to {c.theme}.
        </p>
      </div>
    </li>
  );
}

export function influenceSummary(contributions: Contribution[], count = 2): string {
  // Supportive lines only: friction is reported separately so a list never mixes the two.
  const top = contributions
    .filter((c) => c.valence === "supportive" && c.contribution >= 0.03)
    .slice(0, count);
  if (top.length === 0) return "No strong supportive lines nearby";
  return top.map((c) => `${lineName(c.body, c.angle)}, ${formatKm(c.distance_km)}`).join(" and ");
}

export function friction(contributions: Contribution[]): Contribution | undefined {
  return contributions.find((c) => c.valence === "challenging" && c.contribution >= 0.15);
}

export { ANGLE_NAMES, BODY_NAMES };
