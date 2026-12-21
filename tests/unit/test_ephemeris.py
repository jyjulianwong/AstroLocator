import hashlib
from datetime import UTC, datetime, timedelta, timezone

import pytest

from astrolocator.astro.ephemeris import (
    DATA_DIR,
    SKYFIELD_KERNEL,
    EphemerisRangeError,
    SkyfieldEphemeris,
)

NOON_2000 = datetime(2000, 1, 1, 12, tzinfo=UTC)


def test_snapshot_is_deterministic() -> None:
    ephemeris = SkyfieldEphemeris()
    assert ephemeris.snapshot(NOON_2000) == ephemeris.snapshot(NOON_2000)


def test_other_offsets_describe_the_same_instant() -> None:
    ephemeris = SkyfieldEphemeris()
    plus_eight = datetime(2000, 1, 1, 20, tzinfo=timezone(timedelta(hours=8)))
    assert ephemeris.snapshot(plus_eight).gast_deg == ephemeris.snapshot(NOON_2000).gast_deg


def test_known_j2000_values() -> None:
    snapshot = SkyfieldEphemeris().snapshot(NOON_2000)
    sun = next(p for p in snapshot.positions if p.body == "sun")
    assert sun.right_ascension_deg == pytest.approx(281.28, abs=0.01)
    assert sun.declination_deg == pytest.approx(-23.03, abs=0.01)
    assert snapshot.gast_deg == pytest.approx(280.46, abs=0.01)


def test_pre_1972_uses_ut1_not_utc() -> None:
    # Regression: treating 1900 civil time as UTC shifted sidereal time ~0.18 degrees.
    # Delta-T in 1900 is about -2 s, so TT - UT1 must be small and negative.
    snapshot = SkyfieldEphemeris().snapshot(datetime(1900, 1, 1, 12, tzinfo=UTC))
    assert -5 < snapshot.delta_t_seconds < 0


def test_naive_datetime_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        SkyfieldEphemeris().snapshot(datetime(2000, 1, 1, 12))


@pytest.mark.parametrize("year", [1800, 2200])
def test_out_of_range_rejected(year: int) -> None:
    with pytest.raises(EphemerisRangeError):
        SkyfieldEphemeris().snapshot(datetime(year, 1, 1, tzinfo=UTC))


def test_metadata_hash_matches_kernel_file() -> None:
    metadata = SkyfieldEphemeris().metadata()
    actual = hashlib.sha256((DATA_DIR / SKYFIELD_KERNEL).read_bytes()).hexdigest()
    assert metadata.kernel_sha256 == actual
    assert metadata.library == "skyfield"
