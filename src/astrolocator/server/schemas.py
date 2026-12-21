"""Request/response bodies for the HTTP API.

Birth details travel in POST bodies (never URLs) and are never echoed back or logged:
responses carry the UTC instant, timezone and warnings, not the place name or coordinates.
"""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from astrolocator.astro.birth import BirthInput, ResolvedBirth, UtcCandidate
from astrolocator.astro.chart import Chart
from astrolocator.geo.cities import City
from astrolocator.geo.geocode import GeocodedPlace
from astrolocator.recommend.engine import ParetoPoint, PlaceAnalysis, RankedCity, StabilityReport

MAX_PLACES = 10
MAX_LIMIT = 50


class BirthRequest(BaseModel):
    birth: BirthInput


class ResolvedBirthOut(BaseModel):
    """What was resolved, minus the place: UTC instant, zone and any warnings."""

    utc: str
    timezone: str | None
    timezone_source: str
    utc_offset_seconds: int
    warnings: list[dict[str, str]]

    @classmethod
    def from_resolved(cls, resolved: ResolvedBirth) -> "ResolvedBirthOut":
        return cls(
            utc=resolved.utc.isoformat(),
            timezone=resolved.timezone,
            timezone_source=resolved.timezone_source,
            utc_offset_seconds=resolved.utc_offset_seconds,
            warnings=[w.model_dump() for w in resolved.warnings],
        )


class ChartResponse(BaseModel):
    birth: ResolvedBirthOut
    chart: Chart
    geojson: dict[str, object]


class PlaceInput(BaseModel):
    city_id: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    name: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _one_way_to_say_where(self) -> "PlaceInput":
        has_coordinates = self.latitude is not None and self.longitude is not None
        if (self.city_id is None) == (not has_coordinates):
            raise ValueError("give either city_id or both latitude and longitude")
        return self


class AnalyseRequest(BirthRequest):
    place: PlaceInput


class CompareRequest(BirthRequest):
    places: list[PlaceInput] = Field(min_length=2, max_length=MAX_PLACES)


class RecommendRequest(BirthRequest):
    mode: Literal["best", "custom", "balanced", "pareto"] = "best"
    objectives: list[str] = Field(min_length=1, max_length=8)
    # custom mode: relative priorities per objective (any positive scale)
    weights: dict[str, float] | None = None
    limit: int = Field(default=10, ge=1, le=MAX_LIMIT)


class RecommendResponse(BaseModel):
    birth: ResolvedBirthOut
    chart_id: str
    mode: str
    framework_version: str
    framework_hash: str
    ranked: list[RankedCity] | None = None
    pareto: list[ParetoPoint] | None = None


class AnalyseResponse(BaseModel):
    birth: ResolvedBirthOut
    analysis: PlaceAnalysis


class CompareResponse(BaseModel):
    birth: ResolvedBirthOut
    analyses: list[PlaceAnalysis]


class StabilityRequest(BirthRequest):
    objective: str
    top_n: int = Field(default=10, ge=1, le=MAX_LIMIT)


class StabilityResponse(BaseModel):
    birth: ResolvedBirthOut
    report: StabilityReport


class GeocodeRequest(BaseModel):
    query: str = Field(min_length=2, max_length=100)


class GeocodeResponse(BaseModel):
    places: list[GeocodedPlace]


class CitiesResponse(BaseModel):
    cities: list[City]


class ErrorBody(BaseModel):
    code: str
    message: str
    candidates: list[UtcCandidate] | None = None
