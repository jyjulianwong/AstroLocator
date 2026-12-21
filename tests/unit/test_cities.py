import math

import httpx
import pytest

from astrolocator.geo.cities import City, CityDirectory, fold, load_cities
from astrolocator.geo.geocode import Geocoder, GeocodingError
from astrolocator.geo.proximity import Place, haversine_km


def test_dataset_size_and_integrity() -> None:
    directory = load_cities()
    assert 100 <= len(directory.cities) <= 300
    ids = {c.id for c in directory.cities}
    assert len(ids) == len(directory.cities)
    for city in directory.cities:
        assert -90 <= city.latitude <= 90 and -180 <= city.longitude <= 180
        assert len(city.country_code) == 2
        assert city.timezone


def test_no_near_duplicate_cities() -> None:
    cities = load_cities().cities
    for i, a in enumerate(cities):
        for b in cities[i + 1 :]:
            distance = haversine_km(
                Place(latitude=a.latitude, longitude=a.longitude),
                Place(latitude=b.latitude, longitude=b.longitude),
            )
            assert distance > 20, (a.id, b.id)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("london", "london-gb"),
        ("LONDON", "london-gb"),
        ("tokyo", "tokyo-jp"),
        ("singapore", "singapore-sg"),
        ("sydney", "sydney-au"),
        ("paris", "paris-fr"),
        ("zurich", None),  # may not be in the top set: must not error
    ],
)
def test_search(query: str, expected: str | None) -> None:
    results = load_cities().search(query)
    if expected:
        assert results[0].id == expected
    else:
        assert isinstance(results, list)


def test_search_is_accent_insensitive_and_ranked() -> None:
    directory = CityDirectory(
        [
            City(
                id="a-xx",
                name="Zürich",
                country_code="CH",
                latitude=47.4,
                longitude=8.5,
                population=400_000,
            ),
            City(
                id="b-xx",
                name="Zurichville",
                country_code="US",
                latitude=1.0,
                longitude=1.0,
                population=900_000,
            ),
            City(
                id="c-xx",
                name="Big",
                country_code="US",
                latitude=2.0,
                longitude=2.0,
                population=5,
                alt_names=("Zurich",),
            ),
        ]
    )
    # folded exact name, then name prefix, then alternate name
    assert [c.id for c in directory.search("zurich")] == ["a-xx", "b-xx", "c-xx"]
    assert directory.search("") == []
    assert fold("Zürich-Nord") == "zurich nord"


def test_duplicate_ids_rejected() -> None:
    city = City(id="x", name="X", country_code="XX", latitude=0, longitude=0)
    with pytest.raises(ValueError, match="duplicate"):
        CityDirectory([city, city])


def _geocoder(handler: httpx.MockTransport) -> Geocoder:
    return Geocoder(client=httpx.Client(transport=handler))


def test_geocoder_parses_and_filters_by_qualifier() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["name"] == "Paris"
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "name": "Paris",
                        "latitude": 33.66,
                        "longitude": -95.55,
                        "country": "United States",
                        "country_code": "US",
                        "admin1": "Texas",
                        "timezone": "America/Chicago",
                    },
                    {
                        "name": "Paris",
                        "latitude": 48.85,
                        "longitude": 2.35,
                        "country": "France",
                        "country_code": "FR",
                        "admin1": "Île-de-France",
                        "timezone": "Europe/Paris",
                        "population": 2138551,
                    },
                    {"name": "broken"},
                ]
            },
        )

    places = _geocoder(httpx.MockTransport(handler)).search("Paris, France")
    assert len(places) == 1
    assert places[0].label == "Paris, Île-de-France, France"
    assert places[0].timezone == "Europe/Paris"
    assert math.isclose(places[0].latitude, 48.85)


def test_geocoder_short_query_and_empty_results() -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json={}))
    geocoder = _geocoder(transport)
    assert geocoder.search("a") == []
    assert geocoder.search("Nowhere") == []


def test_geocoder_provider_failure() -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(503))
    with pytest.raises(GeocodingError):
        _geocoder(transport).search("London")
