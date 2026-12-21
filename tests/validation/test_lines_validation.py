"""Line geometry checked against independent calculations.

1. Skyfield's own topocentric altitude (a different code path: WGS84 observer, full
   apparent-place pipeline) at sampled points of every AC/DC line must be ~0, and each
   MC/IC point must be on the body's meridian. The Moon is skipped for the altitude
   check: its parallax (up to 1 degree) is excluded from the astrocartography convention.
2. Swiss Ephemeris (Moshier mode, no data files) must agree on RA/Dec and sidereal time.
"""

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import swisseph as swe
from skyfield.api import wgs84

from astrolocator.astro.bodies import Angle, Body
from astrolocator.astro.chart import compute_chart
from astrolocator.astro.ephemeris import DATA_DIR, SkyfieldEphemeris, _load

DATA: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "horizons_positions.json").read_text()
)
# Modern dates only: pre-1972 time handling is validated against Horizons separately.
MODERN = [d for d in DATA["dates_utc"] if "1984" <= d[:4] <= "2026"]

# Observer latitude is geodetic in Skyfield but spherical in our horizon equation:
# the two differ by up to 0.19 degrees, so allow a quarter of a degree.
ALTITUDE_TOLERANCE_DEG = 0.25

SWISS_BODIES = {
    Body.SUN: swe.SUN,
    Body.MOON: swe.MOON,
    Body.MERCURY: swe.MERCURY,
    Body.VENUS: swe.VENUS,
    Body.MARS: swe.MARS,
    Body.JUPITER: swe.JUPITER,
    Body.SATURN: swe.SATURN,
    Body.URANUS: swe.URANUS,
    Body.NEPTUNE: swe.NEPTUNE,
    Body.PLUTO: swe.PLUTO,
}


def angular_difference(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


@pytest.fixture(scope="module")
def ephemeris() -> SkyfieldEphemeris:
    return SkyfieldEphemeris()


@pytest.mark.parametrize("iso", MODERN)
def test_horizon_lines_have_zero_altitude_in_skyfield(
    ephemeris: SkyfieldEphemeris, iso: str
) -> None:
    moment = datetime.fromisoformat(iso).replace(tzinfo=UTC)
    chart = compute_chart(moment, ephemeris)
    loader, kernel = _load(DATA_DIR)
    t = loader.timescale(builtin=True).from_datetime(moment)
    targets = {
        Body.SUN: "sun",
        Body.MERCURY: "mercury",
        Body.VENUS: "venus",
        Body.MARS: "mars barycenter",
        Body.JUPITER: "jupiter barycenter",
        Body.SATURN: "saturn barycenter",
        Body.URANUS: "uranus barycenter",
        Body.NEPTUNE: "neptune barycenter",
        Body.PLUTO: "pluto barycenter",
    }
    checked = 0
    for line in chart.lines:
        if line.body not in targets or line.angle not in (Angle.AC, Angle.DC):
            continue
        points = [p for part in line.geometry.coordinates for p in part]
        for lon, lat in points[:: max(1, len(points) // 25)]:
            if abs(lat) > 85:  # geodetic/spherical latitude conventions diverge least at poles
                continue
            observer = kernel["earth"] + wgs84.latlon(lat, lon)
            alt, _, _ = observer.at(t).observe(kernel[targets[line.body]]).apparent().altaz()
            assert abs(alt.degrees) < ALTITUDE_TOLERANCE_DEG, (iso, line.body, line.angle, lon, lat)
            checked += 1
    assert checked > 200


@pytest.mark.parametrize("iso", MODERN)
def test_meridian_lines_pass_through_the_body(ephemeris: SkyfieldEphemeris, iso: str) -> None:
    moment = datetime.fromisoformat(iso).replace(tzinfo=UTC)
    chart = compute_chart(moment, ephemeris)
    loader, kernel = _load(DATA_DIR)
    t = loader.timescale(builtin=True).from_datetime(moment)
    for line in chart.lines:
        if line.angle not in (Angle.MC, Angle.IC) or line.body == Body.MOON:
            continue
        lon = line.geometry.coordinates[0][0][0]
        # On the MC the body is at its highest (due south/north) so azimuth is 0 or 180.
        observer = kernel["earth"] + wgs84.latlon(10.0, lon)
        name = {"sun": "sun", "mercury": "mercury", "venus": "venus"}.get(line.body.value)
        target = name or f"{line.body.value} barycenter"
        _, az, _ = observer.at(t).observe(kernel[target]).apparent().altaz()
        meridian_azimuth = az.degrees % 180.0
        assert min(meridian_azimuth, 180.0 - meridian_azimuth) < 0.2, (iso, line.body, line.angle)


@pytest.mark.parametrize("iso", DATA["dates_utc"])
def test_swiss_ephemeris_agrees(ephemeris: SkyfieldEphemeris, iso: str) -> None:
    moment = datetime.fromisoformat(iso).replace(tzinfo=UTC)
    snapshot = ephemeris.snapshot(moment)
    jd_ut = moment.timestamp() / 86400.0 + 2440587.5
    for position in snapshot.positions:
        values, _ = swe.calc_ut(
            jd_ut, SWISS_BODIES[position.body], swe.FLG_MOSEPH | swe.FLG_EQUATORIAL
        )
        tolerance = 0.02 if position.body == Body.MOON else 0.005
        ra_error = angular_difference(position.right_ascension_deg, values[0])
        ra_error *= math.cos(math.radians(position.declination_deg))
        assert ra_error < tolerance, (iso, position.body, "ra", ra_error)
        assert abs(position.declination_deg - values[1]) < tolerance, (iso, position.body, "dec")
    if moment.year <= 2030:
        assert angular_difference(snapshot.gast_deg, swe.sidtime(jd_ut) * 15.0) < 0.003


@pytest.mark.parametrize(
    "index", range(len(DATA["dates_utc"])), ids=[d[:10] for d in DATA["dates_utc"]]
)
def test_mc_longitudes_follow_from_horizons_alone(ephemeris: SkyfieldEphemeris, index: int) -> None:
    """MC longitude = RA - GAST, computed purely from JPL's numbers, must match our line."""
    iso = DATA["dates_utc"][index]
    moment = datetime.fromisoformat(iso).replace(tzinfo=UTC)
    chart = compute_chart(moment, ephemeris)
    # GAST is only reliable (predicted Delta-T) before 2030; keep the check meaningful.
    tolerance = 0.002 if moment.year <= 2030 else 0.5
    for line in chart.lines:
        if line.angle != Angle.MC:
            continue
        reference = DATA["positions"][line.body.value][index]["ra_deg"] - DATA["gast_deg"][index]
        reference = (reference + 180.0) % 360.0 - 180.0
        ours = line.geometry.coordinates[0][0][0]
        assert angular_difference(ours, reference) < tolerance, (iso, line.body)
