import math
import random

import numpy as np
import pytest
from geographiclib.geodesic import Geodesic

from astrolocator.astro.bodies import Angle, Body
from astrolocator.astro.lines import LineGeometry, PlanetaryLine, horizon_curve, meridian
from astrolocator.geo.proximity import (
    LineIndex,
    Place,
    haversine_km,
    line_proximities,
)

WGS84 = Geodesic.WGS84


def make_line(parts: list[list[tuple[float, float]]], angle: Angle = Angle.MC) -> PlanetaryLine:
    return PlanetaryLine(
        body=Body.SUN,
        angle=angle,
        right_ascension_deg=0.0,
        declination_deg=0.0,
        max_abs_latitude_deg=90.0,
        geometry=LineGeometry(coordinates=parts),
    )


def brute_force_km(line: PlanetaryLine, place: Place) -> float:
    """Dense resample of every segment, geodesic distance to the closest few candidates."""
    points: list[tuple[float, float]] = []
    for part in line.geometry.coordinates:
        for (lon1, lat1), (lon2, lat2) in zip(part, part[1:], strict=False):
            steps = max(2, int(max(abs(lon2 - lon1), abs(lat2 - lat1)) / 0.005))
            for k in range(steps + 1):
                f = k / steps
                points.append((lon1 + f * (lon2 - lon1), lat1 + f * (lat2 - lat1)))
    arr = np.array(points)
    rough = [
        haversine_km(place, Place(latitude=float(lat), longitude=float(lon))) for lon, lat in arr
    ]
    order = np.argsort(rough)[:40]
    return min(
        float(
            WGS84.Inverse(place.latitude, place.longitude, float(arr[i][1]), float(arr[i][0]))[
                "s12"
            ]
        )
        / 1000.0
        for i in order
    )


def test_place_on_a_meridian_is_zero_km() -> None:
    line = make_line(meridian(10.0))
    (result,) = line_proximities([line], Place(latitude=33.3, longitude=10.0))
    assert result.distance_km == pytest.approx(0.0, abs=0.01)
    assert result.is_within_preferred_range


def test_one_degree_of_longitude_on_the_equator() -> None:
    line = make_line(meridian(0.0))
    (result,) = line_proximities([line], Place(latitude=0.0, longitude=1.0))
    assert result.distance_km == pytest.approx(111.3195, abs=0.01)
    assert result.closest_point_latitude == pytest.approx(0.0, abs=1e-6)
    assert result.closest_point_longitude == pytest.approx(0.0, abs=1e-6)


@pytest.mark.parametrize("lat", [-60.0, -20.0, 0.0, 35.0, 60.0, 80.0])
def test_meridian_distance_matches_brute_force(lat: float) -> None:
    line = make_line(meridian(20.0))
    place = Place(latitude=lat, longitude=23.0)
    (result,) = line_proximities([line], place)
    assert result.distance_km == pytest.approx(brute_force_km(line, place), abs=0.05)


def test_pole_is_on_every_meridian() -> None:
    line = make_line(meridian(-120.0))
    (result,) = line_proximities([line], Place(latitude=90.0, longitude=0.0))
    assert result.distance_km == pytest.approx(0.0, abs=0.01)


@pytest.mark.parametrize("angle", [Angle.AC, Angle.DC])
def test_curved_line_distance_matches_brute_force(angle: Angle) -> None:
    line = make_line(horizon_curve(80.0, 20.0, 10.0, angle), angle)  # type: ignore[arg-type]
    rng = random.Random(7)
    places = [
        Place(latitude=rng.uniform(-70, 70), longitude=rng.uniform(-180, 180)) for _ in range(12)
    ]
    results = LineIndex([line]).proximities(places)
    for place, (result,) in zip(places, results, strict=True):
        expected = brute_force_km(line, place)
        # Exact within EXACT_WITHIN_KM; spherical (within 0.5%) beyond it.
        tolerance = 0.1 if expected < 1900 else expected * 0.006
        assert result.distance_km == pytest.approx(expected, abs=tolerance), place


def test_place_on_a_curved_line_is_near_zero() -> None:
    line = make_line(horizon_curve(80.0, 20.0, 10.0, Angle.AC), Angle.AC)
    lon, lat = line.geometry.coordinates[0][300]
    (result,) = line_proximities([line], Place(latitude=lat, longitude=lon))
    assert result.distance_km < 0.01


def test_across_the_date_line() -> None:
    line = make_line(meridian(-179.9))
    (result,) = line_proximities([line], Place(latitude=0.0, longitude=179.9))
    assert result.distance_km == pytest.approx(0.2 * 111.3195, abs=0.05)


def test_antimeridian_split_curve_is_continuous() -> None:
    # DC with RA 175 crosses +/-180 near H=5; a place just either side should be close.
    line = make_line(horizon_curve(175.0, 20.0, 0.0, Angle.DC), Angle.DC)
    assert len(line.geometry.coordinates) >= 2
    cut_lat = line.geometry.coordinates[0][-1][1]
    for lon in (179.95, -179.95):
        (result,) = line_proximities([line], Place(latitude=cut_lat, longitude=lon))
        assert result.distance_km < 7.0


def test_high_latitude() -> None:
    line = make_line(horizon_curve(10.0, -15.0, 0.0, Angle.DC), Angle.DC)
    place = Place(latitude=78.0, longitude=15.0)
    (result,) = line_proximities([line], place)
    assert result.distance_km == pytest.approx(brute_force_km(line, place), abs=0.1)


def test_preferred_range_flag_is_configurable() -> None:
    line = make_line(meridian(0.0))
    place = Place(latitude=0.0, longitude=1.0)  # ~111 km away
    assert line_proximities([line], place, preferred_range_km=200)[0].is_within_preferred_range
    assert not line_proximities([line], place, preferred_range_km=100)[0].is_within_preferred_range


def test_many_places_one_pass_and_empty() -> None:
    index = LineIndex([make_line(meridian(0.0)), make_line(meridian(90.0))])
    places = [Place(latitude=0.0, longitude=float(lon)) for lon in (0, 45, 90)]
    results = index.proximities(places)
    assert [len(r) for r in results] == [2, 2, 2]
    assert results[0][0].distance_km < 0.01 and results[2][1].distance_km < 0.01
    assert index.proximities([]) == []


def test_distance_is_never_euclidean_in_degrees() -> None:
    # At 80 N a degree of longitude is ~19 km, not ~111 km.
    line = make_line(meridian(0.0))
    (result,) = line_proximities([line], Place(latitude=80.0, longitude=1.0))
    assert result.distance_km == pytest.approx(19.3, abs=0.5)
    assert result.distance_km < math.hypot(1.0, 0.0) * 111.0 / 4


def test_far_lines_use_the_spherical_distance_within_half_a_percent() -> None:
    line = make_line(meridian(0.0))
    place = Place(latitude=10.0, longitude=60.0)  # about 6,500 km from the line
    (result,) = line_proximities([line], place)
    exact = brute_force_km(line, place)
    assert result.distance_km > 2000
    assert result.distance_km == pytest.approx(exact, rel=0.006)
