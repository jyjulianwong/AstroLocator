from collections.abc import Callable
from datetime import UTC, datetime

import httpx
import pytest

from astrolocator.agents.astro_guide_agent.context import AgentContext
from astrolocator.astro.chart import compute_chart
from astrolocator.astro.ephemeris import SkyfieldEphemeris
from astrolocator.geo.cities import load_cities
from astrolocator.geo.geocode import Geocoder
from astrolocator.recommend.engine import RecommendationEngine
from astrolocator.recommend.framework import load_framework

BIRTH_MOMENT = datetime(2000, 11, 4, 9, 3, tzinfo=UTC)


def _geocoder_stub(request: httpx.Request) -> httpx.Response:
    if request.url.params["name"] == "Atlantis":
        return httpx.Response(200, json={})
    return httpx.Response(
        200,
        json={
            "results": [
                {
                    "name": "Geneva",
                    "latitude": 46.2,
                    "longitude": 6.15,
                    "country": "Switzerland",
                    "country_code": "CH",
                    "timezone": "Europe/Zurich",
                }
            ]
        },
    )


@pytest.fixture(scope="session")
def engine() -> RecommendationEngine:
    return RecommendationEngine(load_framework(), load_cities(), SkyfieldEphemeris())


@pytest.fixture
def make_context(engine: RecommendationEngine) -> Callable[[], AgentContext]:
    def build() -> AgentContext:
        return AgentContext(
            chart=compute_chart(BIRTH_MOMENT, engine.ephemeris),
            engine=engine,
            directory=engine.directory,
            framework=engine.framework,
            geocoder=Geocoder(client=httpx.Client(transport=httpx.MockTransport(_geocoder_stub))),
        )

    return build
