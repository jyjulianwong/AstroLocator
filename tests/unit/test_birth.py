from datetime import UTC, date, datetime, time

import pytest
from pydantic import ValidationError

from astrolocator.astro.birth import (
    AmbiguousBirthTime,
    BirthInput,
    NonexistentBirthTime,
    UnknownTimezone,
    resolve_birth,
)

LONDON = {"place_name": "London", "latitude": 51.5072, "longitude": -0.1276}
SINGAPORE = {"place_name": "Singapore", "latitude": 1.2833, "longitude": 103.8508}


def make(d: date, t: time, **extra: object) -> BirthInput:
    return BirthInput.model_validate({"birth_date": d, "birth_time": t, **LONDON, **extra})


def test_timezone_derived_from_coordinates() -> None:
    resolved = resolve_birth(make(date(2000, 6, 1), time(12, 0)))
    assert resolved.timezone == "Europe/London"
    assert resolved.timezone_source == "coordinates"
    assert resolved.utc == datetime(2000, 6, 1, 11, 0, tzinfo=UTC)  # BST
    assert resolved.warnings == []


def test_winter_uses_gmt() -> None:
    resolved = resolve_birth(make(date(2000, 12, 1), time(12, 0)))
    assert resolved.utc == datetime(2000, 12, 1, 12, 0, tzinfo=UTC)


def test_singapore_modern_and_historical_offsets() -> None:
    modern = BirthInput.model_validate(
        {"birth_date": date(2000, 11, 4), "birth_time": time(17, 3), **SINGAPORE}
    )
    assert resolve_birth(modern).utc == datetime(2000, 11, 4, 9, 3, tzinfo=UTC)
    # Singapore ran on UTC+07:30 until 1982: the current zone must not be assumed.
    old = BirthInput.model_validate(
        {"birth_date": date(1981, 6, 1), "birth_time": time(12, 0), **SINGAPORE}
    )
    resolved = resolve_birth(old)
    assert resolved.utc_offset_seconds == 7.5 * 3600
    assert resolved.utc == datetime(1981, 6, 1, 4, 30, tzinfo=UTC)


def test_southern_hemisphere_dst() -> None:
    sydney = {"place_name": "Sydney", "latitude": -33.8688, "longitude": 151.2093}
    january = BirthInput.model_validate(
        {"birth_date": date(2020, 1, 15), "birth_time": time(12, 0), **sydney}
    )
    assert resolve_birth(january).utc_offset_seconds == 11 * 3600
    july = BirthInput.model_validate(
        {"birth_date": date(2020, 7, 15), "birth_time": time(12, 0), **sydney}
    )
    assert resolve_birth(july).utc_offset_seconds == 10 * 3600


def test_dst_gap_is_rejected() -> None:
    with pytest.raises(NonexistentBirthTime):
        resolve_birth(make(date(2021, 3, 28), time(1, 30)))


def test_dst_fold_requires_a_choice() -> None:
    with pytest.raises(AmbiguousBirthTime) as caught:
        resolve_birth(make(date(2021, 10, 31), time(1, 30)))
    first, second = caught.value.candidates
    assert first.utc == datetime(2021, 10, 31, 0, 30, tzinfo=UTC)
    assert second.utc == datetime(2021, 10, 31, 1, 30, tzinfo=UTC)


@pytest.mark.parametrize(("fold", "hour"), [(0, 0), (1, 1)])
def test_dst_fold_choice(fold: int, hour: int) -> None:
    resolved = resolve_birth(make(date(2021, 10, 31), time(1, 30), fold=fold))
    assert resolved.utc == datetime(2021, 10, 31, hour, 30, tzinfo=UTC)


def test_fold_is_ignored_when_unambiguous() -> None:
    resolved = resolve_birth(make(date(2021, 6, 1), time(12, 0), fold=1))
    assert resolved.utc == datetime(2021, 6, 1, 11, 0, tzinfo=UTC)


def test_pre_1970_warns() -> None:
    resolved = resolve_birth(make(date(1950, 6, 1), time(12, 0)))
    assert [w.code for w in resolved.warnings] == ["historical_timezone"]


def test_local_mean_time_warns() -> None:
    resolved = resolve_birth(make(date(1800, 6, 1), time(12, 0)))
    assert [w.code for w in resolved.warnings] == ["local_mean_time"]


def test_explicit_offset_wins() -> None:
    resolved = resolve_birth(make(date(2021, 3, 28), time(1, 30), utc_offset_minutes=0))
    assert resolved.timezone is None
    assert resolved.timezone_source == "offset_override"
    assert resolved.utc == datetime(2021, 3, 28, 1, 30, tzinfo=UTC)


def test_explicit_timezone_wins_over_coordinates() -> None:
    resolved = resolve_birth(make(date(2000, 12, 1), time(12, 0), timezone="Asia/Tokyo"))
    assert resolved.timezone_source == "explicit"
    assert resolved.utc == datetime(2000, 12, 1, 3, 0, tzinfo=UTC)


def test_unknown_timezone_name() -> None:
    with pytest.raises(UnknownTimezone):
        resolve_birth(make(date(2000, 1, 1), time(12, 0), timezone="Mars/Olympus"))


def test_open_ocean_needs_a_timezone() -> None:
    ocean = BirthInput(
        birth_date=date(2000, 1, 1),
        birth_time=time(12, 0),
        place_name="Mid-Atlantic",
        latitude=30.0,
        longitude=-40.0,
    )
    # timezonefinder returns the nautical Etc/GMT-3 style zones for ocean points.
    assert resolve_birth(ocean).timezone is not None


@pytest.mark.parametrize(
    "extra",
    [
        {"latitude": 91},
        {"longitude": -181},
        {"birth_date": date(2999, 1, 1)},
        {"birth_time": time(12, 0, tzinfo=UTC)},
        {"time_accuracy": "approximate"},
        {"approx_window_minutes": 30},
        {"utc_offset_minutes": 24 * 60},
    ],
)
def test_validation_rejects(extra: dict[str, object]) -> None:
    payload = {"birth_date": date(2000, 1, 1), "birth_time": time(12, 0), **LONDON, **extra}
    with pytest.raises(ValidationError):
        BirthInput.model_validate(payload)


def test_approximate_with_window() -> None:
    birth = make(
        date(2000, 1, 1), time(12, 0), time_accuracy="approximate", approx_window_minutes=60
    )
    assert birth.approx_window_minutes == 60
