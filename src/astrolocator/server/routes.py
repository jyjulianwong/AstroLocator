from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query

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
from astrolocator.astro.chart import Chart, compute_chart, to_geojson
from astrolocator.astro.ephemeris import EphemerisRangeError
from astrolocator.geo.cities import City
from astrolocator.geo.geocode import GeocodingError
from astrolocator.recommend.engine import PlaceRef, city_ref, custom_place_ref
from astrolocator.recommend.framework import Framework
from astrolocator.server.schemas import (
    AnalyseRequest,
    AnalyseResponse,
    BirthRequest,
    ChartResponse,
    CitiesResponse,
    CompareRequest,
    CompareResponse,
    ErrorBody,
    GeocodeRequest,
    GeocodeResponse,
    PlaceInput,
    RecommendRequest,
    RecommendResponse,
    ResolvedBirthOut,
    StabilityRequest,
    StabilityResponse,
)
from astrolocator.server.services import Services, get_services

router = APIRouter(prefix="/v1")
ServicesDep = Annotated[Services, Depends(get_services)]


def _fail(
    status: int, code: str, message: str, candidates: list[UtcCandidate] | None = None
) -> NoReturn:
    body = ErrorBody(code=code, message=message, candidates=candidates)
    raise HTTPException(status_code=status, detail=body.model_dump(mode="json"))


def _chart_for(birth: BirthInput, services: Services) -> tuple[ResolvedBirth, Chart]:
    try:
        resolved = resolve_birth(birth)
        return resolved, compute_chart(resolved.utc, services.ephemeris)
    except AmbiguousBirthTime as exc:
        _fail(422, "ambiguous_birth_time", str(exc), candidates=exc.candidates)
    except NonexistentBirthTime as exc:
        _fail(422, "nonexistent_birth_time", str(exc))
    except UnknownTimezone as exc:
        _fail(422, "unknown_timezone", str(exc))
    except EphemerisRangeError as exc:
        _fail(422, "date_out_of_range", str(exc))
    except BirthDataError as exc:
        _fail(422, "invalid_birth_data", str(exc))


def _place_ref(place: PlaceInput, services: Services) -> PlaceRef:
    if place.city_id is not None:
        city = services.directory.get(place.city_id)
        if city is None:
            _fail(404, "unknown_city", f"No city with id {place.city_id!r}.")
        return city_ref(city)
    assert place.latitude is not None and place.longitude is not None
    return custom_place_ref(place.latitude, place.longitude, place.name)


def _objectives_ok(objectives: list[str], framework: Framework) -> None:
    unknown = [o for o in objectives if o not in framework.objectives]
    if unknown:
        _fail(
            422,
            "unknown_objective",
            f"Unknown objectives: {unknown}. Known: {list(framework.objectives)}.",
        )


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/framework")
def framework(services: ServicesDep) -> dict[str, object]:
    """The full interpretation framework, with its version and content hash."""
    return {"hash": services.framework.hash, **services.framework.model_dump(mode="json")}


@router.get("/cities", response_model=CitiesResponse)
def cities(
    services: ServicesDep,
    q: Annotated[str, Query(min_length=1, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=25)] = 10,
) -> CitiesResponse:
    return CitiesResponse(cities=services.directory.search(q, limit))


@router.get("/cities/{city_id}", response_model=City)
def city(city_id: str, services: ServicesDep) -> City:
    found = services.directory.get(city_id)
    if found is None:
        _fail(404, "unknown_city", f"No city with id {city_id!r}.")
    return found


@router.post("/geocode", response_model=GeocodeResponse)
def geocode(request: GeocodeRequest, services: ServicesDep) -> GeocodeResponse:
    try:
        return GeocodeResponse(places=services.geocoder.search(request.query))
    except GeocodingError:
        _fail(502, "geocoder_unavailable", "The place search service is unavailable right now.")


@router.post("/chart", response_model=ChartResponse)
def chart(request: BirthRequest, services: ServicesDep) -> ChartResponse:
    resolved, built = _chart_for(request.birth, services)
    return ChartResponse(
        birth=ResolvedBirthOut.from_resolved(resolved), chart=built, geojson=to_geojson(built)
    )


@router.post("/recommend", response_model=RecommendResponse, response_model_exclude_none=True)
def recommend(request: RecommendRequest, services: ServicesDep) -> RecommendResponse:
    _objectives_ok(request.objectives, services.framework)
    resolved, built = _chart_for(request.birth, services)
    engine = services.engine
    response = RecommendResponse(
        birth=ResolvedBirthOut.from_resolved(resolved),
        chart_id=built.chart_id,
        mode=request.mode,
        framework_version=services.framework.version,
        framework_hash=services.framework.hash,
    )
    try:
        if request.mode == "best":
            if len(request.objectives) != 1:
                _fail(422, "invalid_request", "Mode 'best' takes exactly one objective.")
            response.ranked = engine.best_fit(built, request.objectives[0], request.limit)
        elif request.mode == "custom":
            weights = request.weights or dict.fromkeys(request.objectives, 1.0)
            _objectives_ok(list(weights), services.framework)
            response.ranked = engine.custom(built, weights, request.limit)
        elif request.mode == "balanced":
            response.ranked = engine.balanced(built, request.objectives, request.limit)
        else:
            response.pareto = engine.pareto(built, request.objectives)[: request.limit]
    except ValueError as exc:
        _fail(422, "invalid_request", str(exc))
    return response


@router.post("/cities/analyse", response_model=AnalyseResponse)
def analyse(request: AnalyseRequest, services: ServicesDep) -> AnalyseResponse:
    resolved, built = _chart_for(request.birth, services)
    analysis = services.engine.analyse_place(built, _place_ref(request.place, services))
    return AnalyseResponse(birth=ResolvedBirthOut.from_resolved(resolved), analysis=analysis)


@router.post("/compare", response_model=CompareResponse)
def compare(request: CompareRequest, services: ServicesDep) -> CompareResponse:
    refs = [_place_ref(p, services) for p in request.places]
    resolved, built = _chart_for(request.birth, services)
    return CompareResponse(
        birth=ResolvedBirthOut.from_resolved(resolved),
        analyses=services.engine.compare(built, refs),
    )


@router.post("/stability", response_model=StabilityResponse)
def stability(request: StabilityRequest, services: ServicesDep) -> StabilityResponse:
    """How much do the top cities depend on the birth time? Needs an approximate time."""
    _objectives_ok([request.objective], services.framework)
    window = request.birth.approx_window_minutes
    if request.birth.time_accuracy != "approximate" or window is None:
        _fail(422, "invalid_request", "Stability needs time_accuracy 'approximate' and a window.")
    resolved, _ = _chart_for(request.birth, services)
    report = services.engine.stability(resolved.utc, request.objective, window, request.top_n)
    return StabilityResponse(birth=ResolvedBirthOut.from_resolved(resolved), report=report)
