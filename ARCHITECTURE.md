# Architecture

How AstroLocator is put together. The full proposal and decision record is
[docs/PHASE-0-DESIGN.md](docs/PHASE-0-DESIGN.md); this file describes what exists.

## 1. Layers

```mermaid
flowchart LR
    BIRTH["astro.birth<br/>BirthInput -> UTC"] --> CHART
    EPH["astro.ephemeris<br/>Skyfield / DE440s"] --> CHART["astro.chart<br/>compute_chart"]
    LINES["astro.lines<br/>MC IC AC DC geometry"] --> CHART
    CHART --> GEO["geo<br/>proximity, cities, geocoder"] --> REC["recommend<br/>framework, scoring, engine"] --> AGENT["agent (later)"]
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

## 3. Geography and recommendations

- **Proximity** (`geo/proximity.py`): distance from a place to a line is measured to the
  nearest point *on the line geometry*, on the WGS84 ellipsoid. Coarse nearest vertex via 3-D
  unit vectors (no antimeridian or pole special cases), refinement on the adjacent
  great-circle arcs, final distance by `geographiclib`. Brute force agrees within 0.1 km.
  All 278 cities x 40 lines take ~0.25 s.
- **Cities** (`geo/cities.py`, `data/cities.csv`): ~280 major cities from GeoNames
  (CC BY 4.0), deduplicated, with alternate names; accent-insensitive search. Any other
  place goes through `geo/geocode.py` (Open-Meteo) or raw coordinates.
- **Framework** (`recommend/framework.py`, `data/interpretation/v0.1.0.yaml`): every
  astrological assumption is data: objectives, `(body, angle, valence, weight, theme)`
  rules, decay lambda, tiers. It has a version and a content hash and is labelled
  `draft-unvalidated` until reviewed.
- **Scoring** (`recommend/scoring.py`): per rule `x = weight * exp(-d / lambda)`; lines of the
  same valence combine as noisy-OR (`1 - prod(1 - x)`); *affinity* and *friction* are
  reported separately, `net = affinity - friction_weight * friction` only ranks. Every
  contribution is kept with an `evidence_id`.
- **Engine** (`recommend/engine.py`): reference scores for all cities per chart (cached),
  mid-rank percentiles and tiers, then `best_fit`, `custom` (weighted percentiles),
  `balanced` (maximise the weakest objective), `pareto` (non-dominated set), `compare`,
  arbitrary `analyse_place`, and `stability` (does the top-N survive +/- N minutes?).

## 4. Validation

| Check | Reference | Result |
|---|---|---|
| RA/Dec/ecliptic, 10 bodies x 14 dates 1850-2149 | JPL Horizons (committed fixtures) | planets within ~2", Moon/sidereal time within 0.0002 degrees to 2012 |
| AC/DC altitude = 0, MC/IC on meridian | Skyfield topocentric altaz (WGS84) | within 0.25 degrees (geodetic vs spherical latitude) |
| RA/Dec, sidereal time | Swiss Ephemeris (Moshier, dev dependency) | within 0.005 degrees (Moon 0.02) |
| MC longitude = RA - GAST | Horizons numbers only | within 0.002 degrees to 2030 |

Predicted Delta-T makes sidereal time (not positions) drift after ~2030; irrelevant to birth charts.

## 5. Assistant

One ADK `LlmAgent` (the guide) over read-only tools that wrap the deterministic engine. It
explains and compares results; it never calculates. `POST /v1/chat` is stateless: the
request carries the birth details and the earlier messages (text only); a fresh in-memory
ADK session is seeded from them, so history can't forge tool results.

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as Agent Lambda
    participant L as LLM (Gemini or OpenRouter)
    B->>A: birth, history (text), message
    A->>A: compute chart (ms); AgentContext (chart, engine, ledger)
    A->>L: system prompt, history, tool schemas (no birth data)
    L-->>A: tool calls (goal, city names, planet and angle)
    A->>A: run tools; record every fact in the evidence ledger
    L-->>A: reply with [ev:id] citations
    A->>A: grounding guard (ids, km, %, lines, places, promises)
    Note over A,L: on a violation: one retry with the reasons, then a safe fallback
    A-->>B: reply with [n] markers, evidence list, A2UI messages
```

- **Tools** (`agent/tools.py`): chart summary, planetary lines, nearest cities, line
  explanations, city analysis and score breakdown, recommendations (best, balanced, custom,
  Pareto), comparison, plus UI tools. Flat parameters; errors come back as data.
- **Evidence ledger** (`agent/ledger.py`): ids, distances, percentiles, lines and place names
  the tools returned this turn. **Grounding guard** (`agent/grounding.py`) checks every reply
  against it: no unknown citation, no distance or percentage a tool didn't return, no
  planetary line or reference city that wasn't returned, no promises or probabilities of
  success. Prompts alone aren't trusted.
- **A2UI** (`agent/a2ui_messages.py`): `show_recommendations`, `show_comparison` and
  `offer_choices` build A2UI v1.0 surfaces *from engine results by code*. The model chooses
  that a card appears; it never writes the UI or the numbers on it. Clicks return as `open_city`,
  `open_compare` and `choose` actions, which the client turns into panel navigation or the
  next message (`client/src/lib/useChat.ts`).
- **A2A**: not used. The typed-contract seam from LasagnaStack-Agent isn't needed until a
  second agent exists; the guide's tools are the boundary.
- **Providers** (`agent/providers.py`): `gemini/...` natively, `openrouter/...` via LiteLLM.
  Keys come from SSM at runtime in AWS.
- **Limits**: at most 8 model calls, 1200 output tokens, 1000-character messages, 24 s, and
  API Gateway throttling (2 requests/s on the chat route), optional Cloudflare Turnstile.
- **Evaluation**: `evaluation/golden.jsonl` and `scripts/run_agent_eval.py` (real model,
  needs a key); the machinery is unit-tested offline with a scripted model.

## 6. Client

`client/` is a Vite + React + TypeScript + Tailwind single page app on GitHub Pages
(`HashRouter`, since Pages has no SPA fallback). The screen is split 50/50: the **guide** on
the left (it starts as the birth-details conversation; the assistant lands here in Phase 4)
and the **chart** on the right (overview, map, rankings, compare, how it works), all driven by
the deterministic API and usable without the assistant.

- Birth details live only in `localStorage` (`lib/storage.ts`); every request carries them.
- `lib/AstroContext.tsx` computes the chart and the top places per goal once; switching goal
  does not recalculate. Panels fetch their own detail (city, compare, rankings).
- The map (`components/MapView.tsx`, MapLibre GL, OpenFreeMap tiles) is lazy-loaded; planetary
  lines are GeoJSON layers per planet and angle, city waypoints are real buttons.
- Visual direction: a pilot chart. Pale chart paper, ink navy, lagoon teal for supportive
  influences and madder for friction; Bricolage Grotesque for UI, Source Serif 4 for reading.
- Tests: Vitest for formatting, Playwright end to end against the real backend with only the
  geocoder mocked (`client/e2e/`).

## 7. Where to find things

```
src/astrolocator/
├── common/    settings (ASTRO_ prefix), JSON logging
├── astro/     bodies, birth, ephemeris, lines, chart
├── geo/       proximity, cities, geocode
├── recommend/ framework, scoring, engine
├── agent/     guide, tools, ledger, grounding, A2UI, providers, evaluation
├── server/    FastAPI app + Mangum handler, schemas, routes
└── data/      cities.csv, interpretation/, ephemeris/ (kernel git-ignored, SHA-256 committed)
client/        Vite + React app (src/, e2e/)
terraform/     bootstrap/ (state, OIDC role) and the main stack
scripts/       fetch_ephemeris.py, fetch_horizons_fixtures.py, build_cities.py, package_lambda.sh, bootstrap.sh
tests/         unit/, validation/ (+ fixtures/), integration/
```
