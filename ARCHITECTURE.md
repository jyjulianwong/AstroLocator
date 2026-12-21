# Architecture

How AstroLocator is put together. The full proposal and decision record is
[docs/PHASE-0-DESIGN.md](docs/PHASE-0-DESIGN.md); this file describes what exists.

## 1. Layers

```mermaid
flowchart LR
    BIRTH["astro.birth<br/>BirthInput -> UTC"] --> CHART
    EPH["astro.ephemeris<br/>Skyfield / DE440s"] --> CHART["astro.chart<br/>compute_chart"]
    LINES["astro.lines<br/>MC IC AC DC geometry"] --> CHART
    CHART --> GEO["geo (next)"] --> REC["recommend (next)"] --> AGENT["agent (later)"]
```

Import direction is one-way (`astro` <- `geo` <- `recommend` <- `agent`/`server`); the
core imports no web framework and no ADK.

## 2. Calculation

1. **Local time to UTC** (`astro/birth.py`): the timezone comes from the birthplace
   coordinates (offline `timezonefinder`) and the IANA database applies the offset
   *in force on the birth date*. DST gaps raise `NonexistentBirthTime`; repeated hours
   raise `AmbiguousBirthTime` (with both candidates) until the caller picks `fold`.
   Pre-1970 and local-mean-time dates carry warnings; an explicit UTC offset overrides.
2. **Positions** (`astro/ephemeris.py`): apparent geocentric RA/Dec and ecliptic
   longitude/latitude of date for ten bodies, plus Greenwich apparent sidereal time.
   `Ephemeris` is a `Protocol`; `SkyfieldEphemeris` (JPL DE440s, 1849-12-27 to
   2150-01-21) is the implementation. From 1972 civil time is UTC; before, it is taken as
   UT1 (treating it as UTC was 0.18 degrees off in 1900, found by the Horizons tests).
3. **Lines** (`astro/lines.py`): with hour angle `H = GAST + lon - RA`:
   MC `H = 0`, IC `H = 180`, AC/DC `cos H = -tan(lat) tan(dec)`. AC/DC are parametrised
   by `H in (0, 180)` (`lat = atan(-cos H / tan dec)`), which is smooth through the turning
   points; no line exists poleward of `90 - |dec|`. Sampled adaptively (chord <= 0.25 degrees)
   and cut exactly at +/-180 longitude.
4. **Chart** (`astro/chart.py`): `compute_chart(utc, ephemeris)` returns positions, 40
   lines, and metadata (engine version, ephemeris library/version/kernel hash, conventions,
   line config). `chart_id` is a hash of the UTC instant (to the second) plus those
   versions: **not** the birthplace, which does not affect the lines.

Conventions: geocentric (no parallax; Moon up to ~1 degree), geometric horizon (no
refraction or semi-diameter), spherical-Earth latitude, Mars-Pluto via system barycenters.
Bump `ENGINE_VERSION` whenever output can change.

## 3. Validation

| Check | Reference | Result |
|---|---|---|
| RA/Dec/ecliptic, 10 bodies x 14 dates 1850-2149 | JPL Horizons (committed fixtures) | planets within ~2", Moon/sidereal time within 0.0002 degrees to 2012 |
| AC/DC altitude = 0, MC/IC on meridian | Skyfield topocentric altaz (WGS84) | within 0.25 degrees (geodetic vs spherical latitude) |
| RA/Dec, sidereal time | Swiss Ephemeris (Moshier, dev dependency) | within 0.005 degrees (Moon 0.02) |
| MC longitude = RA - GAST | Horizons numbers only | within 0.002 degrees to 2030 |

Predicted Delta-T makes sidereal time (not positions) drift after ~2030; irrelevant to birth charts.

## 4. Where to find things

```
src/astrolocator/
├── common/    settings (ASTRO_ prefix), JSON logging
├── astro/     bodies, birth, ephemeris, lines, chart
├── geo/       (next) proximity, cities, geocoding
├── recommend/ (next) interpretation framework, scoring
├── server/    FastAPI app + Mangum handler
└── data/      ephemeris/ (kernel git-ignored, SHA-256 committed)
scripts/       fetch_ephemeris.py, fetch_horizons_fixtures.py
tests/         unit/, validation/ (+ fixtures/), integration/
```
