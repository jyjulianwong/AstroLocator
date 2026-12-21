# AstroLocator

Deterministic astrocartography with an AI interpreter. Enter your birth details and see which
places your chart favours for career, love, home and personal growth, with every reason shown:
the planetary line, how far it passes from the place, and what it is traditionally said to
mean. The calculations are astronomy and geometry; the readings are an editable, versioned
interpretation framework; the assistant only explains what the calculation produced.

- Design and decisions: [docs/PHASE-0-DESIGN.md](docs/PHASE-0-DESIGN.md)
- How it is built: [ARCHITECTURE.md](ARCHITECTURE.md)
- What changed and when: [CHANGELOG.md](CHANGELOG.md)

```
 browser (GitHub Pages)            AWS (eu-west-2)
┌──────────────────────┐   HTTPS   ┌────────────────────────────────────────────┐
│ guide + chat (left)  │──────────▶│ API Gateway (throttled)                    │
│ chart panel (right)  │           │   ├─ /v1/*       → calc Lambda (zip)       │
│ MapLibre, A2UI cards │◀──────────│   └─ POST /v1/chat → agent Lambda (image)  │
└──────────────────────┘           └────────────────────────────────────────────┘
 birth details stay in               no database; birth details are never stored
 localStorage                        or logged; the model never sees them
```

## Status

| | |
|---|---|
| Calculation engine, geospatial, recommendations, API | Done, validated against JPL Horizons, Swiss Ephemeris and Skyfield |
| Client (map, rankings, city detail, compare, chat) | Done; Playwright tests run the real backend |
| Assistant | Done and tested offline with scripted models. **Not yet run against a live model** (needs a key) |
| AWS and GitHub Pages deployment | Written (Terraform, workflows), **not applied**: both stay inert until enabled |
| Interpretation rules (v0.1.0) | Draft, unvalidated: awaiting the owner's review |

## Develop

```bash
uv sync --all-extras                                   # always pass --all-extras to uv run too
uv run --all-extras python scripts/fetch_ephemeris.py  # 32 MB JPL kernel (git-ignored)
uv run --all-extras uvicorn astrolocator.server.agent_app:app --reload   # API on :8000
cd client && npm ci && npm run dev                     # client on :5173, proxies /v1
```

Chat needs a model key: set `ASTRO_GEMINI_API_KEY` (or `ASTRO_OPENROUTER_API_KEY` with
`ASTRO_AGENT_MODEL=openrouter/...`) in `.env`. Everything else works without one.

```bash
pre-commit install
uv run --all-extras pytest                              # backend: ~280 tests, Python 3.12 and 3.13
cd client && npm test && npm run e2e                    # unit and browser tests
uv run --all-extras python scripts/run_agent_eval.py    # golden evaluation against a real model
```

## Deploy

1. `scripts/bootstrap.sh` with admin AWS credentials: state bucket, lock table, GitHub OIDC
   role and the repository secrets.
2. Set the repository variable `AWS_DEPLOY_ENABLED=true`, push to `main`.
3. Merge the DNS change for `astrolocator.jyjwong.com` in Infrastructure-GitHub, set
   `API_BASE_URL` (`terraform output api_url`) and `PAGES_DEPLOY_ENABLED=true`, and set
   Settings, Pages, Source to GitHub Actions.

## Licence and data

MIT, see [LICENSE](LICENSE). Data credits (JPL DE440s, GeoNames, Open-Meteo, OpenFreeMap) are in
[src/astrolocator/data/ATTRIBUTION.md](src/astrolocator/data/ATTRIBUTION.md).
