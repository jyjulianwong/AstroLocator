"""Recommendation engine: ranks cities and analyses any place for a chart.

Deterministic end to end: the same chart, city list and framework always produce the same
results, in the same order (ties are broken by place key). The LLM never touches this.

Percentiles compare a place with the *reference cities* (the bundled dataset) using
mid-rank, so users see "stronger than 96% of reference cities for this chart" rather than
an absolute score. They describe a ranking within this chart, not a likelihood of anything.
"""

from collections import OrderedDict
from datetime import datetime, timedelta

import numpy as np
from pydantic import BaseModel

from astrolocator.astro.chart import Chart, compute_chart
from astrolocator.astro.ephemeris import Ephemeris
from astrolocator.geo.cities import City, CityDirectory
from astrolocator.geo.proximity import LineIndex, Place, PlanetaryLineProximity
from astrolocator.recommend.framework import Framework
from astrolocator.recommend.scoring import ObjectiveScore, score_place

_CACHE_SIZE = 8
MAX_STABILITY_SAMPLES = 9


class PlaceRef(BaseModel):
    key: str  # city id, or "lat,lon" for an arbitrary place
    name: str
    country_code: str | None = None
    latitude: float
    longitude: float
    in_reference_set: bool


class ObjectiveResult(BaseModel):
    score: ObjectiveScore
    affinity_percentile: float
    net_percentile: float
    tier: str


class PlaceAnalysis(BaseModel):
    chart_id: str
    framework_version: str
    framework_hash: str
    place: PlaceRef
    objectives: dict[str, ObjectiveResult]
    proximities: list[PlanetaryLineProximity]  # all lines, nearest first


class RankedCity(BaseModel):
    rank: int
    sort_value: float
    analysis: PlaceAnalysis


class ParetoPoint(BaseModel):
    analysis: PlaceAnalysis
    net: dict[str, float]


class CityStability(BaseModel):
    place_key: str
    name: str
    appearances: int
    samples: int
    best_rank: int
    worst_rank: int


class StabilityReport(BaseModel):
    objective: str
    top_n: int
    samples: int
    window_minutes: int
    mean_overlap: float  # mean Jaccard of each sample's top-N with the base top-N
    cities: list[CityStability]


def _midrank_percentile(value: float, reference: np.ndarray) -> float:
    below = float(np.sum(reference < value - 1e-12))
    equal = float(np.sum(np.abs(reference - value) <= 1e-12))
    return 100.0 * (below + 0.5 * equal) / len(reference)


def city_ref(city: City) -> PlaceRef:
    return PlaceRef(
        key=city.id,
        name=city.name,
        country_code=city.country_code,
        latitude=city.latitude,
        longitude=city.longitude,
        in_reference_set=True,
    )


def custom_place_ref(latitude: float, longitude: float, name: str | None = None) -> PlaceRef:
    return PlaceRef(
        key=f"{latitude:.4f},{longitude:.4f}",
        name=name or f"{latitude:.4f}, {longitude:.4f}",
        latitude=latitude,
        longitude=longitude,
        in_reference_set=False,
    )


class _Reference:
    """Per-chart: reference-city scores and the distributions used for percentiles."""

    def __init__(self, analyses: list[PlaceAnalysis], objectives: list[str]) -> None:
        self.analyses = analyses
        self.affinity = {
            o: np.array([a.objectives[o].score.affinity for a in analyses]) for o in objectives
        }
        self.net = {o: np.array([a.objectives[o].score.net for a in analyses]) for o in objectives}


class RecommendationEngine:
    def __init__(
        self, framework: Framework, directory: CityDirectory, ephemeris: Ephemeris
    ) -> None:
        self.framework = framework
        self.directory = directory
        self.ephemeris = ephemeris
        self._objectives = list(framework.objectives)
        self._cache: OrderedDict[str, tuple[LineIndex, _Reference]] = OrderedDict()

    # --------------------------------------------------------------------------
    # core
    # --------------------------------------------------------------------------

    def _tier(self, affinity_percentile: float) -> str:
        for tier in self.framework.tiers:  # validated: descending thresholds
            if affinity_percentile >= tier.min_percentile:
                return tier.name
        return self.framework.tiers[-1].name

    def _result(
        self, score: ObjectiveScore, affinity_ref: np.ndarray, net_ref: np.ndarray
    ) -> ObjectiveResult:
        affinity_pct = _midrank_percentile(score.affinity, affinity_ref)
        return ObjectiveResult(
            score=score,
            affinity_percentile=affinity_pct,
            net_percentile=_midrank_percentile(score.net, net_ref),
            tier=self._tier(affinity_pct),
        )

    def _analyse(
        self,
        chart: Chart,
        refs: list[PlaceRef],
        index: LineIndex,
        reference: _Reference | None,
    ) -> list[PlaceAnalysis]:
        proximities = index.proximities(
            [Place(latitude=r.latitude, longitude=r.longitude) for r in refs]
        )
        analyses: list[PlaceAnalysis] = []
        for ref, near in zip(refs, proximities, strict=True):
            scores = {o: score_place(self.framework, o, near, ref.key) for o in self._objectives}
            results = {
                o: self._result(score, reference.affinity[o], reference.net[o])
                if reference is not None
                else ObjectiveResult(
                    score=score, affinity_percentile=0.0, net_percentile=0.0, tier=""
                )
                for o, score in scores.items()
            }
            analyses.append(
                PlaceAnalysis(
                    chart_id=chart.chart_id,
                    framework_version=self.framework.version,
                    framework_hash=self.framework.hash,
                    place=ref,
                    objectives=results,
                    proximities=sorted(near, key=lambda p: (p.distance_km, p.body, p.angle)),
                )
            )
        return analyses

    def _reference(self, chart: Chart) -> tuple[LineIndex, _Reference]:
        key = f"{chart.chart_id}:{self.framework.hash}"
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        index = LineIndex(chart.lines)
        refs = [city_ref(c) for c in self.directory.cities]
        first_pass = self._analyse(chart, refs, index, None)
        distributions = _Reference(first_pass, self._objectives)
        final = [
            a.model_copy(
                update={
                    "objectives": {
                        o: self._result(r.score, distributions.affinity[o], distributions.net[o])
                        for o, r in a.objectives.items()
                    }
                }
            )
            for a in first_pass
        ]
        entry = (index, _Reference(final, self._objectives))
        self._cache[key] = entry
        while len(self._cache) > _CACHE_SIZE:
            self._cache.popitem(last=False)
        return entry

    # --------------------------------------------------------------------------
    # public API
    # --------------------------------------------------------------------------

    def reference_analyses(self, chart: Chart) -> list[PlaceAnalysis]:
        return list(self._reference(chart)[1].analyses)

    def analyse_place(self, chart: Chart, place: PlaceRef) -> PlaceAnalysis:
        """Any place, in the reference set or not."""
        index, reference = self._reference(chart)
        return self._analyse(chart, [place], index, reference)[0]

    def _check(self, objectives: list[str]) -> None:
        unknown = [o for o in objectives if o not in self.framework.objectives]
        if unknown or not objectives:
            raise ValueError(f"unknown or missing objectives: {unknown or objectives}")

    def best_fit(self, chart: Chart, objective: str, limit: int = 10) -> list[RankedCity]:
        """Rank by net score (affinity minus weighted friction) for one objective."""
        self._check([objective])
        analyses = self._reference(chart)[1].analyses
        ordered = sorted(analyses, key=lambda a: (-a.objectives[objective].score.net, a.place.key))
        return [
            RankedCity(rank=i + 1, sort_value=a.objectives[objective].score.net, analysis=a)
            for i, a in enumerate(ordered[:limit])
        ]

    def custom(self, chart: Chart, weights: dict[str, float], limit: int = 10) -> list[RankedCity]:
        """Weighted mean of per-objective net percentiles (weights are normalised)."""
        self._check(list(weights))
        if any(w < 0 for w in weights.values()) or sum(weights.values()) <= 0:
            raise ValueError("weights must be non-negative and not all zero")
        total = sum(weights.values())
        analyses = self._reference(chart)[1].analyses

        def value(a: PlaceAnalysis) -> float:
            return sum(w * a.objectives[o].net_percentile for o, w in weights.items()) / total

        ordered = sorted(analyses, key=lambda a: (-value(a), a.place.key))
        return [
            RankedCity(rank=i + 1, sort_value=value(a), analysis=a)
            for i, a in enumerate(ordered[:limit])
        ]

    def balanced(self, chart: Chart, objectives: list[str], limit: int = 10) -> list[RankedCity]:
        """Maximise the weakest chosen objective (net percentile); ties by the mean."""
        self._check(objectives)
        analyses = self._reference(chart)[1].analyses

        def key(a: PlaceAnalysis) -> tuple[float, float]:
            percentiles = [a.objectives[o].net_percentile for o in objectives]
            return (min(percentiles), sum(percentiles) / len(percentiles))

        ordered = sorted(analyses, key=lambda a: (-key(a)[0], -key(a)[1], a.place.key))
        return [
            RankedCity(rank=i + 1, sort_value=key(a)[0], analysis=a)
            for i, a in enumerate(ordered[:limit])
        ]

    def pareto(self, chart: Chart, objectives: list[str]) -> list[ParetoPoint]:
        """The non-dominated cities over the chosen objectives' net scores: no single best,
        but none of these is beaten everywhere. Ordered by mean net score."""
        self._check(objectives)
        analyses = self._reference(chart)[1].analyses
        vectors = np.array([[a.objectives[o].score.net for o in objectives] for a in analyses])
        front: list[int] = []
        for i in range(len(analyses)):
            dominated = np.any(
                np.all(vectors >= vectors[i] - 1e-12, axis=1)
                & np.any(vectors > vectors[i] + 1e-12, axis=1)
            )
            if not dominated:
                front.append(i)
        front.sort(key=lambda i: (-float(vectors[i].mean()), analyses[i].place.key))
        return [
            ParetoPoint(
                analysis=analyses[i], net=dict(zip(objectives, map(float, vectors[i]), strict=True))
            )
            for i in front
        ]

    def compare(self, chart: Chart, places: list[PlaceRef]) -> list[PlaceAnalysis]:
        return [self.analyse_place(chart, p) for p in places]

    def stability(
        self,
        utc: datetime,
        objective: str,
        window_minutes: int,
        top_n: int = 10,
        samples: int = MAX_STABILITY_SAMPLES,
    ) -> StabilityReport:
        """Do the top cities survive if the birth time was off by up to +/- window?"""
        self._check([objective])
        samples = max(3, min(samples, MAX_STABILITY_SAMPLES))
        base = [
            r.analysis.place.key
            for r in self.best_fit(compute_chart(utc, self.ephemeris), objective, top_n)
        ]
        offsets = np.linspace(-window_minutes, window_minutes, samples)
        appearances = dict.fromkeys(base, 0)
        ranks: dict[str, list[int]] = {k: [] for k in base}
        names = {}
        overlaps: list[float] = []
        for offset in offsets:
            chart = compute_chart(utc + timedelta(minutes=float(offset)), self.ephemeris)
            analyses = self._reference(chart)[1].analyses
            ordered = sorted(
                analyses, key=lambda a: (-a.objectives[objective].score.net, a.place.key)
            )
            keys = [a.place.key for a in ordered]
            names.update({a.place.key: a.place.name for a in ordered})
            top = set(keys[:top_n])
            overlaps.append(len(top & set(base)) / len(top | set(base)))
            for key in base:
                rank = keys.index(key) + 1
                ranks[key].append(rank)
                if rank <= top_n:
                    appearances[key] += 1
        return StabilityReport(
            objective=objective,
            top_n=top_n,
            samples=samples,
            window_minutes=window_minutes,
            mean_overlap=float(np.mean(overlaps)),
            cities=[
                CityStability(
                    place_key=k,
                    name=names[k],
                    appearances=appearances[k],
                    samples=samples,
                    best_rank=min(ranks[k]),
                    worst_rank=max(ranks[k]),
                )
                for k in base
            ],
        )
