import math

import pytest

from astrolocator.astro.bodies import Angle
from astrolocator.astro.lines import (
    GeometryError,
    LineGeometry,
    horizon_curve,
    meridian,
    normalise_longitude,
    validate_geometry,
)


def flatten(parts: list[list[tuple[float, float]]]) -> list[tuple[float, float]]:
    return [point for part in parts for point in part]


def altitude_deg(lon: float, lat: float, ra: float, dec: float, gast: float) -> float:
    hour_angle = math.radians(gast + lon - ra)
    phi, delta = math.radians(lat), math.radians(dec)
    sin_alt = math.sin(phi) * math.sin(delta) + math.cos(phi) * math.cos(delta) * math.cos(
        hour_angle
    )
    return math.degrees(math.asin(sin_alt))


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0, 0), (180, -180), (-180, -180), (190, -170), (-190, 170), (360, 0), (540, -180)],
)
def test_normalise_longitude(value: float, expected: float) -> None:
    assert normalise_longitude(value) == pytest.approx(expected)


def test_meridian_spans_pole_to_pole() -> None:
    (part,) = meridian(200.0)
    assert part[0] == (-160.0, -90.0)
    assert part[-1] == (-160.0, 90.0)


@pytest.mark.parametrize("dec", [-80.0, -23.4, -0.5, 0.001, 12.0, 23.4, 66.0, 89.0])
@pytest.mark.parametrize("angle", [Angle.AC, Angle.DC])
def test_horizon_curve_is_on_the_horizon(dec: float, angle: Angle) -> None:
    ra, gast = 123.4, 56.7
    parts = horizon_curve(ra, dec, gast, angle)  # type: ignore[arg-type]
    validate_geometry(LineGeometry(coordinates=parts))
    for lon, lat in flatten(parts):
        assert altitude_deg(lon, lat, ra, dec, gast) == pytest.approx(0.0, abs=1e-6)


@pytest.mark.parametrize("angle", [Angle.AC, Angle.DC])
def test_horizon_curve_covers_exactly_the_latitudes_where_the_body_rises(angle: Angle) -> None:
    dec = 23.4
    points = flatten(horizon_curve(10.0, dec, 0.0, angle))  # type: ignore[arg-type]
    lats = [lat for _, lat in points]
    assert min(lats) == pytest.approx(-(90 - dec), abs=1e-6)
    assert max(lats) == pytest.approx(90 - dec, abs=1e-6)


def test_rising_line_is_east_of_the_meridian_and_setting_west() -> None:
    ra, gast, dec = 100.0, 0.0, 10.0
    # Equator crossing: AC at H = -90 (lon = ra - gast - 90), DC at H = +90.
    ac = min(flatten(horizon_curve(ra, dec, gast, Angle.AC)), key=lambda p: abs(p[1]))
    dc = min(flatten(horizon_curve(ra, dec, gast, Angle.DC)), key=lambda p: abs(p[1]))
    assert ac[0] == pytest.approx(ra - gast - 90, abs=0.5)
    assert dc[0] == pytest.approx(normalise_longitude(ra - gast + 90), abs=0.5)
    # A rising body's altitude increases as time passes (gast grows).
    lon, lat = ac
    assert (
        altitude_deg(lon, lat, ra, dec, gast + 0.1)
        > 0
        > altitude_deg(lon, lat, ra, dec, gast - 0.1)
    )


def test_horizon_curve_spacing_is_bounded() -> None:
    for part in horizon_curve(200.0, 20.0, 5.0, Angle.AC):
        for a, b in zip(part, part[1:], strict=False):
            dlon = (b[0] - a[0]) * math.cos(math.radians((a[1] + b[1]) / 2))
            assert math.hypot(dlon, b[1] - a[1]) < 0.3


def test_antimeridian_crossing_is_split() -> None:
    parts = horizon_curve(175.0, 20.0, 0.0, Angle.DC)
    assert len(parts) >= 2
    validate_geometry(LineGeometry(coordinates=parts))
    for part in parts:
        for lon, _ in part:
            assert -180.0 <= lon <= 180.0
    # Each cut leaves a point exactly on the antimeridian on both sides.
    edges = [p for p in flatten(parts) if abs(p[0]) == 180.0]
    assert len(edges) >= 2


def test_declination_zero_degenerates_to_a_meridian() -> None:
    (part,) = horizon_curve(100.0, 0.0, 10.0, Angle.AC)
    assert all(lon == pytest.approx(100.0 - 10.0 - 90.0) for lon, _ in part)
    assert part[0][1] == -90.0 and part[-1][1] == 90.0


def test_near_zero_declination_is_sampled_without_blowing_up() -> None:
    parts = horizon_curve(100.0, 1e-6, 0.0, Angle.DC)
    assert 100 < len(flatten(parts)) < 20000
    validate_geometry(LineGeometry(coordinates=parts))


@pytest.mark.parametrize(
    "coordinates",
    [
        [],
        [[(0.0, 0.0)]],
        [[(0.0, 0.0), (0.0, 91.0)]],
        [[(0.0, 0.0), (181.0, 0.0)]],
        [[(0.0, 0.0), (float("nan"), 0.0)]],
        [[(-179.0, 0.0), (179.0, 0.0)]],
    ],
)
def test_validate_geometry_rejects(coordinates: list[list[tuple[float, float]]]) -> None:
    with pytest.raises(GeometryError):
        validate_geometry(LineGeometry(coordinates=coordinates))
