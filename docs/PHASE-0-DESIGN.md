# AstroLocator: Phase 0 design

> **Status, 2026-12-21.** Phases 1 to 4 are implemented (see ARCHITECTURE.md for what exists).
> Where the build departs from this proposal:
> - `chart_id` hashes the UTC instant and versions only. The birthplace doesn't affect line
>   positions, so it is not part of the chart or its id.
> - Skyfield with JPL DE440s is the runtime ephemeris; Swiss Ephemeris is a test-only oracle.
> - Pre-1972 civil time is treated as UT1, not UTC (found by the Horizons comparison).
> - The agent Lambda is a container image and the calc Lambda a zip deployed through S3 (the
>   kernel pushes the zip past Lambda's 50 MB direct-upload limit).
> - A2A is not used; the A2A seam wasn't needed with a single agent.
> - Added beyond the proposal: an evidence ledger and deterministic grounding guard on every
>   reply, and a stability check for approximate birth times.
> - No AWS budget or cost alert was built (decided 2026-12-21: personal project with a handful
>   of users, and the model spend is with the model provider, not AWS). Throttling remains.
> - Deployed 2026-12-22: AWS (eu-west-2) and GitHub Pages at astrolocator.jyjwong.com.

Status: proposal for review, 2026-12-20. No production code exists yet.
Stack: Google ADK + A2A seam + A2UI, FastAPI/Mangum on AWS Lambda, React on GitHub Pages.

This replaces the brief's GCP/Postgres/Cloud Run infrastructure with the stack your
repos already prove. The brief's product, calculation and AI principles stay.

- [0. What I found in your repos](#0-what-i-found-in-your-repos)
- [1. Critical review](#1-critical-review)
- [2. Recommended architecture](#2-recommended-architecture)
- [3. Technical design](#3-technical-design)
- [4. Recommendation methodology (interpretation v0.1)](#4-recommendation-methodology)
- [5. Technology decisions](#5-technology-decisions)
- [6. Risk register](#6-risk-register)
- [7. MVP backlog](#7-mvp-backlog)
- [8. Testing plan](#8-testing-plan)
- [9. Open questions](#9-open-questions)

---

## 0. What I found in your repos

Closest analogues: **Market-Regime-Detector** (Lambda + Mangum + Terraform + Pages),
**Investment-News-Analysis-AI** (OpenRouter on Lambda, SSM secrets, OIDC deploy),
**LasagnaStack-Agent** (ADK 2.16 + A2UI + A2A seam + React chat), **Alaska** (Pages,
Open-Meteo geocoding), **Anon-OpenRouter-Chat** (public chat that hides the key behind a proxy).

| Area | Proven convention (source) |
|---|---|
| Python | uv + hatchling, `.python-version` 3.12, `src/<pkg>/`, one `[project.optional-dependencies]` extra per deployable, PEP 735 `dev` group, `[project.scripts]` |
| Quality | ruff (100 cols; E W F I B UP C4 SIM), `mypy --strict`, pytest-cov in pyproject; pre-commit = uv-lock, uv-sort, ruff, ruff-format, terraform_fmt, plus LasagnaStack-Agent's local `uv run mypy` hook |
| CI | gitleaks only (lint/types/tests run locally via pre-commit) |
| Config | pydantic-settings with env prefix + `get_settings()`; `.env.example` mirrors `Settings`; JSON logging, no `print` |
| API on Lambda | FastAPI + `Mangum(app)` in `server/main.py`, `handler = Mangum(app)`; exact-origin CORS from a comma-separated setting (MRD, INA) |
| API exposure | **API Gateway HTTP API (`AWS_PROXY`, `$default` route)**, not a Function URL. MRD found an org SCP denies anonymous `InvokeFunctionUrl` |
| Lambda packaging | small deps: zip built by `scripts/package_lambda.sh` (`uv pip install --target`), placeholder zip + `ignore_changes` in Terraform. Heavy deps: container image to ECR (`docker/<name>.Dockerfile`, linux/amd64) |
| Terraform | single root module + `terraform/bootstrap` (S3 state + DynamoDB lock), eu-west-2, `jyjulianwong-<proj>` prefix, `allowed_account_ids`, CloudWatch log groups, SNS email alarm |
| Deploy auth | newer repos (INA, Obsidian-Server) use **GitHub OIDC** (`role-to-assume`); MRD uses a static IAM user key. I'll follow OIDC |
| Secrets | SSM SecureString fetched at runtime (INA) |
| Frontend | Vite + React + TS + Tailwind 3; `actions/deploy-pages` with a gitleaks job first (Alaska, Investment-AI-Suite); custom domains via CNAME in Infrastructure-GitHub's `pages_domains.tf` |
| Agents | One conversational `LlmAgent` + tools/specialists; typed request/result contracts (`contracts.py`, no ADK imports); `providers.py` maps `gemini/…` or `openrouter/…` to ADK model objects; prompts as `.md` files; A2UI cards built **by server code from tool args**, not written by the model |
| Docs | README (ASCII + Mermaid), ARCHITECTURE.md, CHANGELOG.md (dated, **no versioning**); CLAUDE.md/AGENTS.md/TODO.md git-ignored |

Observations that drive the design:

1. **API Gateway HTTP API caps integrations at 30 s and Mangum can't stream.** LasagnaStack-Agent
   uses SSE locally; on this stack chat must be request/response with a bounded tool loop.
2. **ADK + LiteLLM are heavy** (LiteLLM alone is 186 MB in LasagnaStack-Agent's venv; Lambda's zip
   limit is 250 MB unzipped), so the agent Lambda is a container image (MRD's batch Lambda precedent).
3. The calculation core is light (numpy + one ephemeris + a geodesy lib). That suggests **two Lambdas**:
   a small zip for the deterministic API, a container for the agent. The product then works
   with the LLM down, as the brief requires. MRD already splits zip server and container batch.

---

## 1. Critical review

### Where I disagree with the brief

| Brief | Assessment | Change |
|---|---|---|
| GCP: Cloud Run, Secret Manager, Cloud Logging | Contradicts the stack you asked for | AWS Lambda/Mangum, SSM, CloudWatch (§2) |
| PostgreSQL + PostGIS | Nothing needs persisting: no accounts, a chart costs milliseconds, distances run over ≤40 lines × ≤300 cities in memory (~9M haversines ≈ tens of ms in numpy) | **No database in the MVP.** Browser `localStorage` holds the profile |
| Users, `Conversation`, `AnalysisSnapshot` entities | Follow from accounts and a DB | Drop. Reproducibility comes from a deterministic `chart_id` and a pinned interpretation hash |
| Swiss Ephemeris as primary | AGPL-3.0 or a paid commercial licence. A public, free, open repo satisfies AGPL, but it forecloses closing the code later | **Skyfield + JPL DE440s as default** (MIT; public-domain data; 1849-2150 covers any plausible user). **pyswisseph as a dev-only validation oracle** (what Astro.com uses). The `Ephemeris` protocol makes swapping trivial |
| "Support unknown or approximate birth times" | **Mathematically unsound for this product.** Longitude of every line shifts 15° per hour of birth time. ±1 h = ±1,670 km at the equator, far beyond a 100-300 km influence band; unknown time rotates the entire map | Time required. "Approximate" accepts a window and returns a **stability analysis** (do the top cities survive across the window?). "Unknown" gets a clear explanation and no location recommendations |
| 7 objectives in §5.1, 4 on the dashboard | Scoring is data-driven, so extra objectives are cheap in code but expensive in UX | Ship **career, love, home, growth**. Entrepreneurship/social/creativity stay as config stubs |
| Single score "82.5" | Implies precision the framework doesn't have | Show **affinity tier + rank** (percentile vs the reference city set) and **friction** separately; raw contributions stay inspectable (§4) |
| 11 routes, dashboard-first | Your convention for agentic apps is chat-first with side panels | One SPA: **chat + panel** (map, recommendations, city detail, comparison). Panels are deterministic and fully usable without the LLM, with hash-routed deep links. Collapses the route list without losing capability |
| MCP server, optional | Right to defer | Direct ADK function tools. LasagnaStack-Agent's `contracts.py` seam is the later MCP/A2A hook |
| "Do not implement A2A in MVP" vs your stated stack | Genuine tension, see §9 | Build the typed contract seam now; add no remote agents |

### Where I agree

Deterministic core / LLM interpreter split; modular monolith; single orchestrator; fixed React
components with A2UI limited to an approved catalogue; chart versioning separate from
interpretation versioning; engine behind an abstraction; validation before UI.

### Brief items to tighten

- **Planet latitude matters.** Use actual RA/Dec (planets are off the ecliptic), not ecliptic longitude
  projected as zero latitude. Some free calculators differ here; I'll document which convention each reference uses.
- **Geocentric, not topocentric; no refraction.** Standard astrocartography. Moon parallax (≤~1°)
  is the one place this matters; documented, not "fixed".
- **Pre-1970 and rural birthplaces**: tz databases have gaps and LMT eras. Surface a warning and let the user override the UTC offset.
- **"Distance within influence range"** (`is_within_preferred_range`) is a presentation flag, never a threshold of truth.

---

## 2. Recommended architecture

```mermaid
flowchart LR
    subgraph BROWSER["Browser: GitHub Pages (Vite + React + TS + Tailwind)"]
        UI["Chat + panels<br/>MapLibre, cards, city detail, compare"]
        A2UI["@a2ui/react renderer"]
        LS[("localStorage<br/>birth profile, transcript")]
    end

    subgraph AWS["AWS eu-west-2"]
        APIGW["API Gateway HTTP API<br/>throttled, CORS exact origin"]
        subgraph L1["Lambda: calc (zip, Mangum)"]
            CALC["/v1/chart, /v1/cities, /v1/recommend,<br/>/v1/compare, /v1/geocode"]
        end
        subgraph L2["Lambda: agent (container, Mangum)"]
            AG["POST /v1/chat<br/>ADK orchestrator + tools"]
        end
        SSM[("SSM SecureString<br/>Gemini / OpenRouter keys")]
        CW[("CloudWatch logs + alarms + SNS")]
    end

    UI -->|HTTPS JSON| APIGW
    APIGW -->|$default| CALC
    APIGW -->|/v1/chat| AG
    AG -->|in-process import| CORE
    CALC --> CORE
    AG -.->|LLM calls: results only| LLM[(Gemini / OpenRouter)]
    AG --> SSM
    GEO[(Open-Meteo geocoding)] -.-> CALC

    subgraph CORE["astrolocator core (pure Python, no I/O)"]
        direction TB
        E["astro: time, ephemeris, lines"] --> G["geo: geodesy, proximity, cities"] --> R["recommend: framework, scoring"]
    end
```

Layers (the brief's separation, enforced by import direction: `astro` ← `geo` ← `recommend` ← `agent`/`server`;
`astro`, `geo` and `recommend` import no ADK, no FastAPI, no boto3):

| Layer | Owns | Never does |
|---|---|---|
| `astro` | Local→UTC, time scales, RA/Dec, MC/IC/AC/DC geometry, chart_id | Cities, interpretation |
| `geo` | Geodesic distance to lines, nearest point, city dataset, geocoding client | Weights, text |
| `recommend` | Versioned interpretation YAML, scoring, balanced/custom/Pareto, evidence | Astronomy, LLM |
| `agent` | Tool wrappers, prompts, grounding guard, A2UI card builders | Any calculation |
| `server` | HTTP, validation, CORS, rate limits, Mangum handlers | Business logic |

Per-request data flow (stateless, nothing persisted):

```mermaid
sequenceDiagram
    participant B as Browser
    participant C as calc Lambda
    participant A as agent Lambda
    participant L as LLM
    B->>C: POST /v1/chart {birth data}
    C-->>B: chart (lines GeoJSON, positions, chart_id, metadata)
    B->>C: POST /v1/recommend {birth data, objective, prefs}
    C-->>B: ranked cities + score breakdowns (deterministic)
    B->>A: POST /v1/chat {birth data, history (text only), message}
    A->>A: recompute chart (ms), build ToolContext
    A->>L: system prompt + history + tool schemas (no birth data in args)
    L-->>A: tool calls (objective, city names)
    A->>A: run deterministic tools, collect evidence ids
    A->>L: tool results
    L-->>A: reply citing evidence ids
    A->>A: grounding guard, build A2UI surfaces from tool results
    A-->>B: {reply, evidence, a2ui messages, panel updates}
```

---

## 3. Technical design

### 3.1 Calculation methodology

1. **Time.** Local date/time + birthplace → IANA zone (`timezonefinder`, offline) → `zoneinfo`
   with `tzdata` → UTC. Detect DST folds/gaps (`fold`, non-existent local times) and ask the user. Pre-1970 or LMT
   results carry a `timezone_confidence` warning; the user may override with an explicit UTC offset.
2. **Time scales.** UTC → UT1 ≈ UTC (|ΔUT1| < 0.9 s ≈ 0.004° of longitude) → TT via the ephemeris library's
   leap-second and ΔT tables. Record all of them in `calculation_metadata`.
3. **Positions.** Apparent geocentric RA/Dec of date (true equator and equinox, light-time, deflection,
   aberration, nutation) for the 10 bodies. Also record ecliptic longitude/latitude for the UI and tests.
4. **Sidereal time.** Greenwich apparent sidereal time GAST (consistent with apparent-of-date RA).
5. **Lines**, with east-positive longitude λ, geodetic latitude φ, declination δ, hour angle H = GAST + λ − α:
   - **MC**: H = 0, so λ = α − GAST. **IC**: λ = α − GAST + 180°. Full meridians, φ ∈ [−90, 90].
   - **AC/DC**: cos H = −tan φ tan δ. Parametrise by **H ∈ (0°, 180°)** instead of φ:
     `φ(H) = atan(−cos H / tan δ)`, `λ = α − GAST ∓ H` (rising: −H, setting: +H).
     This is monotonic, has no singularity at the polar turning points (the usual φ-sampling trouble), and one
     curve per body covers every latitude where the body rises and sets, |φ| ≤ 90° − |δ|. Beyond that the
     body is circumpolar or never rises and **no AC/DC line exists**. We report that rather than extrapolate.
     Special case δ ≈ 0: AC/DC degenerate to meridians at ±90° from the MC.
   - Sample adaptively by arc length (target ≤ 0.25° chord), not uniformly in φ.
6. **Geometry.** Normalise λ to [−180, 180]. Split at the antimeridian into `MultiLineString` (RFC 7946 §3.1.9);
   polar caps handled by the H parametrisation, never by clipping hacks. Validate ranges, finiteness,
   monotonic latitude for AC/DC.
7. **Reproducibility.** `chart_id = sha256(canonical_json({utc_iso_seconds, lat6, lon6, engine_version, ephemeris_id,
   ephemeris_file_sha256, line_config}))`, which is the cache key. `engine_version` is a code-defined
   constant bumped when output can change. It is **not** release versioning (see §9).

```python
class BirthInput(BaseModel):
    birth_date: date
    birth_time: time | None  # None allowed only for "unknown" (no recs)
    place_name: str
    latitude: float
    longitude: float
    timezone: str | None  # derived if omitted
    utc_offset_override: timedelta | None
    time_accuracy: Literal["exact", "approximate", "unknown"]
    approx_window_minutes: int | None  # for stability analysis


class Chart(BaseModel):
    chart_id: str
    birth: ResolvedBirth  # utc, zone, warnings
    metadata: CalcMetadata  # engine, ephemeris+sha, time scales, conventions
    positions: list[BodyPosition]  # lon, lat, ra, dec, speed
    lines: list[PlanetaryLine]  # body, angle, ra, dec, geometry (GeoJSON), exists, note
```

`Ephemeris` is a `Protocol` (`positions(utc) -> list[BodyPosition]`, `sidereal_time(utc)`, `metadata()`);
implementations `SkyfieldEphemeris` (default) and `SwissEphemeris` (dev/test only).

### 3.2 Geospatial design

- **Representation**: GeoJSON in the API/UI (MapLibre native); in-process, numpy arrays of (λ, φ) per line.
  No PostGIS: there is no stored spatial dataset to index.
- **Distance city → line**: (1) vectorised haversine against all vertices of all 40 lines to find candidates
  (≈9M ops for 300 cities); (2) refine each candidate on the WGS84 ellipsoid with `geographiclib`
  (tiny, pure Python): project the city into an azimuthal-equidistant frame centred on it, take the nearest
  point on the local segment, report the final distance with `Geod.Inverse` to that point. MC/IC meridians
  use the same path (the nearest point on a meridian is found by 1-D minimisation, no special casing needed).
- **No Euclidean lat/lon distance anywhere.** Antimeridian is handled in the vertex search by working
  in the 3-D unit-vector domain.
- **Arbitrary cities**: any (lat, lon) works. Dataset cities are just a convenient set.
- **City dataset**: GeoNames `cities15000` subset (CC BY 4.0, attribution required) pared to ~300 by population
  plus capitals, committed as `src/astrolocator/data/cities.csv` with alt names; arbitrary-city search uses Open-Meteo geocoding
  (free, keyless; the pattern in Alaska's `context/geo.py`). Nominatim's usage policy is unfit for a public app.
- **Map**: MapLibre GL JS; free keyless vector tiles (OpenFreeMap is the candidate; **verify terms and
  availability at implementation**). OSM's own tile servers prohibit this use.

### 3.3 API surface (calc Lambda, `/v1`)

| Route | In → Out |
|---|---|
| `POST /geocode` | query → places (name, lat, lon, tz, country) |
| `POST /chart` | `BirthInput` → `Chart` |
| `POST /cities/analyse` | birth + city (name or coords) → proximities, per-objective scores, breakdowns |
| `POST /recommend` | birth + objective(s) + prefs + mode (`best`/`balanced`/`custom`/`pareto`) → ranked cities with evidence |
| `POST /compare` | birth + cities[] + objectives[] → side-by-side + differences |
| `POST /stability` | birth + window → rank stability of the top-N |
| `GET /framework` | → interpretation framework (version, hash, rules) |
| `GET /health` | → ok |

Birth data is sent in the POST body (never in the URL or logs) on each call. This is the price of "no database".

### 3.4 Agent design

One `LlmAgent` ("astro guide") in `agents/astro_guide_agent/` (specialist agents were added on 2026-12-27; see ARCHITECTURE.md), mirroring LasagnaStack-Agent: `agents.py`, `tools.py`, `contracts.py`
(typed request/result, no ADK imports), `providers.py` (`gemini/…`, `openrouter/…`; copy the pattern), `prompts/*.md`,
`a2ui_messages.py`, `grounding.py`.

Tools (plain functions; each returns a Pydantic model including `evidence_ids`):
`get_chart_summary`, `get_planetary_lines(body?, angle?)`, `analyse_city(city)`,
`recommend(objectives, mode, weights?)`, `compare_cities(cities, objectives)`, `explain_line(body, angle)`,
`get_score_breakdown(evidence_id)`, `find_nearest_cities(line)`, `offer_choices(question, options)`,
`show_comparison(...)` / `show_recommendations(...)` (A2UI).

Hallucination controls (defence in depth, because prompt rules alone aren't enough):

1. **Birth data never appears in tool arguments or prompts.** The chart lives in `ToolContext` state; the model
   passes only city names, objectives and body/angle names. (Derived line positions still imply birth
   time and place to a determined attacker: say so in the privacy copy; send top-N slices, not all 40 lines.)
2. **Evidence ledger.** Every number/fact a tool returns gets an `evidence_id`. The reply format is
   Markdown plus `[ev:…]` citations.
3. **Grounding guard** (`after_model_callback`): reject/repair a reply that cites a nonexistent id, or states a
   city, body/angle or distance absent from this turn's tool results. One retry with the violation, then a safe fallback.
4. **A2UI built by code.** `show_*` tools take only identifiers; the server fetches the data deterministically and builds the
   surface (`a2ui_messages.py` pattern). The model cannot alter a displayed score.
5. **Stateless sessions.** `InMemorySessionService` seeded per request from client-sent *text* history only. Tool
   results/evidence never come from the client, so history cannot forge facts.
6. **Bounds**: ≤6 model calls per turn, max output tokens, input length cap, so a turn fits inside the 30 s gateway limit.

A2UI: basic v1.0 catalog via `@a2ui/react` 0.17 first (Column/Row/Text/Button, as in LasagnaStack-Agent);
city cards and comparison tables compose from it, with a custom catalog only if that proves clumsy (check
available components against the pinned version before relying on `Card`/`Table`).
A2A: see §9.

### 3.5 Frontend

Vite + React 18 + TS + Tailwind 3, `HashRouter` (GH Pages has no SPA fallback; see Blumelein-App's
`BASE_PATH_CONFIG.md` for the base-path handling). Layout: chat left, panel right
(Map | Recommendations | City | Compare | About-the-method). Native components for everything deterministic;
A2UI only inside the chat stream. Onboarding is a form in the panel; profile persisted to `localStorage`
(with a visible "delete my data" button). Every recommendation surface carries the *calculation vs interpretation* explainer.

### 3.6 Abuse and cost controls (you hold the key, the tool is public)

API Gateway stage throttling; **reserved concurrency** on the agent Lambda; request/body/token caps;
Cloudflare Turnstile on `/v1/chat` (you already use Cloudflare; the `turnstile-spin` skill exists); AWS Budgets
alarm → SNS (MRD pattern); optional DynamoDB daily LLM-call counter as a kill switch (MRD already uses DynamoDB). The
deterministic API is cheap and needs only throttling.

---

## 4. Recommendation methodology

Interpretation framework **v0.1.0**, shipped as `src/astrolocator/data/interpretation/v0.1.0.yaml`, validated by Pydantic,
content-hashed; the hash and version are returned on every result. Changing it never touches `chart_id`.

```yaml
version: 0.1.0
status: draft-unvalidated        # every rule: provenance = traditional convention, not evidence
decay: {kind: exponential, lambda_km: 250}     # configurable, not an established influence range
presentation_bands_km: [100, 200, 300]
combine: noisy_or                # 1 - prod(1 - c_i) per valence, so stacking saturates instead of exploding
objectives:
  career: {label: Career and professional development}
  love: {label: Love and relationships}
  home: {label: Home, family and emotional wellbeing}
  growth: {label: Personal development and self-discovery}
rules:                           # one row per (objective, body, angle) that matters; absent = 0
  - {objective: career, body: sun,     angle: MC, valence: supportive,  weight: 0.9, theme: "visibility, recognition, authority"}
  - {objective: career, body: jupiter, angle: MC, valence: supportive,  weight: 0.9, theme: "growth, opportunity, reputation"}
  - {objective: career, body: saturn,  angle: MC, valence: challenging, weight: 0.8, theme: "heavy responsibility, slow, hard-won progress"}
  - {objective: love,   body: venus,   angle: DC, valence: supportive,  weight: 0.9, theme: "attraction, partnership"}
  - {objective: love,   body: pluto,   angle: DC, valence: challenging, weight: 0.6, theme: "intense, controlling dynamics"}
  # ...the full table is completed and reviewed in Phase 2 (see below)
```

The rows above are placeholders to show the shape. Authoring all rules is a Phase 2 task with a
source note per row (Jim Lewis's Astro\*Carto\*Graphy tradition, Astro.com/Astro-Seek interpretation texts)
and **your sign-off**. I won't present them as facts, and they are labelled `unvalidated`.

Scoring for city *c*, objective *o*, per valence *v* ∈ {supportive, challenging}:

```
x_i       = w_i · exp(−d_i / λ)                     # per matching line i, d_i from geo
A(c,o)    = 1 − Π_i (1 − x_i)   over supportive      # "affinity", in [0, 1)
F(c,o)    = 1 − Π_i (1 − x_i)   over challenging     # "friction", in [0, 1)
```

- **Two numbers, not one net score.** A city with strong Jupiter MC *and* strong Saturn MC is a
  different story from one with neither. Both are shown; a net "balance" is derived only for ranking.
- **Rank, don't claim.** Tiers (Strong / Moderate / Subtle / Not indicated) come from percentiles of *A* against the
  reference city set, so users see "top 5% of 300 cities for this chart" rather than "82.5".
- **Modes**: `best` (rank by A − κF, κ configurable); `custom` (weighted sum of per-objective rank scores with user %);
  `balanced` (maximise min across chosen objectives); `pareto` (non-dominated set over objective vectors, the honest
  answer to "balance career and love", presented as "no single best, here are the trade-offs").
- **Evidence**: each `x_i` is kept as a contribution record (body, angle, distance_km, weight, valence, theme, rule_id,
  closest point). Breakdown pages and the agent read these, never recompute.
- **Sensitivity** (tested in CI-less local runs, §8): rankings should be reasonably stable across λ ∈ [150, 400]; if not, we say so in the UI.

Where I'd challenge the brief's §5.1 table: it assigns Saturn to *home* without a valence (Saturn IC is
traditionally difficult, and it's friction, not affinity); omits the Moon's role on MC/AC; treats Mars only as
career/entrepreneurship when its traditional reading is mixed (drive and conflict). Hence valence per row.

---

## 5. Technology decisions

Each: decision, alternatives, reasoning, trade-off, reversibility.

| # | Decision | Alternatives | Why | Trade-off | Reversible? |
|---|---|---|---|---|---|
| 1 | AWS Lambda + Mangum + API Gateway HTTP API, eu-west-2, Terraform + bootstrap, OIDC deploy | Cloud Run (brief), Function URL | Your proven stack; Function URLs blocked by org SCP (MRD) | 30 s cap, no streaming | Medium: handler is a thin Mangum wrapper |
| 2 | Two Lambdas: calc (zip) and agent (container) | One container | Fast cold starts for the deterministic path; works if LLM/ADK is down; ADK+LiteLLM exceed the zip limit | Two deploy artifacts | Easy: same package, extras `calc`/`agent` |
| 3 | No database, stateless server, `localStorage` profile | RDS/PostGIS, DynamoDB | No accounts; computation is cheap; privacy by construction | Birth data sent with each request; no cross-device sync; no share links | Easy to add DynamoDB later |
| 4 | Skyfield + DE440s default, `Ephemeris` protocol, pyswisseph as dev oracle | pyswisseph primary (AGPL/commercial), Astropy, ERFA | MIT + public-domain data removes the licence question; Swiss remains the cross-check | Date range 1849-2150; one more convention to validate vs Astro.com | Easy (protocol) |
| 5 | H-parametrised AC/DC curves, geographiclib refinement, numpy search | Latitude sampling, shapely/pyproj, PostGIS | No singularity at turning points; tiny deps; exact ellipsoid distances | Own code to test | Easy |
| 6 | Interpretation as versioned, hashed YAML, supportive/challenging valence, noisy-OR | Hard-coded weights; linear sum; single score | Reviewable, versioned, saturating, honest | More fields | Easy |
| 7 | Single ADK orchestrator, plain function tools, `contracts.py` seam | Multi-agent, MCP now | Brief + LasagnaStack-Agent precedent | None now | Easy (seam exists) |
| 8 | Chat-first SPA with deterministic side panels | 11-route dashboard-first | Your stated UI convention; panels still work without LLM | Differs from brief's page list | Medium |
| 9 | A2UI cards built from tool results by server code | LLM-authored UI | Prevents altered facts; fewer tokens | Less flexible | Easy |
| 10 | Request/response chat, bounded tool loop | SSE/streaming (Function URL or REST streaming) | API GW HTTP API can't stream | Spinner instead of tokens | Medium |
| 11 | Open-Meteo geocoding + bundled GeoNames subset | Nominatim, Google Geocoding | Keyless, proven in Alaska; Nominatim policy forbids this use | Coverage/ranking quirks; CC BY attribution | Easy (provider setting) |
| 12 | Turnstile + throttling + reserved concurrency + budget alarm | Auth (out of scope), nothing | Public tool spending your key | Turnstile widget friction | Easy |
| 13 | SSM SecureString keys read at cold start | Env vars from Terraform vars (MRD) | Keys stay out of function config (INA pattern) | One more IAM grant | Easy |
| 14 | Gemini Flash-class default via `providers.py`; OpenRouter via LiteLLM selectable | Single vendor | Your pattern | LiteLLM weight (container only) | Easy |

Libraries: `skyfield`, `numpy`, `timezonefinder`, `tzdata`, `geographiclib`, `httpx`, `pydantic`, `pydantic-settings`,
`fastapi`, `mangum`, `pyyaml`; agent extra: `google-adk[a2a]`, `google-genai`, `litellm`; dev: `pyswisseph`, `pytest`,
`mypy`, `ruff`, `httpx`. Client: React 18, Vite 5, Tailwind 3, `maplibre-gl`, `@a2ui/react`, `@a2ui/web_core`,
`@a2ui/markdown-it`, Playwright e2e.

Repo layout (your template):

```
src/astrolocator/{common,astro,geo,recommend,agent,server}/
src/astrolocator/data/{cities.csv, interpretation/v0.1.0.yaml, ephemeris/}
client/  terraform/{,bootstrap}  docker/agent-lambda.Dockerfile  scripts/package_lambda.sh
tests/{unit,integration,validation/fixtures}  evaluation/golden.jsonl
.github/workflows/{ci.yml (gitleaks), deploy-terraform.yml, deploy-client.yml}
README.md ARCHITECTURE.md CHANGELOG.md (dated, no versioning)  .env.example (ASTRO_ prefix)
```

---

## 6. Risk register

| # | Risk | Type | L | I | Mitigation |
|---|---|---|---|---|---|
| R1 | AC/DC convention mismatch with Astro.com/Astro-Seek (declination, apparent vs mean) | Math | M | H | Validate against Horizons and Swiss; document each reference's convention; golden fixtures |
| R2 | Unknown/approximate birth time yields misleading maps | Product | H | H | Require time; stability analysis; refuse "unknown" recs |
| R3 | Historical tz errors (pre-1970, LMT, DST gaps) | Math | M | H | Fold/gap detection, warnings, manual offset override, fixtures |
| R4 | Interpretation rules are unvalidated tradition | Product | H | M | `draft-unvalidated` status shown to users; sourced rows; versioned |
| R5 | LLM misstates facts | AI | M | H | Evidence ledger, grounding guard, golden evals, A2UI from code |
| R6 | **Public tool, my API key: cost abuse** | Cost | H | H | §3.6 controls; budget alarm; reserved concurrency |
| R7 | 30 s gateway limit vs multi-tool LLM turns | Tech | M | M | Bounded loop, Flash model, parallel tool calls; async job + DynamoDB poll as fallback |
| R8 | Container cold start (ADK imports) hurts chat | Tech | M | M | Calc stays on the zip Lambda; lazy ADK import; optional provisioned concurrency later |
| R9 | **Provider data policy**: free-tier Gemini may use prompts for product improvement | Privacy | M | H | Use a paid tier or OpenRouter with zero-data-retention routing; verify current terms before launch |
| R10 | Derived line data can imply birth details | Privacy | L | M | Send top-N slices; privacy copy; no birth fields in prompts/logs; log scrubbing tests |
| R11 | Birth data posted per request lands in API Gateway/Lambda logs | Privacy | M | H | Disable access-log bodies; scrub middleware; test asserting no PII in logs |
| R12 | Licences: GeoNames (CC BY attribution), Open-Meteo (CC BY non-commercial free tier; check commercial terms), map tiles, DE440 (public domain), pyswisseph (dev-only if Skyfield default) | Legal | M | M | Attribution page; re-verify terms before launch; swap providers via settings |
| R13 | ADK 2.x / A2UI churn | Tech | M | M | Pin versions; keep ADK behind `agents/`; core has no ADK imports |
| R14 | Presented as science | Product | M | H | Mandatory method/limitations explainer; no probabilities; copy review |
| R15 | Polar/near-zero-declination edge cases | Math | L | M | Property tests; explicit "no AC/DC line at this latitude" |
| R16 | Org SCPs or quotas block the deploy path | Ops | L | M | HTTP API already chosen; reuse MRD's Terraform |

---

## 7. MVP backlog

| ID | Task | Depends | Acceptance |
|---|---|---|---|
| P1-1 | Repo scaffold from template (uv, ruff, mypy, pre-commit, gitleaks CI, settings, logging) | — | `pre-commit run -a` clean; empty tests pass |
| P1-2 | Birth input + tz resolution + fold/gap handling | 1-1 | Fixtures for DST gap/fold, pre-1970, LMT pass |
| P1-3 | `Ephemeris` protocol + Skyfield impl + metadata | 1-1 | RA/Dec within tolerance of Horizons for 10 bodies × ≥12 dates |
| P1-4 | MC/IC lines | 1-3 | Meridian λ matches Swiss within 0.01° |
| P1-5 | AC/DC H-parametrised curves + antimeridian split + no-line zones | 1-3 | Curves match Swiss-derived reference within 0.05°; GeoJSON valid; property tests |
| P1-6 | `chart_id` + serialisation + reproducibility test | 1-5 | Same input → byte-identical JSON |
| P1-7 | Pydantic `Chart` schema + docs of conventions | 1-6 | ARCHITECTURE.md calculation section written |
| P2-1 | Geodesic proximity (vectorised + ellipsoid refinement) | 1-5 | Known-geometry tests; city on line → ~0 km; dateline/polar cases |
| P2-2 | City dataset (≈300, alt names) + Open-Meteo geocoder client | 1-1 | Dedupe test; arbitrary city resolves |
| P2-3 | Framework loader/validator + hash; v0.1.0 rules drafted **and reviewed by you** | 1-1 | Schema errors rejected; hash stable |
| P2-4 | Scoring (A/F, noisy-OR), tiers, breakdowns | 2-1, 2-3 | Hand-computed fixtures; ranking stable; λ sensitivity report |
| P2-5 | Best/custom/balanced/Pareto modes; stability analysis | 2-4 | Deterministic fixtures |
| P2-6 | FastAPI routes + Mangum handler (calc) | 2-5 | HTTP tests incl. CORS, validation, no PII in logs |
| P2-7 | Terraform bootstrap + root (calc Lambda, HTTP API, logs, alarm, budget), OIDC deploy | 2-6 | Plan clean; deploy from main works |
| P3-1 | Client scaffold + onboarding + localStorage + deploy-pages | 2-6 | Live on Pages; CORS verified |
| P3-2 | MapLibre map with line overlays, filters, city markers | 3-1 | Visual check; antimeridian renders correctly |
| P3-3 | Recommendations, city detail, score breakdown, compare panels | 3-1 | A user gets results and "why" with no chat (the brief's Phase 3 test) |
| P3-4 | Explainer/limitations content | 3-3 | Reviewed copy |
| P4-1 | Agent core: providers, tools, prompt, contracts, bounded loop | 2-6 | Offline scripted-LLM conversation tests (LasagnaStack-Agent's `fakes.py` pattern) |
| P4-2 | Evidence ledger + grounding guard | 4-1 | Fabricated city/line/score replies are caught in tests |
| P4-3 | A2UI cards + chat panel + `/v1/chat` Lambda (container) + Turnstile + throttles | 4-1 | Playwright e2e; budget/reserved concurrency in Terraform |
| P4-4 | Golden eval set + runner | 4-2 | ≥ agreed pass rate for grounding/tool choice |
| P5 | MCP server, richer A2UI catalog, A2A specialists, extra objectives | all | Deferred |

---

## 8. Testing plan

**Astronomy.** Independent truth: **JPL Horizons** apparent geocentric RA/Dec for 10 bodies at ≥12 timestamps
(spread of years 1900-2100, polar-adjacent declination extremes, Moon at perigee/apogee), snapshotted to
`tests/validation/fixtures` so tests run offline. Cross-check with pyswisseph (dev dep) on a dense grid. Tolerances
stated per body (Moon looser). Sidereal time vs USNO/Horizons values.

**Time.** Table-driven: DST gap/fold, historical zone changes (e.g. pre-1970 UK/US), LMT, southern hemisphere, ±UTC
extremes, leap days; each asserts the exact UTC.

**Lines.** (1) Self-consistency: for sampled points on each AC/DC curve, recompute altitude of the body (Skyfield
`altaz`, no refraction) and assert ≈ 0; MC points assert H = 0. (2) Reference: ≥5 profiles (north/south hemispheres,
high latitude, ±180° longitudes) compared to Astro-Seek/Astro.com lines at several latitudes; discrepancies logged and
explained, not hidden. (3) Properties (hypothesis): λ∈[−180,180], φ monotonic, no antimeridian jumps in a segment, AC/DC absent
exactly where |φ| > 90 − |δ|, determinism, birth-time sensitivity of ≈15°/hour.

**Geospatial.** City on a line, equidistant from two lines, near the dateline, at 80°N, inside a curved AC section, far
from all lines; compared against `geographiclib` brute force on a dense polyline.

**Recommendation.** Hand-computed fixtures for noisy-OR and decay; stable ranking and tie-break order; missing data;
λ sensitivity; Pareto correctness on small synthetic sets. Swapping the LLM model must not change any of this (the tests never import `agent`).

**Agent.** Offline scripted-LLM tests for tool routing; `evaluation/golden.jsonl` covering: explain a recommendation,
compare two cities, explain Venus DC, strongest career lines, a Saturn challenge, an unanswerable question, a prompt-injection
attempt, a forged-history attempt. Metrics: factual grounding (every claim traceable to evidence), tool selection,
refusal/uncertainty behaviour. Run against real Gemini on demand, not in CI.

**Frontend.** Playwright e2e (as in LasagnaStack-Agent): onboarding → recommendations → city detail → compare → chat card click.

**CI.** Per your convention CI is gitleaks only and checks run via pre-commit. Because correctness is the product here, I'd
add a `pytest` job for `tests/unit` + `tests/validation` (offline fixtures). See §9.

---

## 9. Decisions and open questions

Decided by the owner (2026-12-21):

- **Repo is public.** Licence still to choose (Skyfield default leaves it free).
- **Birth time is required**; approximate times get a stability analysis, unknown gets no location recommendations.
- **Chat-first layout as a 50/50 split**: chat on the left, the preset deterministic dashboard on the right.
- **LLM data tier:** not a concern for this personal project (R9 accepted).
- **Domain:** `astrolocator.jyjwong.com`, same layout as the other repos: CNAME in Infrastructure-GitHub's
  `pages_domain_repositories` (map entry `"AstroLocator" = "astrolocator"`) plus a `CNAME` file in the Pages artifact.
- **CI:** gitleaks plus **pytest on a GitHub Actions matrix of every supported Python version** (currently 3.12 and 3.13;
  keep the matrix in step with `requires-python`; add 3.14 once the dependencies support it).

Proceeding on my defaults unless told otherwise:

1. **A2A:** typed contract seam now, no remote agents until a real specialist exists.
2. **Interpretation rules:** the owner reviews and signs off the v0.1.0 rule table in Phase 2.
3. **Versioning:** none (CHANGELOG only); `engine_version` and `interpretation.version` exist as data fields for reproducibility.
