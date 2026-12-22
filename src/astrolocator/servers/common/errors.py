"""Structured API errors, and the birth-to-chart step (with its errors) every service needs."""

from typing import NoReturn

from fastapi import HTTPException

from astrolocator.astro.birth import (
    AmbiguousBirthTime,
    BirthDataError,
    BirthInput,
    NonexistentBirthTime,
    ResolvedBirth,
    UnknownTimezone,
    UtcCandidate,
    resolve_birth,
)
from astrolocator.astro.chart import Chart, compute_chart
from astrolocator.astro.ephemeris import EphemerisRangeError
from astrolocator.servers.common.schemas import ErrorBody
from astrolocator.servers.common.services import Services


def fail(
    status: int, code: str, message: str, candidates: list[UtcCandidate] | None = None
) -> NoReturn:
    body = ErrorBody(code=code, message=message, candidates=candidates)
    raise HTTPException(status_code=status, detail=body.model_dump(mode="json"))


def chart_for(birth: BirthInput, services: Services) -> tuple[ResolvedBirth, Chart]:
    try:
        resolved = resolve_birth(birth)
        return resolved, compute_chart(resolved.utc, services.ephemeris)
    except AmbiguousBirthTime as exc:
        fail(422, "ambiguous_birth_time", str(exc), candidates=exc.candidates)
    except NonexistentBirthTime as exc:
        fail(422, "nonexistent_birth_time", str(exc))
    except UnknownTimezone as exc:
        fail(422, "unknown_timezone", str(exc))
    except EphemerisRangeError as exc:
        fail(422, "date_out_of_range", str(exc))
    except BirthDataError as exc:
        fail(422, "invalid_birth_data", str(exc))
