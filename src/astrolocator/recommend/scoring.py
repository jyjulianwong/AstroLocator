"""Deterministic scoring of one place for one objective, with full evidence.

For each rule whose (body, angle) line is at distance d from the place:

    x = weight * exp(-d / lambda)                    (that line's contribution)
    affinity = 1 - prod(1 - x)  over supportive rules  (noisy-OR: stacking saturates)
    friction = 1 - prod(1 - x)  over challenging rules
    net      = affinity - friction_weight * friction

Affinity and friction are reported separately; `net` exists only to rank. They are
relative indicators of an interpretive framework, not probabilities of anything.
"""

import math

from pydantic import BaseModel

from astrolocator.astro.bodies import Angle, Body
from astrolocator.geo.proximity import PlanetaryLineProximity
from astrolocator.recommend.framework import Framework, Valence


class Contribution(BaseModel):
    evidence_id: str
    rule_id: str
    body: Body
    angle: Angle
    valence: Valence
    theme: str
    weight: float
    distance_km: float
    closest_point_latitude: float
    closest_point_longitude: float
    contribution: float  # x = weight * exp(-d / lambda)


class ObjectiveScore(BaseModel):
    objective: str
    affinity: float
    friction: float
    net: float
    contributions: list[Contribution]  # sorted by contribution, largest first


def _noisy_or(values: list[float]) -> float:
    remaining = 1.0
    for value in values:
        remaining *= 1.0 - value
    return 1.0 - remaining


def score_place(
    framework: Framework,
    objective: str,
    proximities: list[PlanetaryLineProximity],
    place_key: str,
) -> ObjectiveScore:
    """`place_key` namespaces evidence ids (e.g. a city id or "lat,lon")."""
    by_line = {(p.body, p.angle): p for p in proximities}
    lam = framework.decay.lambda_km
    contributions: list[Contribution] = []
    for rule in framework.rules_for(objective):
        proximity = by_line.get((rule.body, rule.angle))
        if proximity is None:
            continue
        contributions.append(
            Contribution(
                evidence_id=f"ev:{place_key}:{rule.id}",
                rule_id=rule.id,
                body=rule.body,
                angle=rule.angle,
                valence=rule.valence,
                theme=rule.theme,
                weight=rule.weight,
                distance_km=proximity.distance_km,
                closest_point_latitude=proximity.closest_point_latitude,
                closest_point_longitude=proximity.closest_point_longitude,
                contribution=rule.weight * math.exp(-proximity.distance_km / lam),
            )
        )
    contributions.sort(key=lambda c: (-c.contribution, c.rule_id))
    affinity = _noisy_or([c.contribution for c in contributions if c.valence == Valence.SUPPORTIVE])
    friction = _noisy_or(
        [c.contribution for c in contributions if c.valence == Valence.CHALLENGING]
    )
    return ObjectiveScore(
        objective=objective,
        affinity=affinity,
        friction=friction,
        net=affinity - framework.friction_weight * friction,
        contributions=contributions,
    )
