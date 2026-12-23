import logging
from collections.abc import Iterator

import httpx
import pytest
from fastapi.testclient import TestClient

from astrolocator.geo.geocode import Geocoder
from astrolocator.servers.astrocartography.app import app
from astrolocator.servers.common.services import Services, get_services

SECRET_PLACE = "Zzyzx Secret Birthplace"
BIRTH = {
    "birth_date": "2000-11-04",
    "birth_time": "17:03:00",
    "place_name": SECRET_PLACE,
    "latitude": 1.2833,
    "longitude": 103.8508,
}


def geocoder_stub(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "results": [
                {
                    "name": "Paris",
                    "latitude": 48.85,
                    "longitude": 2.35,
                    "country": "France",
                    "country_code": "FR",
                    "timezone": "Europe/Paris",
                }
            ]
        },
    )


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    real = get_services()
    stubbed = Services(
        ephemeris=real.ephemeris,
        directory=real.directory,
        framework=real.framework,
        engine=real.engine,
        geocoder=Geocoder(client=httpx.Client(transport=httpx.MockTransport(geocoder_stub))),
    )
    app.dependency_overrides[get_services] = lambda: stubbed
    yield TestClient(app, client=("81.2.69.142", 50000))
    app.dependency_overrides.clear()


def test_health(client: TestClient) -> None:
    assert client.get("/astrocartography/v1/health").json() == {"status": "ok"}


def test_chart(client: TestClient) -> None:
    response = client.post("/astrocartography/v1/chart", json={"birth": BIRTH})
    assert response.status_code == 200
    body = response.json()
    assert body["birth"]["utc"].startswith("2000-11-04T09:03:00")
    assert body["birth"]["timezone"] == "Asia/Singapore"
    assert len(body["chart"]["lines"]) == 40
    assert len(body["geojson"]["features"]) == 40
    assert body["chart"]["chart_id"].startswith("chart_")


def test_birth_place_is_never_echoed_or_logged(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        response = client.post("/astrocartography/v1/chart", json={"birth": BIRTH})
    assert SECRET_PLACE not in response.text
    assert "1.2833" not in response.text
    assert SECRET_PLACE not in caplog.text and "103.8508" not in caplog.text


def test_same_instant_same_chart_id(client: TestClient) -> None:
    other = {
        **BIRTH,
        "place_name": "Elsewhere",
        "latitude": 51.5,
        "longitude": -0.12,
        "utc_offset_minutes": 480,
    }
    a = client.post("/astrocartography/v1/chart", json={"birth": BIRTH}).json()["chart"]["chart_id"]
    b = client.post("/astrocartography/v1/chart", json={"birth": other}).json()["chart"]["chart_id"]
    assert a == b


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        (
            {
                "birth_date": "2021-03-28",
                "birth_time": "01:30:00",
                "latitude": 51.5,
                "longitude": -0.1,
            },
            "nonexistent_birth_time",
        ),
        (
            {
                "birth_date": "2021-10-31",
                "birth_time": "01:30:00",
                "latitude": 51.5,
                "longitude": -0.1,
            },
            "ambiguous_birth_time",
        ),
        ({"birth_date": "1700-01-01"}, "date_out_of_range"),
        ({"timezone": "Mars/Olympus"}, "unknown_timezone"),
    ],
)
def test_birth_errors_are_structured(
    client: TestClient, changes: dict[str, str], code: str
) -> None:
    response = client.post("/astrocartography/v1/chart", json={"birth": {**BIRTH, **changes}})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == code


def test_ambiguous_time_offers_both_candidates_and_fold_resolves(client: TestClient) -> None:
    london = {
        **BIRTH,
        "birth_date": "2021-10-31",
        "birth_time": "01:30:00",
        "latitude": 51.5,
        "longitude": -0.1,
    }
    detail = client.post("/astrocartography/v1/chart", json={"birth": london}).json()["detail"]
    assert len(detail["candidates"]) == 2
    assert (
        client.post("/astrocartography/v1/chart", json={"birth": {**london, "fold": 1}}).status_code
        == 200
    )


def test_missing_birth_time_is_rejected(client: TestClient) -> None:
    broken = {k: v for k, v in BIRTH.items() if k != "birth_time"}
    assert client.post("/astrocartography/v1/chart", json={"birth": broken}).status_code == 422


def test_recommend_best(client: TestClient) -> None:
    response = client.post(
        "/astrocartography/v1/recommend",
        json={"birth": BIRTH, "mode": "best", "objectives": ["career"], "limit": 3},
    )
    assert response.status_code == 200
    body = response.json()
    assert [r["rank"] for r in body["ranked"]] == [1, 2, 3]
    assert body["framework_version"] == "0.1.1"
    assert "pareto" not in body
    contribution = body["ranked"][0]["analysis"]["objectives"]["career"]["score"]["contributions"][
        0
    ]
    assert {
        "evidence_id",
        "body",
        "angle",
        "distance_km",
        "contribution",
        "theme",
    } <= contribution.keys()


def test_recommend_modes(client: TestClient) -> None:
    objectives = ["career", "love"]
    custom = client.post(
        "/astrocartography/v1/recommend",
        json={
            "birth": BIRTH,
            "mode": "custom",
            "objectives": objectives,
            "weights": {"career": 70, "love": 30},
            "limit": 5,
        },
    )
    balanced = client.post(
        "/astrocartography/v1/recommend",
        json={"birth": BIRTH, "mode": "balanced", "objectives": objectives, "limit": 5},
    )
    pareto = client.post(
        "/astrocartography/v1/recommend",
        json={"birth": BIRTH, "mode": "pareto", "objectives": objectives, "limit": 5},
    )
    assert len(custom.json()["ranked"]) == len(balanced.json()["ranked"]) == 5
    assert 1 <= len(pareto.json()["pareto"]) <= 5


@pytest.mark.parametrize(
    "payload",
    [
        {"mode": "best", "objectives": ["wealth"]},
        {"mode": "best", "objectives": ["career", "love"]},
        {"mode": "custom", "objectives": ["career"], "weights": {"career": -1}},
        {"mode": "best", "objectives": ["career"], "limit": 500},
    ],
)
def test_recommend_validation(client: TestClient, payload: dict[str, object]) -> None:
    assert (
        client.post("/astrocartography/v1/recommend", json={"birth": BIRTH, **payload}).status_code
        == 422
    )


def test_analyse_city_and_arbitrary_place(client: TestClient) -> None:
    city = client.post(
        "/astrocartography/v1/cities/analyse",
        json={"birth": BIRTH, "place": {"city_id": "paris-fr"}},
    )
    assert city.status_code == 200
    analysis = city.json()["analysis"]
    assert analysis["place"]["in_reference_set"] is True
    assert len(analysis["proximities"]) == 40
    arbitrary = client.post(
        "/astrocartography/v1/cities/analyse",
        json={"birth": BIRTH, "place": {"latitude": 46.2, "longitude": 6.15, "name": "Geneva"}},
    )
    assert arbitrary.json()["analysis"]["place"]["in_reference_set"] is False


@pytest.mark.parametrize(
    "place", [{}, {"city_id": "paris-fr", "latitude": 1, "longitude": 2}, {"latitude": 1}]
)
def test_place_input_validation(client: TestClient, place: dict[str, object]) -> None:
    assert (
        client.post(
            "/astrocartography/v1/cities/analyse", json={"birth": BIRTH, "place": place}
        ).status_code
        == 422
    )


def test_unknown_city(client: TestClient) -> None:
    response = client.post(
        "/astrocartography/v1/cities/analyse",
        json={"birth": BIRTH, "place": {"city_id": "atlantis-xx"}},
    )
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "unknown_city"


def test_compare(client: TestClient) -> None:
    places = [
        {"city_id": "london-gb"},
        {"city_id": "tokyo-jp"},
        {"latitude": -33.9, "longitude": 18.4},
    ]
    response = client.post("/astrocartography/v1/compare", json={"birth": BIRTH, "places": places})
    assert response.status_code == 200
    assert [a["place"]["key"] for a in response.json()["analyses"]][:2] == ["london-gb", "tokyo-jp"]
    assert (
        client.post(
            "/astrocartography/v1/compare", json={"birth": BIRTH, "places": places[:1]}
        ).status_code
        == 422
    )


def test_stability_requires_an_approximate_time(client: TestClient) -> None:
    exact = client.post(
        "/astrocartography/v1/stability", json={"birth": BIRTH, "objective": "career"}
    )
    assert exact.status_code == 422
    approximate = {**BIRTH, "time_accuracy": "approximate", "approx_window_minutes": 2}
    response = client.post(
        "/astrocartography/v1/stability",
        json={"birth": approximate, "objective": "career", "top_n": 3},
    )
    assert response.status_code == 200
    assert response.json()["report"]["window_minutes"] == 2


def test_cities_search_and_get(client: TestClient) -> None:
    assert (
        client.get("/astrocartography/v1/cities", params={"q": "tokyo"}).json()["cities"][0]["id"]
        == "tokyo-jp"
    )
    assert client.get("/astrocartography/v1/cities/tokyo-jp").json()["country_code"] == "JP"
    assert client.get("/astrocartography/v1/cities/nope").status_code == 404
    assert client.get("/astrocartography/v1/cities").status_code == 422


def test_framework_endpoint(client: TestClient) -> None:
    body = client.get("/astrocartography/v1/framework").json()
    assert body["version"] == "0.1.1" and len(body["hash"]) == 64 and body["rules"]


def test_geocode(client: TestClient) -> None:
    response = client.post("/astrocartography/v1/geocode", json={"query": "Paris"})
    assert response.json()["places"][0]["name"] == "Paris"
    assert client.post("/astrocartography/v1/geocode", json={"query": "a"}).status_code == 422
