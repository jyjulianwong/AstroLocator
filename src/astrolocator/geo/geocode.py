"""Place search for arbitrary locations, via the Open-Meteo geocoding API (keyless).

Used for birthplaces and for cities outside the bundled dataset. The provider is behind
`Geocoder`, so another one can replace it with a settings change.
"""

from typing import Any

import httpx
from pydantic import BaseModel

DEFAULT_BASE_URL = "https://geocoding-api.open-meteo.com/v1"
# Identifies the app without any personal details.
USER_AGENT = "astrolocator"


class GeocodedPlace(BaseModel):
    name: str
    label: str  # "Paris, Île-de-France, France"
    latitude: float
    longitude: float
    country_code: str | None = None
    timezone: str | None = None
    population: int | None = None


class GeocodingError(RuntimeError):
    """The provider failed or returned something unusable."""


class Geocoder:
    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        client: httpx.Client | None = None,
        timeout_seconds: float = 8.0,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._client = client or httpx.Client(
            timeout=timeout_seconds, headers={"User-Agent": USER_AGENT}
        )

    def search(self, query: str, limit: int = 8, language: str = "en") -> list[GeocodedPlace]:
        query = " ".join(query.split())
        if len(query) < 2:
            return []
        # Open-Meteo matches on the place name only; "Paris, France" is searched as
        # "Paris" and the remaining parts are matched against country/region fields.
        name, *qualifiers = [part.strip() for part in query.split(",") if part.strip()]
        try:
            response = self._client.get(
                f"{self._base}/search",
                params={"name": name, "count": 20, "language": language, "format": "json"},
            )
            response.raise_for_status()
            payload: dict[str, Any] = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise GeocodingError(f"geocoding request failed: {exc}") from exc

        places: list[GeocodedPlace] = []
        for item in payload.get("results") or []:
            if not _matches(item, qualifiers):
                continue
            try:
                places.append(_place(item))
            except (KeyError, TypeError, ValueError):
                continue  # skip malformed entries rather than failing the search
            if len(places) >= limit:
                break
        return places


def _matches(item: dict[str, Any], qualifiers: list[str]) -> bool:
    haystack = {
        str(item.get(field) or "").casefold()
        for field in ("country", "country_code", "admin1", "admin2", "admin3")
    }
    return all(q.casefold() in haystack for q in qualifiers)


def _place(item: dict[str, Any]) -> GeocodedPlace:
    parts = [item["name"], item.get("admin1"), item.get("country")]
    return GeocodedPlace(
        name=item["name"],
        label=", ".join(dict.fromkeys(str(p) for p in parts if p)),
        latitude=float(item["latitude"]),
        longitude=float(item["longitude"]),
        country_code=item.get("country_code"),
        timezone=item.get("timezone"),
        population=item.get("population"),
    )
