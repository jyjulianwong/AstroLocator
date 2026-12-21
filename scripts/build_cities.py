"""Builds src/astrolocator/data/cities.csv from GeoNames' cities15000 dump.

    uv run python scripts/build_cities.py

Selection: the most populous cities plus larger national capitals, then near-duplicates
(metro-area fragments within DEDUPE_KM of a bigger selected city) are dropped. The output is
committed; GeoNames data is CC BY 4.0 (see src/astrolocator/data/ATTRIBUTION.md).
"""

import csv
import io
import math
import re
import unicodedata
import urllib.request
import zipfile
from pathlib import Path

URL = "https://download.geonames.org/export/dump/cities15000.zip"
OUT = Path(__file__).resolve().parent.parent / "src/astrolocator/data/cities.csv"

TOP_BY_POPULATION = 220
CAPITAL_MIN_POPULATION = 400_000
DEDUPE_KM = 40.0
MAX_ALT_NAMES = 12


def ascii_fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def slug(name: str, country: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", ascii_fold(name).lower()).strip("-")
    return f"{base}-{country.lower()}"


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + (
        math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def main() -> None:
    with urllib.request.urlopen(URL, timeout=120) as response:  # noqa: S310
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    rows = []
    for line in archive.read("cities15000.txt").decode().splitlines():
        f = line.split("\t")
        rows.append(
            {
                "geonameid": f[0],
                "name": f[1],
                "ascii": f[2],
                "alts": f[3].split(",") if f[3] else [],
                "lat": float(f[4]),
                "lon": float(f[5]),
                "code": f[7],
                "country": f[8],
                "population": int(f[14] or 0),
                "timezone": f[17],
            }
        )
    rows.sort(key=lambda r: -int(r["population"]))
    chosen = rows[:TOP_BY_POPULATION]
    seen = {r["geonameid"] for r in chosen}
    chosen += [
        r
        for r in rows[TOP_BY_POPULATION:]
        if r["code"] == "PPLC" and int(r["population"]) >= CAPITAL_MIN_POPULATION
        if r["geonameid"] not in seen
    ]
    chosen.sort(key=lambda r: -int(r["population"]))

    kept: list[dict] = []  # type: ignore[type-arg]
    for r in chosen:
        point = (float(r["lat"]), float(r["lon"]))
        if any(distance_km(point, (float(k["lat"]), float(k["lon"]))) < DEDUPE_KM for k in kept):
            continue
        kept.append(r)

    used: set[str] = set()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            [
                "id",
                "name",
                "country_code",
                "latitude",
                "longitude",
                "population",
                "timezone",
                "alt_names",
            ]
        )
        for r in kept:
            city_id = slug(str(r["ascii"] or r["name"]), str(r["country"]))
            if city_id in used:
                city_id = f"{city_id}-{r['geonameid']}"
            used.add(city_id)
            alts = [
                a
                for a in dict.fromkeys(r["alts"])
                if 2 <= len(a) <= 40 and a != r["name"] and a != r["ascii"]
            ][:MAX_ALT_NAMES]
            writer.writerow(
                [
                    city_id,
                    r["name"],
                    r["country"],
                    f"{r['lat']:.5f}",
                    f"{r['lon']:.5f}",
                    r["population"],
                    r["timezone"],
                    "|".join(alts),
                ]
            )
    print(f"wrote {len(kept)} cities to {OUT}")


if __name__ == "__main__":
    main()
