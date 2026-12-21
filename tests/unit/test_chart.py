from datetime import UTC, datetime, timedelta, timezone

import pytest

from astrolocator.astro.bodies import Angle, Body
from astrolocator.astro.chart import (
    ENGINE_VERSION,
    Chart,
    compute_chart,
    compute_chart_id,
    to_geojson,
)
from astrolocator.astro.ephemeris import SkyfieldEphemeris

MOMENT = datetime(2000, 11, 4, 9, 3, tzinfo=UTC)


@pytest.fixture(scope="module")
def ephemeris() -> SkyfieldEphemeris:
    return SkyfieldEphemeris()


@pytest.fixture(scope="module")
def chart(ephemeris: SkyfieldEphemeris) -> Chart:
    return compute_chart(MOMENT, ephemeris)


def test_forty_lines_one_per_body_and_angle(chart: Chart) -> None:
    assert len(chart.lines) == 40
    assert {(line.body, line.angle) for line in chart.lines} == {
        (body, angle) for body in Body for angle in Angle
    }
    assert len(chart.positions) == 10


def test_reproducible_byte_for_byte(ephemeris: SkyfieldEphemeris) -> None:
    first = compute_chart(MOMENT, ephemeris).model_dump_json()
    second = compute_chart(MOMENT, SkyfieldEphemeris()).model_dump_json()
    assert first == second


def test_json_round_trip(chart: Chart) -> None:
    assert Chart.model_validate_json(chart.model_dump_json()) == chart


def test_metadata_records_everything_needed_to_reproduce(chart: Chart) -> None:
    meta = chart.metadata
    assert meta.engine_version == ENGINE_VERSION
    assert meta.ephemeris.kernel == "de440s.bsp"
    assert len(meta.ephemeris.kernel_sha256) == 64
    assert meta.ephemeris.library_version
    assert meta.line_config.max_chord_deg > 0
    assert chart.delta_t_seconds > 60


def test_chart_id_depends_on_the_instant_only(ephemeris: SkyfieldEphemeris, chart: Chart) -> None:
    same_instant = MOMENT.astimezone(timezone(timedelta(hours=8)))
    assert compute_chart(same_instant, ephemeris).chart_id == chart.chart_id
    assert compute_chart(MOMENT.replace(microsecond=999_999), ephemeris).chart_id == chart.chart_id
    assert compute_chart(MOMENT + timedelta(seconds=1), ephemeris).chart_id != chart.chart_id
    assert chart.chart_id.startswith("chart_")


def test_chart_id_changes_with_engine_version(chart: Chart) -> None:
    other = chart.metadata.model_copy(update={"engine_version": "9.9.9"})
    assert compute_chart_id(MOMENT, other) != chart.chart_id


def test_chart_id_changes_with_ephemeris_kernel(chart: Chart) -> None:
    kernel = chart.metadata.ephemeris.model_copy(update={"kernel_sha256": "0" * 64})
    other = chart.metadata.model_copy(update={"ephemeris": kernel})
    assert compute_chart_id(MOMENT, other) != chart.chart_id


def test_naive_datetime_rejected(ephemeris: SkyfieldEphemeris) -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        compute_chart(datetime(2000, 1, 1), ephemeris)


def test_mc_moves_about_fifteen_degrees_west_per_hour(
    ephemeris: SkyfieldEphemeris, chart: Chart
) -> None:
    later = compute_chart(MOMENT + timedelta(hours=1), ephemeris)

    def mc(c: Chart, body: Body) -> float:
        line = next(x for x in c.lines if x.body == body and x.angle == Angle.MC)
        return line.geometry.coordinates[0][0][0]

    for body in (Body.SUN, Body.JUPITER, Body.PLUTO):
        shift = (mc(later, body) - mc(chart, body) + 180.0) % 360.0 - 180.0
        assert shift == pytest.approx(-15.04, abs=0.05)


def test_geojson_feature_collection(chart: Chart) -> None:
    collection = to_geojson(chart)
    assert collection["type"] == "FeatureCollection"
    assert len(collection["features"]) == 40
    feature = collection["features"][0]
    assert feature["geometry"]["type"] == "MultiLineString"
    assert {"body", "angle", "max_abs_latitude_deg"} <= feature["properties"].keys()
