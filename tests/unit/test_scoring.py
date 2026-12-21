import math

import pytest

from astrolocator.astro.bodies import Angle, Body
from astrolocator.geo.proximity import PlanetaryLineProximity
from astrolocator.recommend.framework import Valence, parse_framework
from astrolocator.recommend.scoring import score_place

FRAMEWORK = parse_framework(
    """
version: 1.0.0
status: test
decay: {kind: exponential, lambda_km: 100}
presentation_bands_km: [100]
friction_weight: 0.5
tiers: [{name: all, min_percentile: 0}]
objectives: {career: {label: Career}, love: {label: Love}}
rules:
  - {id: c.sun, objective: career, body: sun, angle: MC, valence: supportive, weight: 0.8, theme: "recognition"}
  - {id: c.jup, objective: career, body: jupiter, angle: MC, valence: supportive, weight: 0.5, theme: "growth"}
  - {id: c.sat, objective: career, body: saturn, angle: MC, valence: challenging, weight: 0.6, theme: "burden"}
  - {id: l.ven, objective: love, body: venus, angle: DC, valence: supportive, weight: 0.9, theme: "romance"}
"""
)


def prox(body: Body, angle: Angle, km: float) -> PlanetaryLineProximity:
    return PlanetaryLineProximity(
        body=body,
        angle=angle,
        distance_km=km,
        closest_point_latitude=1.0,
        closest_point_longitude=2.0,
        is_within_preferred_range=True,
    )


NEAR = [
    prox(Body.SUN, Angle.MC, 0.0),
    prox(Body.JUPITER, Angle.MC, 100.0),
    prox(Body.SATURN, Angle.MC, 200.0),
    prox(Body.VENUS, Angle.DC, 50.0),
    prox(Body.MARS, Angle.AC, 10.0),  # no rule: must be ignored
]


def test_hand_computed_score() -> None:
    score = score_place(FRAMEWORK, "career", NEAR, "paris-fr")
    x_sun = 0.8
    x_jupiter = 0.5 * math.exp(-1)
    x_saturn = 0.6 * math.exp(-2)
    affinity = 1 - (1 - x_sun) * (1 - x_jupiter)
    assert score.affinity == pytest.approx(affinity)
    assert score.friction == pytest.approx(x_saturn)
    assert score.net == pytest.approx(affinity - 0.5 * x_saturn)


def test_contributions_are_explained_and_sorted() -> None:
    score = score_place(FRAMEWORK, "career", NEAR, "paris-fr")
    assert [c.rule_id for c in score.contributions] == ["c.sun", "c.jup", "c.sat"]
    top = score.contributions[0]
    assert top.evidence_id == "ev:paris-fr:c.sun"
    assert (top.body, top.angle, top.valence) == (Body.SUN, Angle.MC, Valence.SUPPORTIVE)
    assert top.theme == "recognition"
    assert top.distance_km == 0.0 and top.contribution == pytest.approx(0.8)


def test_other_objective_ignores_career_lines() -> None:
    score = score_place(FRAMEWORK, "love", NEAR, "paris-fr")
    assert [c.rule_id for c in score.contributions] == ["l.ven"]
    assert score.affinity == pytest.approx(0.9 * math.exp(-0.5))
    assert score.friction == 0.0


def test_far_away_scores_near_zero_and_stacking_saturates() -> None:
    far = [prox(Body.SUN, Angle.MC, 5000.0), prox(Body.JUPITER, Angle.MC, 5000.0)]
    assert score_place(FRAMEWORK, "career", far, "x").affinity < 1e-20
    stacked = [prox(Body.SUN, Angle.MC, 0.0), prox(Body.JUPITER, Angle.MC, 0.0)]
    assert score_place(FRAMEWORK, "career", stacked, "x").affinity < 1.0


def test_missing_lines_are_skipped_not_errors() -> None:
    score = score_place(FRAMEWORK, "career", [], "x")
    assert score.contributions == [] and score.net == 0.0


def test_lambda_is_configurable() -> None:
    wide = FRAMEWORK.model_copy(
        update={"decay": FRAMEWORK.decay.model_copy(update={"lambda_km": 1000})}
    )
    near = [prox(Body.SUN, Angle.MC, 500.0)]
    assert (
        score_place(wide, "career", near, "x").affinity
        > score_place(FRAMEWORK, "career", near, "x").affinity
    )
