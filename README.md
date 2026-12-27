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
│ chart panel (right)  │           │   ├─ /astrocartography/* → calc Lambda     │
│ MapLibre, A2UI cards │◀──────────│   └─ /agent/*           → agent Lambda    │
└──────────────────────┘           └────────────────────────────────────────────┘
 birth details stay in               no database; birth details are never stored
 localStorage                        or logged; the model never sees them
```

## Status

Live at <https://astrolocator.jyjwong.com> (eu-west-2 on AWS, GitHub Pages for the client).

| | |
|---|---|
| Calculation engine, geospatial, recommendations, API | Live; validated against JPL Horizons, Swiss Ephemeris and Skyfield |
| Client (map, rankings, city detail, compare, chat) | Live; Playwright tests run the real backend |
| Assistant | Live on Gemini; 16 of 16 golden questions pass against the deployed API |
| Interpretation rules (v0.1.1) | Draft, unvalidated: desk-reviewed against published sources (corrections in v0.1.1), awaiting the owner's review |
| Not enabled | Cloudflare Turnstile (chat is open to anyone with the link, limited to 2 requests per second); no AWS budget alert (by design) |

Two services sit behind one API Gateway, each with its own docs and health check:

| Service | Prefix | Code | Docs |
|---|---|---|---|
| Astrocartography API | `/astrocartography/v1` | `servers/astrocartography/` | `/astrocartography/v1/docs` |
| Agent API | `/agent/v1` | `servers/agent/` | `/agent/v1/docs` |

They share `servers/common/` and the calculation code, and deploy together.

## Restrictions

The API is limited to UK IP addresses. Who is refused, and what they are told, is all in
[src/astrolocator/servers/common/restrictions.py](src/astrolocator/servers/common/restrictions.py); the client
shows whatever that sends. Loopback and private addresses are let through for local development.

## Develop

```bash
uv sync --all-extras                                   # always pass --all-extras to uv run too
uv run --all-extras python scripts/fetch_ephemeris.py  # 32 MB JPL kernel (git-ignored)
uv run --all-extras uvicorn astrolocator.servers.dev:app --reload   # both APIs on :8000
cd client && npm ci && npm run dev                     # client on :5173, proxies the API
```

Chat needs a model key: set `ASTRO_GEMINI_API_KEY` (or `ASTRO_OPENROUTER_API_KEY` with
`ASTRO_AGENT_MODEL=openrouter/...`) in `.env`. Everything else works without one.

The guide can also ask two specialist agents, the Immigration Agent (visas, entry, length of stay)
and the Careers Agent (the job market for a role in a place). They search the web with Tavily and
run as separate A2A servers. To use them, set `ASTRO_TAVILY_API_KEY` and
`ASTRO_A2A_SERVER_URLS` (see `.env.example`), start them with `scripts/run-services.sh`, then start
the API as above. Without `ASTRO_A2A_SERVER_URLS` the guide simply has no specialists to ask.

```bash
pre-commit install
uv run --all-extras pytest                              # backend: ~280 tests, Python 3.12 and 3.13
cd client && npm test && npm run test:integration                    # unit and browser tests
uv run --all-extras python scripts/run_agent_eval.py    # golden evaluation against a real model
```

## Deploy

Done once: `scripts/bootstrap.sh` (state, lock table, GitHub OIDC role, repository secrets), then
the repository variables `AWS_DEPLOY_ENABLED`, `API_BASE_URL` and `PAGES_DEPLOY_ENABLED`.

- **Infrastructure and Lambdas:** every push to `main` touching `terraform/`, `scripts/`, `docker/`,
  `src/`, `pyproject.toml` or `uv.lock` runs `deploy-terraform.yml`: image build, Terraform apply,
  package smoke test, Lambda updates (calc, assistant, and the two specialists from the assistant's
  image), health checks. The specialists are private Lambdas that only the assistant can invoke; the
  `TAVILY_API_KEY` repository secret (set by `scripts/bootstrap.sh`) is their search key.
- **Client:** every push touching `client/` runs `deploy-client.yml` (Pages).
- **Custom domain:** DNS is managed in Infrastructure-GitHub. With a GitHub Actions Pages deploy the
  `CNAME` file is ignored, so the domain is set in the repository's Pages settings
  (or `gh api -X PUT repos/jyjulianwong/AstroLocator/pages -f cname=astrolocator.jyjwong.com`).

## Licence and data

MIT, see [LICENSE](LICENSE). Data credits (JPL DE440s, GeoNames, Open-Meteo, OpenFreeMap) are in
[src/astrolocator/data/ATTRIBUTION.md](src/astrolocator/data/ATTRIBUTION.md).
