# Changelog

Dated entries, newest first. No release versioning.

## 2026-12-21

- Repository scaffold: uv/ruff/mypy/pytest, settings, JSON logging, health endpoint, CI (gitleaks + pytest matrix).
- Added MIT licence.
- P1-2: birth input validation and local-to-UTC resolution (coordinate-derived tz, DST gap/fold handling, historical offsets, LMT/pre-1970 warnings, offset override).
- P1-3: `Ephemeris` protocol and Skyfield/DE440s implementation (apparent geocentric RA/Dec, ecliptic, GAST). Validated against JPL Horizons for 10 bodies x 14 dates (planets within ~2", Moon and sidereal time within 0.0002 degrees to 2012). Found and fixed: pre-1972 civil time must be treated as UT1, not UTC (was 0.18 degrees of longitude off in 1900). Kernel is fetched by `scripts/fetch_ephemeris.py` (git-ignored, SHA-256 committed).
- P1-4..P1-7: MC/IC/AC/DC line geometry (hour-angle parametrisation, adaptive sampling, exact antimeridian cuts), `compute_chart` with deterministic `chart_id`, GeoJSON export, ARCHITECTURE.md. Validated against Horizons, Skyfield altaz and Swiss Ephemeris (pyswisseph, dev only).
- P2-1..P2-5: geodesic line proximity (brute-force validated), 278-city dataset (GeoNames) with search and Open-Meteo geocoder client, versioned interpretation framework v0.1.0 (draft, unvalidated, for owner review), noisy-OR scoring with evidence, recommendation engine (best-fit, custom, balanced, Pareto, compare, arbitrary places, birth-time stability).
- P2-6: HTTP API (/v1 chart, recommend, cities, analyse, compare, stability, geocode, framework) with structured birth-time errors; birth details are never echoed or logged.
- P2-7: Terraform (bootstrap with OIDC role and state; main stack with calc Lambda, HTTP API throttling, artifacts bucket, error alarm and monthly budget), `scripts/bootstrap.sh`, `scripts/package_lambda.sh` (Linux wheels from the lockfile, 171 MB unzipped), and a deploy workflow that stays inert until `AWS_DEPLOY_ENABLED=true`. The alert email is a required secret (public repository). Nothing has been applied to AWS.
- P3: client (Vite, React, TypeScript, Tailwind, MapLibre) with the 50/50 guide and chart layout: birth form (DST fold and gap handling, approximate-time stability check, unknown time explained), overview map and ranked places, map with filters, rankings (one goal, balanced, priorities, trade-offs), city detail with evidence, compare, how-it-works. Playwright end-to-end tests run against the real backend. CI gains a client job; a Pages deploy workflow stays inert until `PAGES_DEPLOY_ENABLED=true`.
- P4: assistant. ADK guide over deterministic tools; per-turn evidence ledger and a grounding guard (citations, distances, percentages, lines, places, promises) with one retry then a safe fallback; A2UI cards built from engine results; stateless `POST /v1/chat` with Turnstile, input limits and a timeout; chat UI with citations and card buttons that drive the chart panel; golden evaluation set and runner; agent container Lambda, SSM keys and a tighter chat throttle in Terraform (not applied). Browser tests run the real backend with a rule-based stand-in for the model.
- Renamed the deployment short name from `astro` to `astloc` (resource prefix `jyjulianwong-astloc`: Terraform project, state bucket and lock table, SSM paths, ECR, workflow). Nothing was deployed under the old name.
