from datetime import UTC, datetime

import pytest

from astrolocator.astro.bodies import Angle, Body
from astrolocator.astro.chart import Chart, compute_chart
from astrolocator.astro.ephemeris import SkyfieldEphemeris
from astrolocator.geo.cities import City, CityDirectory, load_cities
from astrolocator.recommend.engine import (
    RecommendationEngine,
    custom_place_ref,
)
from astrolocator.recommend.framework import load_framework

MOMENT = datetime(2000, 11, 4, 9, 3, tzinfo=UTC)


@pytest.fixture(scope="module")
def ephemeris() -> SkyfieldEphemeris:
    return SkyfieldEphemeris()


@pytest.fixture(scope="module")
def chart(ephemeris: SkyfieldEphemeris) -> Chart:
    return compute_chart(MOMENT, ephemeris)


def line_longitude(chart: Chart, body: Body, angle: Angle) -> float:
    line = next(x for x in chart.lines if x.body == body and x.angle == angle)
    return line.geometry.coordinates[0][0][0]


@pytest.fixture(scope="module")
def engine(ephemeris: SkyfieldEphemeris, chart: Chart) -> RecommendationEngine:
    """Real chart, but a tiny directory built around known lines: one city on the Sun MC
    line, one on the Venus DC meridian-ish line, one far from everything we score."""
    lon = line_longitude(chart, Body.SUN, Angle.MC)
    directory = CityDirectory(
        [
            City(id="on-sun-mc", name="OnSunMC", country_code="XX", latitude=10.0, longitude=lon),
            City(
                id="near-sun-mc",
                name="NearSunMC",
                country_code="XX",
                latitude=10.0,
                longitude=lon + 1.0,
            ),
            City(id="far", name="Far", country_code="XX", latitude=10.0, longitude=lon + 40.0),
            City(id="far-2", name="Far2", country_code="XX", latitude=-10.0, longitude=lon - 40.0),
        ]
    )
    return RecommendationEngine(load_framework(), directory, ephemeris)


def test_city_on_the_sun_mc_line_wins_career(engine: RecommendationEngine, chart: Chart) -> None:
    ranked = engine.best_fit(chart, "career", limit=4)
    assert ranked[0].analysis.place.key == "on-sun-mc"
    assert [r.rank for r in ranked] == [1, 2, 3, 4]
    top = ranked[0].analysis.objectives["career"]
    sun = next(c for c in top.score.contributions if c.rule_id == "career.sun.MC.supportive")
    assert sun.distance_km < 0.5
    assert sun.contribution == pytest.approx(0.9, abs=0.005)


def test_results_are_deterministic(ephemeris: SkyfieldEphemeris, chart: Chart) -> None:
    def run() -> str:
        engine = RecommendationEngine(load_framework(), load_cities(), ephemeris)
        return "".join(r.model_dump_json() for r in engine.best_fit(chart, "love", 25))

    assert run() == run()


def test_analysis_carries_versions_and_all_lines(
    engine: RecommendationEngine, chart: Chart
) -> None:
    analysis = engine.analyse_place(chart, custom_place_ref(51.5, -0.12, "London"))
    assert analysis.chart_id == chart.chart_id
    assert analysis.framework_version == "0.1.0"
    assert len(analysis.framework_hash) == 64
    assert len(analysis.proximities) == 40
    distances = [p.distance_km for p in analysis.proximities]
    assert distances == sorted(distances)
    assert not analysis.place.in_reference_set
    assert set(analysis.objectives) == {"career", "love", "home", "growth"}


def test_arbitrary_place_percentile_uses_the_reference_set(
    engine: RecommendationEngine, chart: Chart
) -> None:
    on_line = engine.analyse_place(
        chart, custom_place_ref(10.0, line_longitude(chart, Body.SUN, Angle.MC))
    )
    career = on_line.objectives["career"]
    # Best of a 4-city reference set: mid-rank percentile is (3 + 0.5) / 4.
    assert career.affinity_percentile == pytest.approx(87.5)
    assert career.tier == "moderate"
    nowhere = engine.analyse_place(chart, custom_place_ref(10.0, 180.0))
    assert nowhere.objectives["career"].affinity_percentile <= career.affinity_percentile


def test_custom_weights_are_normalised(engine: RecommendationEngine, chart: Chart) -> None:
    a = engine.custom(chart, {"career": 50, "love": 30, "home": 20}, 4)
    b = engine.custom(chart, {"career": 5, "love": 3, "home": 2}, 4)
    assert [r.analysis.place.key for r in a] == [r.analysis.place.key for r in b]
    assert [r.sort_value for r in a] == pytest.approx([r.sort_value for r in b])
    only_career = engine.custom(chart, {"career": 1}, 4)
    assert [r.analysis.place.key for r in only_career] == [
        r.analysis.place.key for r in engine.best_fit(chart, "career", 4)
    ]


def test_balanced_maximises_the_weakest_objective(
    engine: RecommendationEngine, chart: Chart
) -> None:
    objectives = ["career", "love", "home"]
    ranked = engine.balanced(chart, objectives, 4)
    weakest = [min(r.analysis.objectives[o].net_percentile for o in objectives) for r in ranked]
    assert weakest == sorted(weakest, reverse=True)
    assert ranked[0].sort_value == weakest[0]


def test_pareto_front_is_exactly_the_non_dominated_set(
    ephemeris: SkyfieldEphemeris, chart: Chart
) -> None:
    engine = RecommendationEngine(load_framework(), load_cities(), ephemeris)
    objectives = ["career", "love"]
    front = engine.pareto(chart, objectives)
    keys = {p.analysis.place.key for p in front}
    assert keys and len(keys) < len(load_cities().cities)

    vectors = {
        a.place.key: [a.objectives[o].score.net for o in objectives]
        for a in engine.reference_analyses(chart)
    }

    def dominates(a: list[float], b: list[float]) -> bool:
        return all(x >= y for x, y in zip(a, b, strict=True)) and any(
            x > y for x, y in zip(a, b, strict=True)
        )

    for key, vector in vectors.items():
        dominated = any(dominates(other, vector) for k, other in vectors.items() if k != key)
        assert (key in keys) == (not dominated), key


def test_unknown_or_empty_objectives_rejected(engine: RecommendationEngine, chart: Chart) -> None:
    with pytest.raises(ValueError):
        engine.best_fit(chart, "wealth")
    with pytest.raises(ValueError):
        engine.balanced(chart, [])
    with pytest.raises(ValueError):
        engine.custom(chart, {"career": -1})
    with pytest.raises(ValueError):
        engine.custom(chart, {"career": 0, "love": 0})


def test_compare_returns_one_analysis_per_place(engine: RecommendationEngine, chart: Chart) -> None:
    places = [custom_place_ref(10.0, 0.0), custom_place_ref(-10.0, 100.0)]
    results = engine.compare(chart, places)
    assert [r.place.key for r in results] == [p.key for p in places]


def test_stability_with_a_tiny_window_is_stable(
    ephemeris: SkyfieldEphemeris, engine: RecommendationEngine
) -> None:
    report = engine.stability(MOMENT, "career", window_minutes=1, top_n=2, samples=3)
    assert report.mean_overlap == pytest.approx(1.0)
    assert all(c.appearances == 3 for c in report.cities)


def test_stability_with_a_wide_window_shows_instability(
    ephemeris: SkyfieldEphemeris,
) -> None:
    engine = RecommendationEngine(load_framework(), load_cities(), ephemeris)
    report = engine.stability(MOMENT, "career", window_minutes=60, top_n=5, samples=3)
    assert report.mean_overlap < 0.6  # +/-1 hour moves every line ~15 degrees
    assert report.samples == 3
