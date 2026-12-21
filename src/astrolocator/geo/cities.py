"""The bundled city dataset and search over it.

The recommendation engine never depends on this list: any (latitude, longitude) can be
analysed. The dataset exists to seed rankings and to power instant search; places outside
it are resolved through the geocoder (`geo/geocode.py`).
"""

import csv
import unicodedata
from functools import lru_cache
from importlib import resources

from pydantic import BaseModel


class City(BaseModel):
    id: str
    name: str
    country_code: str
    latitude: float
    longitude: float
    population: int | None = None
    timezone: str | None = None
    alt_names: tuple[str, ...] = ()


def fold(text: str) -> str:
    """Case- and accent-insensitive form used for matching ("Zürich" == "zurich")."""
    stripped = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join((stripped or text).casefold().replace("-", " ").split())


class CityDirectory:
    def __init__(self, cities: list[City]) -> None:
        ids = [c.id for c in cities]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate city ids")
        self.cities = cities
        self._by_id = {c.id: c for c in cities}
        self._keys = [(c, fold(c.name), [fold(a) for a in c.alt_names]) for c in cities]

    def get(self, city_id: str) -> City | None:
        return self._by_id.get(city_id)

    def search(self, query: str, limit: int = 10) -> list[City]:
        """Exact name, then name prefix, then alternate-name match, then substring;
        ties broken by population."""
        q = fold(query)
        if not q:
            return []
        ranked: list[tuple[int, int, City]] = []
        for city, name, alts in self._keys:
            if name == q:
                rank = 0
            elif name.startswith(q):
                rank = 1
            elif q in alts:
                rank = 2
            elif q in name or any(a.startswith(q) for a in alts):
                rank = 3
            else:
                continue
            ranked.append((rank, -(city.population or 0), city))
        ranked.sort(key=lambda item: (item[0], item[1], item[2].id))
        return [city for _, _, city in ranked[:limit]]


@lru_cache(maxsize=1)
def load_cities() -> CityDirectory:
    text = resources.files("astrolocator.data").joinpath("cities.csv").read_text(encoding="utf-8")
    cities = [
        City(
            id=row["id"],
            name=row["name"],
            country_code=row["country_code"],
            latitude=float(row["latitude"]),
            longitude=float(row["longitude"]),
            population=int(row["population"]) if row["population"] else None,
            timezone=row["timezone"] or None,
            alt_names=tuple(a for a in row["alt_names"].split("|") if a),
        )
        for row in csv.DictReader(text.splitlines())
    ]
    return CityDirectory(cities)
