"""Skyfield/DE440s against JPL Horizons (apparent geocentric, true equator/equinox of date).

The reference values are committed (scripts/fetch_horizons_fixtures.py) so this runs
offline. Tolerances are measured, not wished for: planets agree to ~2 arcseconds, the
Moon and sidereal time to under 1 arcsecond / 0.001 degrees for every birth-plausible date.
"""

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from astrolocator.astro.bodies import Body
from astrolocator.astro.ephemeris import SkyfieldEphemeris

FIXTURE = Path(__file__).parent / "fixtures" / "horizons_positions.json"
DATA: dict[str, Any] = json.loads(FIXTURE.read_text())
DATES: list[str] = DATA["dates_utc"]

POSITION_TOLERANCE_DEG = 0.001  # 3.6 arcseconds
GAST_TOLERANCE_DEG = 0.002  # ~8 seconds of time
# Delta-T is a prediction beyond the present, so sidereal time (not positions) drifts.
GAST_RELIABLE_UNTIL = datetime(2030, 1, 1, tzinfo=UTC)


def angular_difference(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


@pytest.fixture(scope="module")
def ephemeris() -> SkyfieldEphemeris:
    return SkyfieldEphemeris()


@pytest.mark.parametrize("index", range(len(DATES)), ids=[d[:10] for d in DATES])
def test_positions_match_horizons(ephemeris: SkyfieldEphemeris, index: int) -> None:
    snapshot = ephemeris.snapshot(datetime.fromisoformat(DATES[index]).replace(tzinfo=UTC))
    assert {p.body for p in snapshot.positions} == set(Body)
    for position in snapshot.positions:
        reference = DATA["positions"][position.body.value][index]
        cos_dec = math.cos(math.radians(position.declination_deg))
        ra_error = angular_difference(position.right_ascension_deg, reference["ra_deg"]) * cos_dec
        assert ra_error < POSITION_TOLERANCE_DEG, (position.body, "ra", ra_error)
        dec_error = abs(position.declination_deg - reference["dec_deg"])
        assert dec_error < POSITION_TOLERANCE_DEG, (position.body, "dec", dec_error)
        lon_error = angular_difference(position.ecliptic_longitude_deg, reference["ecl_lon_deg"])
        assert lon_error * math.cos(math.radians(position.ecliptic_latitude_deg)) < (
            POSITION_TOLERANCE_DEG
        ), (position.body, "lon", lon_error)
        lat_error = abs(position.ecliptic_latitude_deg - reference["ecl_lat_deg"])
        assert lat_error < POSITION_TOLERANCE_DEG, (position.body, "lat", lat_error)


@pytest.mark.parametrize("index", range(len(DATES)), ids=[d[:10] for d in DATES])
def test_sidereal_time_matches_horizons(ephemeris: SkyfieldEphemeris, index: int) -> None:
    moment = datetime.fromisoformat(DATES[index]).replace(tzinfo=UTC)
    error = angular_difference(ephemeris.snapshot(moment).gast_deg, DATA["gast_deg"][index])
    if moment < GAST_RELIABLE_UNTIL:
        assert error < GAST_TOLERANCE_DEG
    else:
        # Documented limitation: predicted Delta-T. Bound it so it can't silently grow.
        assert error < 0.5
