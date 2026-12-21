"""Regenerates tests/validation/fixtures/horizons_positions.json from JPL Horizons.

    uv run --all-extras python scripts/fetch_horizons_fixtures.py

Horizons is the independent reference for the astronomy tests: apparent geocentric
RA/Dec and ecliptic longitude/latitude (true equator/equinox of date) for the ten
bodies, and Greenwich apparent sidereal time. Only dates are sent; no user data. The
output is committed so the tests run offline; rerun only to extend the date set.
"""

import json
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

API = "https://ssd.jpl.nasa.gov/api/horizons.api"
OUT = Path(__file__).resolve().parent.parent / "tests/validation/fixtures/horizons_positions.json"

HORIZONS_IDS = {
    "sun": "10",
    "moon": "301",
    "mercury": "199",
    "venus": "299",
    "mars": "499",
    "jupiter": "599",
    "saturn": "699",
    "uranus": "799",
    "neptune": "899",
    "pluto": "999",
}

# Spread across the ephemeris range, with a mix of eras, seasons and times of day.
DATES = [
    "1850-01-15T12:00:00",
    "1900-01-01T12:00:00",
    "1925-06-15T03:30:00",
    "1950-03-21T06:30:00",
    "1969-07-20T20:17:00",
    "1984-11-02T03:45:00",
    "1990-12-25T18:00:00",
    "2000-01-01T12:00:00",
    "2000-11-04T09:03:00",
    "2012-02-29T23:59:00",
    "2026-12-21T11:00:00",
    "2050-08-15T05:15:00",
    "2100-03-01T00:00:00",
    "2149-06-30T12:00:00",
]


def julian_date(iso: str) -> float:
    moment = datetime.fromisoformat(iso).replace(tzinfo=UTC)
    return moment.timestamp() / 86400.0 + 2440587.5


def query(params: dict[str, str]) -> list[list[str]]:
    base = {
        "format": "json",
        "OBJ_DATA": "'NO'",
        "MAKE_EPHEM": "'YES'",
        "EPHEM_TYPE": "'OBSERVER'",
        "TLIST_TYPE": "'JD'",
        "TIME_TYPE": "'UT'",
        "TLIST": "'" + " ".join(f"{julian_date(d):.6f}" for d in DATES) + "'",
        "ANG_FORMAT": "'DEG'",
        "CSV_FORMAT": "'YES'",
    }
    url = API + "?" + urllib.parse.urlencode({**base, **params})
    with urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310
        text = json.load(response)["result"]
    rows = text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines()
    return [[cell.strip() for cell in row.split(",")] for row in rows]


def main() -> None:
    positions: dict[str, list[dict[str, float]]] = {}
    for name, ident in HORIZONS_IDS.items():
        rows = query({"COMMAND": f"'{ident}'", "CENTER": "'500@399'", "QUANTITIES": "'2,31'"})
        # columns: date, solar flag, lunar flag, RA, DEC, ecl lon, ecl lat
        positions[name] = [
            {
                "ra_deg": float(r[3]),
                "dec_deg": float(r[4]),
                "ecl_lon_deg": float(r[5]),
                "ecl_lat_deg": float(r[6]),
            }
            for r in rows
        ]
    rows = query(
        {
            "COMMAND": "'10'",
            "CENTER": "'coord@399'",
            "SITE_COORD": "'0,0,0'",
            "QUANTITIES": "'7'",
        }
    )
    # Greenwich (lon 0) local apparent sidereal time, returned in hours.
    gast = [float(r[3]) * 15.0 for r in rows]
    payload = {
        "source": "JPL Horizons API, apparent geocentric, true equator/equinox of date",
        "generated": datetime.now(UTC).date().isoformat(),
        "dates_utc": DATES,
        "gast_deg": gast,
        "positions": positions,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=1) + "\n")
    print(f"wrote {OUT} ({len(DATES)} dates x {len(positions)} bodies)")


if __name__ == "__main__":
    main()
