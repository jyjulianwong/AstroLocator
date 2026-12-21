"""Birth input validation and local-time -> UTC resolution.

The birthplace's timezone is derived offline from its coordinates (timezonefinder) and
applied with the IANA database (`zoneinfo` + `tzdata`), so historical offsets and DST
rules for the birth date are used, never the user's current timezone. Local times that
don't exist (DST gap) or happen twice (DST fold) are errors the caller must resolve;
nothing is silently guessed. Dates before 1970 or in a local-mean-time era carry
warnings, because the tz database is less reliable there; an explicit UTC offset
overrides it.
"""

from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator, model_validator
from timezonefinder import TimezoneFinder

# Before this date the tz database is built from historical research with known gaps
# (and many zones were not yet defined from the 1970 cut-off the database guarantees).
RELIABLE_TZ_FROM = date(1970, 1, 1)
MAX_APPROX_WINDOW_MINUTES = 12 * 60


class BirthDataError(ValueError):
    """The birth data can't be resolved to a single UTC instant."""


class UnknownTimezone(BirthDataError):
    """No timezone could be determined (e.g. coordinates over open ocean)."""


class NonexistentBirthTime(BirthDataError):
    """The local time was skipped by a clock change (DST gap) in that timezone."""


class UtcCandidate(BaseModel):
    fold: Literal[0, 1]
    utc: datetime
    utc_offset_seconds: int


class AmbiguousBirthTime(BirthDataError):
    """The local time occurred twice (DST fold); the caller must choose `fold`."""

    def __init__(self, message: str, candidates: list[UtcCandidate]) -> None:
        super().__init__(message)
        self.candidates = candidates


class BirthInput(BaseModel):
    """What the user provides. The birth time is required: every line's longitude moves
    15 degrees per hour of birth time, so an unknown time yields no usable map."""

    birth_date: date
    birth_time: time
    place_name: str = Field(min_length=1, max_length=200)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    # Derived from the coordinates when omitted.
    timezone: str | None = None
    # Explicit offset east of UTC; wins over any timezone (for gaps in the tz database).
    utc_offset_minutes: int | None = Field(default=None, ge=-14 * 60, le=14 * 60)
    # Chooses between the two instants of a repeated local time: 0 = first, 1 = second.
    fold: Literal[0, 1] | None = None
    time_accuracy: Literal["exact", "approximate"] = "exact"
    approx_window_minutes: int | None = Field(default=None, ge=1, le=MAX_APPROX_WINDOW_MINUTES)

    @field_validator("birth_time")
    @classmethod
    def _naive_time(cls, value: time) -> time:
        if value.tzinfo is not None:
            raise ValueError("birth_time must be a local wall-clock time without a timezone")
        return value

    @field_validator("birth_date")
    @classmethod
    def _not_future(cls, value: date) -> date:
        if value > datetime.now(UTC).date() + timedelta(days=1):
            raise ValueError("birth_date is in the future")
        return value

    @model_validator(mode="after")
    def _window_matches_accuracy(self) -> "BirthInput":
        if self.time_accuracy == "approximate" and self.approx_window_minutes is None:
            raise ValueError("approx_window_minutes is required when time_accuracy is approximate")
        if self.time_accuracy == "exact" and self.approx_window_minutes is not None:
            raise ValueError("approx_window_minutes only applies to approximate birth times")
        return self


class BirthWarning(BaseModel):
    code: Literal["historical_timezone", "local_mean_time", "timezone_changed_by_user"]
    message: str


class ResolvedBirth(BaseModel):
    local: datetime  # naive wall-clock time as entered
    utc: datetime  # timezone-aware, UTC
    timezone: str | None  # None when an explicit offset was used
    timezone_source: Literal["explicit", "coordinates", "offset_override"]
    utc_offset_seconds: int
    warnings: list[BirthWarning] = Field(default_factory=list)


@lru_cache(maxsize=1)
def _finder() -> TimezoneFinder:
    return TimezoneFinder()


def timezone_for(latitude: float, longitude: float) -> str:
    name = _finder().timezone_at(lat=latitude, lng=longitude)
    if name is None:
        raise UnknownTimezone(
            f"No timezone found at ({latitude}, {longitude}); provide a timezone or UTC offset."
        )
    return name


def resolve_birth(birth: BirthInput) -> ResolvedBirth:
    """Resolve the local birth time to a single UTC instant, or raise `BirthDataError`."""
    local = datetime.combine(birth.birth_date, birth.birth_time)

    if birth.utc_offset_minutes is not None:
        offset = timedelta(minutes=birth.utc_offset_minutes)
        return ResolvedBirth(
            local=local,
            utc=(local - offset).replace(tzinfo=UTC),
            timezone=None,
            timezone_source="offset_override",
            utc_offset_seconds=int(offset.total_seconds()),
            warnings=_date_warnings(birth.birth_date, None),
        )

    source: Literal["explicit", "coordinates"]
    if birth.timezone is not None:
        name, source = birth.timezone, "explicit"
    else:
        name, source = timezone_for(birth.latitude, birth.longitude), "coordinates"
    try:
        zone = ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise UnknownTimezone(f"Unknown timezone {name!r}.") from exc

    first = local.replace(tzinfo=zone, fold=0)
    second = local.replace(tzinfo=zone, fold=1)
    if first.astimezone(UTC).astimezone(zone).replace(tzinfo=None) != local:
        raise NonexistentBirthTime(
            f"{local.isoformat()} does not exist in {name}: the clocks skipped it. "
            "Check the time, or enter a UTC offset."
        )
    if first.utcoffset() != second.utcoffset():
        candidates = [
            UtcCandidate(
                fold=0,
                utc=first.astimezone(UTC),
                utc_offset_seconds=int(_offset(first).total_seconds()),
            ),
            UtcCandidate(
                fold=1,
                utc=second.astimezone(UTC),
                utc_offset_seconds=int(_offset(second).total_seconds()),
            ),
        ]
        if birth.fold is None:
            raise AmbiguousBirthTime(
                f"{local.isoformat()} happened twice in {name} (clocks went back). "
                "Say whether it was the first or second occurrence.",
                candidates,
            )
        chosen = second if birth.fold == 1 else first
    else:
        chosen = first

    return ResolvedBirth(
        local=local,
        utc=chosen.astimezone(UTC),
        timezone=name,
        timezone_source=source,
        utc_offset_seconds=int(_offset(chosen).total_seconds()),
        warnings=_date_warnings(birth.birth_date, chosen),
    )


def _offset(moment: datetime) -> timedelta:
    offset = moment.utcoffset()
    assert offset is not None  # always set for a ZoneInfo-aware datetime
    return offset


def _date_warnings(day: date, moment: datetime | None) -> list[BirthWarning]:
    warnings: list[BirthWarning] = []
    if moment is not None and moment.tzname() == "LMT":
        warnings.append(
            BirthWarning(
                code="local_mean_time",
                message="This date uses local mean time, before standardised time zones. "
                "Check the birth time and consider entering a UTC offset.",
            )
        )
    elif day < RELIABLE_TZ_FROM:
        warnings.append(
            BirthWarning(
                code="historical_timezone",
                message="Time zone rules before 1970 are less reliable. "
                "If you know the UTC offset at birth, enter it.",
            )
        )
    return warnings
