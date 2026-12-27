# Architecture

A map of where the code lives and how data moves through it. All diagrams are
[Mermaid](https://mermaid.js.org/): GitHub renders them inline, and they're plain text you can
edit in place or paste into <https://mermaid.live> for a visual editor. The proposal and the
decision record are in [docs/PHASE-0-DESIGN.md](docs/PHASE-0-DESIGN.md); this file describes
what exists.

- [1. Deployables and import rules](#1-deployables-and-import-rules)
- [2. Code diagrams (C4 level 4)](#2-code-diagrams-c4-level-4)
- [3. Data flow](#3-data-flow)
- [4. Infrastructure and storage](#4-infrastructure-and-storage)
- [5. Calculation walkthrough](#5-calculation-walkthrough)
- [6. Validation](#6-validation)
- [7. Where to find things](#7-where-to-find-things)
- [8. Glossary](#8-glossary)

---

## 1. Deployables and import rules

Five things run. There is **no database**: the server keeps nothing between requests, and
the person's birth details live only in their browser.

```mermaid
flowchart LR
    subgraph browser["Browser (GitHub Pages)<br/>client/"]
        UI["React app<br/>guide + chat (left)<br/>chart panel (right)"]
        LS[("localStorage<br/>birth details")]
    end

    subgraph calc["Calc Lambda (zip, no ADK)"]
        CMAIN["servers/astrocartography/main.py<br/>Mangum handler"]
    end

    subgraph agent["Agent Lambda (container image)"]
        AMAIN["servers/agent/main.py<br/>Mangum handler"]
    end

    subgraph specialists["Specialist Lambdas (same image, private)"]
        SMAIN["servers/specialists/main.py<br/>A2A app behind Mangum<br/>immigration_agent, careers_agent"]
    end

    TAVILY[("Tavily<br/>web search")]

    subgraph local["Local only<br/>never deployed"]
        S_EPH["scripts/fetch_ephemeris.py"]
        S_HOR["scripts/fetch_horizons_fixtures.py"]
        S_CIT["scripts/build_cities.py"]
        S_EVAL["scripts/run_agent_eval.py"]
    end

    ROUTES["servers/astrocartography/routes.py<br/>deterministic API"]
    CHAT["servers/agent/routes.py<br/>POST /agent/v1/chat"]
    AGENT["agents/astro_guide_agent/<br/>guide, tools, evidence_ledger, grounding"]
    SPEC["agents/immigration_agent<br/>agents/careers_agent"]
    WEB["web_search/"]
    RECOMMEND["recommend/"]
    GEO["geo/"]
    ASTRO["astro/"]
    COMMON["common/<br/>settings, logging, secrets"]

    UI <--> LS
    UI -->|"/astrocartography/v1/*"| CMAIN
    UI -->|"/agent/v1/*"| AMAIN
    CMAIN --> ROUTES
    AMAIN --> CHAT
    CHAT --> AGENT
    S_EVAL --> AGENT
    AGENT -->|"A2A over lambda:Invoke<br/>(lambda_httpx)"| SMAIN
    SMAIN --> SPEC
    SPEC --> WEB
    WEB --> TAVILY
    ROUTES --> RECOMMEND
    AGENT --> RECOMMEND
    RECOMMEND --> GEO
    GEO --> ASTRO
    RECOMMEND --> COMMON
    ASTRO --> COMMON

    AGENT -. "never imported by" .-x ROUTES
    SPEC -. "never import" .-x AGENT
    RECOMMEND -. "never imports" .-x AGENT
```

There are two services, the **Astrocartography API** (calc Lambda) and the **Agent API** (agent
Lambda). They are the same package built two ways (`pyproject.toml` extras `calc` + `server`,
and `calc` + `server` + `agent`). API Gateway routes `/astrocartography/*` to the first and
`/agent/*` to the second, so the product works with the model provider down, and the calc zip
stays small and fast to start. They share code and one deploy workflow, so they are not
deployed independently. Locally, `servers/dev.py` serves both on one port.

**Hard rules**

| Rule | Why |
|---|---|
| Import direction is one way: `astro` ← `geo` ← `recommend` ← `agent` and `server` | Each layer is independently testable and replaceable (astronomical facts → geographical calculations → astrological interpretations → AI explanations). |
| `astro/`, `geo/` and `recommend/` import no FastAPI, no ADK, no boto3 | The deterministic core must run, and be tested, without the web layer or an LLM. |
| `servers/astrocartography/` never imports `agent/` or ADK | ADK and LiteLLM are over Lambda's 250 MB zip limit, so they exist only in the container image. |
| The two services never import each other; what both need lives in `servers/common/` | Each can change without touching the other. A test asserts it. |
| Specialist agents never import each other or the guide; they share only `agents/common/` and `web_search/` | Each can be deployed, replaced or removed alone. A specialist is reached only through the typed contract (`agents/common/contracts.py`). |
| Specialists get one self-contained question and never any birth data | The guide's model never sees birth data either, so it cannot pass any on; the specialist prompts forbid asking for it. |
| A specialist's sources are only URLs its own search returned | `specialist.finalise_reply` rewrites the model's reply into a typed result and drops any URL the search did not return. |
| The model never sees birth data | The chart sits in `AgentContext`; tool arguments carry only goals, place names, planets and angles; tool results carry no birth date, time or place. Tests assert it. |
| The model never calculates or ranks | Every number and ranking comes from a tool; `agent/grounding.py` rejects replies stating figures, lines or places no tool returned. |
| A2UI cards are built by code from tool results | The model decides *that* a card appears; it never writes UI or the numbers on it. |
| Every astrological assumption is data | Weights, valences, themes, decay, tiers live in `data/interpretation/*.yaml`, versioned and hashed; changing them never changes a chart or `chart_id`. |
| Who may use the API is decided only in `servers/common/restrictions.py`, which also words the refusal | One place to edit; the client shows the same error page for every rule. The caller's IP comes from API Gateway, never from a request header. |
| Birth details are never stored or logged server-side | Requests carry them in POST bodies; responses return the UTC instant and zone, not the place; no access logging; a test asserts the place never appears in a response or in logs. |

---

## 2. Code diagrams (C4 level 4)

Each diagram covers one package. Only public classes and functions are listed. Arrows read
"uses".

### 2.1 `common/` and `astro/`: birth data to a chart

```mermaid
classDiagram
    direction LR

    class Settings {
        <<pydantic BaseSettings>>
        ASTRO_ env prefix
        cors_allowed_origins
        geocoding_base_url
        agent_model
        gemini_api_key
        openrouter_api_key
        ssm_gemini_param
        chat limits
        turnstile_secret
    }
    class secrets {
        <<module>>
        resolve_secret(value, ssm_param, region)
    }

    class birth {
        <<module>>
        BirthInput
        ResolvedBirth
        resolve_birth(birth)
        timezone_for(lat, lon)
        AmbiguousBirthTime
        NonexistentBirthTime
        UnknownTimezone
    }
    class bodies {
        <<module>>
        Body : ten bodies
        Angle : AC DC MC IC
    }
    class Ephemeris {
        <<Protocol>>
        snapshot(utc) Snapshot
        metadata() EphemerisMetadata
    }
    class SkyfieldEphemeris {
        JPL DE440s kernel
        apparent geocentric RA and Dec
        GAST
        before 1972 civil time is UT1
    }
    class lines {
        <<module>>
        meridian(longitude)
        horizon_curve(ra, dec, gast, angle)
        build_lines(snapshot)
        validate_geometry(geometry)
        PlanetaryLine
    }
    class chart {
        <<module>>
        ENGINE_VERSION
        compute_chart(utc, ephemeris)
        compute_chart_id(utc, metadata)
        to_geojson(chart)
        Chart
    }

    SkyfieldEphemeris ..|> Ephemeris
    chart --> Ephemeris
    chart --> lines
    lines --> bodies
    birth --> bodies
    secrets --> Settings
```

### 2.2 `geo/`: lines to places

```mermaid
classDiagram
    direction LR

    class proximity {
        <<module>>
        Place
        PlanetaryLineProximity
        line_proximities(lines, place)
        haversine_km(a, b)
    }
    class LineIndex {
        vertex unit vectors per line
        proximities(places) list
        nearest vertex then adjacent great circle arcs
        final distance by geographiclib on WGS84
    }
    class cities {
        <<module>>
        City
        fold(text)
        load_cities() CityDirectory
    }
    class CityDirectory {
        get(city_id)
        search(query, limit)
        accent and case insensitive
    }
    class geocode {
        <<module>>
        Geocoder
        GeocodedPlace
        GeocodingError
        Open-Meteo by default
    }

    LineIndex --> proximity
    CityDirectory --> cities
    geocode --> cities : arbitrary places
```

### 2.3 `recommend/`: places to explained rankings

```mermaid
classDiagram
    direction LR

    class framework {
        <<module>>
        Framework
        Rule
        Valence : supportive or challenging
        load_framework(path)
        parse_framework(text)
        hash : canonical content
    }
    class scoring {
        <<module>>
        score_place(framework, objective, proximities, key)
        Contribution : evidence_id, distance, theme
        ObjectiveScore : affinity, friction, net
        noisy-OR over exp(-d / lambda)
    }
    class RecommendationEngine {
        best_fit(chart, objective, limit)
        custom(chart, weights, limit)
        balanced(chart, objectives, limit)
        pareto(chart, objectives)
        analyse_place(chart, place)
        compare(chart, places)
        stability(utc, objective, window)
        reference scores cached per chart
        mid-rank percentiles and tiers
    }

    RecommendationEngine --> framework
    RecommendationEngine --> scoring
    RecommendationEngine --> LineIndex
    RecommendationEngine --> CityDirectory
    RecommendationEngine --> Ephemeris
    scoring --> framework
```

### 2.4 `agents/astro_guide_agent/`: the guide

```mermaid
classDiagram
    direction LR

    class chat {
        <<module>>
        run_turn(ctx, settings, model, history, message)
        HistoryMessage
        TurnResult
        stateless: fresh in-memory ADK session per request
        one retry on a guard violation then FALLBACK
    }
    class guide {
        <<module>>
        build_guide(ctx, settings, model) LlmAgent
        prompts/system.md
    }
    class tools {
        <<module>>
        build_tools(ctx)
        get_chart_summary
        get_planetary_lines
        find_nearest_cities
        explain_line
        analyse_city
        get_score_breakdown
        recommend_cities
        compare_cities
        show_recommendations
        show_comparison
        offer_choices
        download_report
    }
    class AgentContext {
        <<dataclass>>
        chart
        engine
        evidence_ledger
        ui_messages
        tool_calls
    }
    class EvidenceLedger {
        evidence ids
        distances
        percentiles
        lines
        place names
    }
    class grounding {
        <<module>>
        check_reply(reply, evidence_ledger, directory, context)
        number_citations(reply, evidence_ledger)
        strip_citations(text)
    }
    class a2ui_messages {
        <<module>>
        recommendations(title, rows)
        comparison(title, lines, token)
        choices(question, options)
    }
    class providers {
        <<module>>
        parse(model)
        build(settings)
        gemini native
        openrouter via LiteLlm
    }
    class evaluation {
        <<module>>
        load_cases()
        run_case(case, ctx, settings, model)
        judge(case, result)
    }

    chat --> guide
    chat --> grounding
    chat --> AgentContext
    guide --> tools
    guide --> providers
    tools --> AgentContext
    tools --> a2ui_messages
    AgentContext --> EvidenceLedger
    grounding --> EvidenceLedger
    evaluation --> chat
```

#### The guide and its specialists (`agents/`)

The guide answers calculation questions with its deterministic tools. For questions about moving
to a place it delegates to a **specialist agent** over A2A: the Immigration Agent (`immigration_agent`:
visas, entry, length of stay) or the Careers Agent (`careers_agent`: the job market for a role in a
place). Each specialist is an ADK `LlmAgent` whose only tool is `search_web` (Tavily), local to the
agent; neither has MCP.

```mermaid
sequenceDiagram
    participant G as astro_guide_agent
    participant D as delegation.py
    participant S as specialist (A2A server or Lambda)
    participant T as Tavily
    G->>D: careers_agent(task)
    D->>S: contracts.encode_request(task), within delegation_timeout_seconds
    S->>T: search_web(queries), at most specialist_max_searches
    T-->>S: titles, URLs, snippets
    S-->>D: SpecialistResult JSON (answer, sources, searched)
    D->>G: answer, sources, evidence_id (recorded in the evidence ledger)
```

| Module | Role |
|---|---|
| `agents/common/contracts.py` | The wire format: the question in; `SpecialistResult` (answer, sources, `searched`) out. No ADK imports. |
| `agents/common/specialist.py` | The specialist side: `remember_sources` (what a search returned) and `finalise_reply` (rewrites the model's last message into a result whose `sources` are only URLs the search returned). |
| `agents/common/delegation.py` | The guide side: one tool per specialist, never raising (a timeout or an outage is an `error` the guide explains); `Transport`, `AdkTransport`, `remote_agent` for `http://host:port` and `https://<function>.lambda` addresses. |
| `agents/<name>/{agent,tools}.py`, `prompts/system.md` | One specialist: its prompt, its `search_web` tool and its `build_agent`. |
| `web_search/` | `WebSearchProvider` interface, the Tavily adapter, a factory, and `run_queries`, the part of a search tool every agent shares. |
| `servers/specialists/` | `a2a.py` serves a specialist as an A2A server (local: `scripts/run-services.sh`); `main.py` is the Lambda handler. |

A specialist's answer is web research, not a calculation, so it enters the evidence ledger as its
own kind of evidence: it is cited like a tool result, its sources are shown with the citation, and
the guard lets the reply repeat figures and places that appear in it (`EvidenceLedger.external_text`),
and nothing else.

### 2.4a `lambda_httpx/`: calling a Lambda as if it were HTTP

A standalone package (it imports nothing else from AstroLocator): an `httpx` transport that turns a
request for `https://<function-name>.lambda/<path>` into an API Gateway v2 event, sends it with
`lambda:Invoke`, and turns the reply into an `httpx.Response`. The guide uses it so an A2A client can
reach a private specialist Lambda with IAM as the only access control.

The address is only a name. `.lambda` is not a real top-level domain, so it can never resolve on the
internet: it works only on an `httpx` client that has the transport mounted (`mounts(LambdaTransport())`),
and anything else fails with a DNS error instead of reaching a server. It looks like an `https` URL
because ADK fetches an agent card only from an https URL (or http on loopback). The function name must
be a lowercase DNS label (at most 63 characters). The reply is read whole, so the guide uses
non-streaming A2A (`message/send`); a Lambda cannot stream to it.

Locally the same code path runs over real HTTP: `ASTRO_A2A_SERVER_URLS=immigration_agent=http://127.0.0.1:8301`
against the servers from `scripts/run-services.sh`. Deployed, Terraform sets
`immigration_agent=https://<function-name>.lambda`. Only the address differs between the two.

### 2.5 `servers/`: HTTP layer

```mermaid
classDiagram
    direction LR

    class astrocartography_app {
        <<astrocartography/app.py, main.py>>
        calc Lambda
        handler = Mangum(app)
    }
    class astrocartography_routes {
        <<astrocartography/routes.py>>
        prefix /astrocartography/v1
        GET /framework
        GET /cities and /cities/id
        POST /geocode
        POST /chart
        POST /recommend
        POST /cities/analyse
        POST /compare
        POST /stability
    }
    class agent_app {
        <<agent/app.py, main.py>>
        agent Lambda
        handler = Mangum(app)
    }
    class agent_routes {
        <<agent/routes.py>>
        prefix /agent/v1
        POST /chat
        input limits and timeout under 30 s
        provider errors never leak details
    }
    class turnstile {
        <<agent/turnstile.py>>
        verify(token, secret)
        empty secret disables the check
    }
    class app_factory {
        <<common/app.py>>
        create_app(title, router)
        GET health, docs, openapi.json under the prefix
        restrictions, then CORS
    }
    class restrictions {
        <<common/restrictions.py>>
        RULES : georestriction
        check(ip) Restriction or None
        403 before any route
    }
    class errors {
        <<common/errors.py, schemas.py>>
        chart_for(birth): structured birth errors
        BirthRequest, ErrorBody
    }
    class services {
        <<common/services.py>>
        get_services() cached per container
        ephemeris, directory, framework, engine, geocoder
    }

    astrocartography_app --> app_factory
    agent_app --> app_factory
    app_factory --> restrictions
    astrocartography_app --> astrocartography_routes
    agent_app --> agent_routes
    astrocartography_routes --> errors
    astrocartography_routes --> services
    agent_routes --> errors
    agent_routes --> services
    agent_routes --> turnstile
```

---

### 2.6 `client/`: React app

```mermaid
classDiagram
    direction LR

    class AstroContext {
        <<React context>>
        profile, status, chart
        top places per goal
        framework
        submit(birth) calculates once
        clear()
    }
    class storage {
        <<module>>
        loadProfile / saveProfile / clearProfile
        localStorage only
    }
    class api {
        <<module>>
        chart, recommend, analyse, compare
        geocode, cities, stability, framework
        chat(birth, message, history, token)
        ApiError with code and candidates
    }
    class useChat {
        <<hook>>
        entries, busy, surfaces
        send(text)
        A2UI MessageProcessor
        open_city and open_compare navigate the panel
        choose sends the pick as the next message
    }
    class Guide {
        <<component · left half>>
        BirthForm
        chart summary and stability check
        ChatThread and Composer
    }
    class panels {
        <<right half · HashRouter>>
        Overview and MapPanel
        Ranking
        CityPanel
        ComparePanel
        MethodPanel
    }
    class MapView {
        <<lazy component>>
        MapLibre GL, OpenFreeMap tiles
        one layer per planet and angle
        waypoints are real buttons
    }

    AstroContext --> storage
    AstroContext --> api
    Guide --> AstroContext
    Guide --> useChat
    useChat --> api
    panels --> AstroContext
    panels --> api
    panels --> MapView
```

---

## 3. Data flow

### 3.1 End to end: birth details to explained places

```mermaid
flowchart TD
    FORM["Birth form<br/>date, time, place"] --> GEO1["POST /astrocartography/v1/geocode<br/>(place search)"]
    FORM --> CHART["POST /astrocartography/v1/chart"]
    CHART --> UTC["resolve_birth<br/>local time to UTC<br/>(zone for that date and place)"]
    UTC --> EPH["Ephemeris.snapshot<br/>RA, Dec, GAST"]
    EPH --> LINES["build_lines<br/>MC, IC, AC, DC for 10 bodies"]
    LINES --> CH[("Chart<br/>chart_id = hash of UTC instant<br/>and versions")]

    CH --> PROX["LineIndex.proximities<br/>distance from each city to each line<br/>(WGS84 geodesic)"]
    CITIES[("cities.csv<br/>278 reference cities")] --> PROX
    FW[("interpretation v0.1.1.yaml<br/>versioned, hashed")] --> SCORE
    PROX --> SCORE["score_place<br/>weight x exp(-d / lambda)<br/>noisy-OR per valence"]
    SCORE --> RANK["RecommendationEngine<br/>percentiles and tiers<br/>best, balanced, custom, Pareto"]
    RANK --> PANEL["Chart panel<br/>overview, rankings, city detail, compare"]
    CH --> MAP["Map<br/>GeoJSON lines"]
    RANK --> TOOLS["Assistant tools"]
    TOOLS --> LEDGER[("Evidence ledger")]
    LEDGER --> GUARD["Grounding guard"]
    GUARD --> REPLY["Reply with citations<br/>and A2UI cards"]
```

### 3.2 A chart request

```mermaid
sequenceDiagram
    participant B as Browser
    participant R as astrocartography/routes.py
    participant BI as astro/birth.py
    participant E as SkyfieldEphemeris
    participant L as astro/lines.py
    B->>R: POST /astrocartography/v1/chart {birth}
    R->>BI: resolve_birth(birth)
    alt clock time skipped or repeated
        BI-->>R: NonexistentBirthTime or AmbiguousBirthTime (both candidates)
        R-->>B: 422 {code, message, candidates}
    else resolves
        BI-->>R: ResolvedBirth (UTC, zone, warnings)
        R->>E: snapshot(utc)
        E-->>R: positions, GAST
        R->>L: build_lines(snapshot)
        L-->>R: 40 validated lines
        R-->>B: chart, GeoJSON, birth (no place echoed)
    end
```

### 3.3 Recommendations and the stability check

```mermaid
sequenceDiagram
    participant B as Browser
    participant R as routes.py
    participant G as RecommendationEngine
    participant P as LineIndex
    B->>R: POST /astrocartography/v1/recommend {birth, mode, goals}
    R->>R: chart for the birth instant
    R->>G: best_fit / balanced / custom / pareto
    G->>G: reference scores cached per chart_id and framework hash
    opt not cached
        G->>P: proximities for all reference cities (about 0.25 s)
        P-->>G: distances and nearest points
        G->>G: score every goal, mid-rank percentiles, tiers
    end
    G-->>R: ranked places with contributions
    R-->>B: ranking, framework version and hash
    Note over B,G: POST /astrocartography/v1/stability repeats this for up to 9 charts across the<br/>birth-time window and reports which top places survive
```

### 3.4 One chat turn

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as agent Lambda
    participant L as LLM
    participant T as tools + evidence_ledger
    participant GR as grounding guard
    B->>A: birth, history (text only), message, Turnstile token
    A->>A: verify token, check limits, compute chart
    A->>L: system prompt, history, tool schemas (no birth data)
    L-->>A: tool calls (goal, place names, planet, angle)
    A->>T: run tools
    T-->>A: results with evidence ids, evidence_ledger records every fact
    A->>L: tool results
    L-->>A: reply with citations
    A->>GR: check against the evidence_ledger
    alt violations
        GR-->>A: reasons
        A->>L: reject, ask again from tool results
        L-->>A: second reply
        A->>GR: check again
    end
    alt still failing
        A-->>B: fallback text, no figures, cards from tools only
    else grounded
        A-->>B: reply with numbered citations, evidence list, A2UI messages
    end
    B->>B: A2UI buttons: open_city and open_compare navigate the panel and choose sends the next message
```

### 3.5 Birth time and the map

Every line's longitude shifts 15 degrees per hour of birth time, so the exact time matters far
more than it first seems.

```mermaid
flowchart LR
    T["Birth time<br/>+/- 1 hour"] --> G["GAST changes 15.04 degrees"]
    G --> MC["Every MC and IC line moves west 15 degrees"]
    G --> AC["AC and DC curves move with them"]
    MC --> R["Top places can reshuffle completely"]
    AC --> R
    R --> S["Stability check:<br/>chart at 9 times across the window,<br/>report which top places survive"]
    U["No birth time"] --> X["No map is calculated"]
```

---

## 4. Infrastructure and storage

```mermaid
flowchart TB
    subgraph gh["GitHub"]
        REPO["jyjulianwong/AstroLocator<br/>public, MIT"]
        PAGES["GitHub Pages<br/>astrolocator.jyjwong.com"]
        ACT["Actions<br/>CI, deploy-terraform, deploy-client"]
    end

    subgraph cf["Cloudflare"]
        DNS["CNAME to jyjulianwong.github.io<br/>(Infrastructure-GitHub)"]
        TS["Turnstile (optional)"]
    end

    subgraph aws["AWS eu-west-2"]
        APIGW["API Gateway HTTP API<br/>default throttle 10 rps<br/>POST /agent/v1/chat 2 rps"]
        CALC["Lambda calc (zip, 1769 MB)"]
        AGENT["Lambda agent (container, 1769 MB)"]
        SPECL["Lambdas immigration, careers<br/>(same image, 1769 MB, private,<br/>no API Gateway route)"]
        ART[("S3 artifacts<br/>calc zip")]
        ECR[("ECR<br/>agent image")]
        SSM[("SSM SecureStrings<br/>model and Tavily keys")]
        CW[("CloudWatch logs and alarms")]
        SNS["SNS email alerts"]
        WARM["EventBridge warm-up ping<br/>every 5 minutes"]
        STATE[("S3 + DynamoDB<br/>Terraform state and lock")]
    end

    subgraph llm["Model provider"]
        GEM["Gemini or OpenRouter"]
    end

    subgraph search["Web search"]
        TAV["Tavily"]
    end

    ACT -->|"OIDC role"| aws
    ACT -->|"build and deploy"| PAGES
    DNS --> PAGES
    PAGES -->|HTTPS| APIGW
    TS -.-> AGENT
    APIGW --> CALC
    APIGW --> AGENT
    ART --> CALC
    ECR --> AGENT
    ECR --> SPECL
    AGENT -->|"lambda:InvokeFunction"| SPECL
    SPECL --> TAV
    AGENT --> SSM
    AGENT --> GEM
    CALC --> CW
    AGENT --> CW
    CW --> SNS
    WARM --> CALC
    WARM --> AGENT
    WARM --> SPECL
```

| Where | What | Notes |
|---|---|---|
| Browser `localStorage` (`astrolocator.profile.v1`) | Birth details | The only place they are kept. "Forget my details" removes them. |
| S3 `<account>-jyjulianwong-astloc-artifacts` | calc Lambda zip, versioned by commit | The zip (about 113 MB with the ephemeris kernel) is over Lambda's 50 MB direct-upload limit. |
| ECR `jyjulianwong-astloc-lambda-agent` | Container image of the assistant **and** both specialists | One build; each function has its own command (Terraform `image_config`). Keeps the latest three. |
| Lambda `jyjulianwong-astloc-immigration-agent`, `-careers-agent` | The specialist agents | Private: no API Gateway route, no Function URL. Only the assistant's role may `lambda:InvokeFunction` them. Timeout 20 s; `for_each` over `local.specialists`, so a third specialist is one entry. |
| SSM `/jyjulianwong-astloc/gemini_api_key`, `/openrouter_api_key`, `/tavily_api_key` | Model and web-search keys | SecureStrings; an unused provider holds the placeholder `unset`. The specialists' roles read them; the assistant's role reads only the model keys. |
| S3 + DynamoDB `jyjulianwong-astloc-terraform-*` | Terraform state and lock | Created once by `terraform/bootstrap`. |
| Server memory | Reference scores per chart (LRU of 8) | Per warm container; no personal data in the key (the chart id hashes the instant, not the place). |

**Cold starts.** The assistant's image (ADK) takes longer to start than API Gateway's 30 s allows
for a cold first request, so: both Lambdas get a full vCPU (1769 MB), heavy start-up (services,
timezone data, a first chart) runs in the init phase (`server/lambda_handler.py`), and an
EventBridge rule pings both every 5 minutes to keep one container warm. A request that still
hits a cold container returns a gateway 503/504, which the client explains and the person retries.
The specialists are pinged too.

**Time budget of a turn that delegates.** API Gateway cuts a request at 30 s and the assistant
Lambda at 29 s. Nested inside that, from the outside in: the chat turn (`ASTRO_CHAT_TIMEOUT_SECONDS`,
24 s), the guide's wait for one specialist (`ASTRO_DELEGATION_TIMEOUT_SECONDS`, 14 s), the
specialist Lambda (20 s, which also ends an abandoned call's billing), and inside the specialist
its search cap (`ASTRO_SPECIALIST_MAX_SEARCHES`, 3 queries per call, `basic` search depth). A
specialist that is slow or down is an `error` the guide explains, not a failed turn. The warm and
cold latency of the whole path has not yet been measured against AWS; do that first after the
first deploy, and if it does not fit, run the specialists in the assistant's own process
(`AdkTransport` with local agents) instead of over A2A.

Terraform lives in `terraform/` (main stack) and `terraform/bootstrap/` (state bucket, lock
table, and the GitHub OIDC role; applied once by `scripts/bootstrap.sh`, so CI can't rewrite its
own permissions). The deploy workflows run only while the repository variables
`AWS_DEPLOY_ENABLED` and `PAGES_DEPLOY_ENABLED` are `true` (both are, since 2026-12-22).

---

## 5. Calculation walkthrough

1. **Local time to UTC** (`astro/birth.py`). The zone comes from the birthplace coordinates
   (offline `timezonefinder`) and the IANA database applies the offset *in force on the birth
   date*. A skipped hour raises `NonexistentBirthTime`; a repeated hour raises
   `AmbiguousBirthTime` with both candidates until the caller picks `fold`. Dates before 1970
   and local-mean-time eras carry warnings; an explicit UTC offset overrides.
2. **Positions** (`astro/ephemeris.py`). Apparent geocentric right ascension and declination
   of date for ten bodies, plus Greenwich apparent sidereal time (GAST). Before 1972 the
   civil time is taken as UT1, not UTC. Beyond about 2030 predicted Delta-T makes sidereal
   time drift; irrelevant to birth charts.
3. **Lines** (`astro/lines.py`). With hour angle `H = GAST + lon - RA`:

   | Line | Condition | Geometry |
   |---|---|---|
   | MC | `H = 0` | the meridian at `lon = RA - GAST` |
   | IC | `H = 180` | the opposite meridian |
   | AC, DC | `cos H = -tan(lat) tan(dec)` | parametrised by `H` in 0 to 180: `lat = atan(-cos H / tan dec)`, `lon = RA - GAST` minus (AC) or plus (DC) `H` |

   Parametrising by `H` instead of latitude avoids the singularity where the curve turns back
   at `90 - |dec|`. No AC/DC line exists poleward of that. Curves are sampled adaptively
   (chords up to 0.25 degrees) and cut *exactly* at the antimeridian (the crossing hour
   angle is solved, not interpolated), so every vertex lies on the horizon to rounding error.
4. **Chart** (`astro/chart.py`). Positions, 40 lines, and metadata (engine version,
   ephemeris library, version and kernel hash, conventions, line config). `chart_id` hashes
   the UTC instant plus those versions and **not** the birthplace, which doesn't affect the
   lines. Bump `ENGINE_VERSION` whenever output can change.
5. **Distance** (`geo/proximity.py`). Nearest vertex in 3-D unit-vector space (no antimeridian
   or pole special cases), refinement on the adjacent great-circle arcs, final distance by
   `geographiclib` on WGS84 for lines within 2,000 km, and the spherical distance beyond that (within
   0.5%; such a line contributes under 0.05% to any score). Brute force agrees within 0.1 km up to 2,000 km.
6. **Score** (`recommend/scoring.py`). Per rule: `x = weight * exp(-d / lambda)`. Same-valence
   lines combine as noisy-OR (`1 - prod(1 - x)`), so stacking saturates. *Affinity* and
   *friction* are reported separately; `net = affinity - friction_weight * friction` only
   ranks. Strength is shown as a percentile among the reference cities for that chart, never
   as a probability.

Conventions: geocentric (no parallax; the Moon differs by up to about 1 degree), geometric
horizon (no refraction or semi-diameter), spherical-Earth latitude, Mars to Pluto via system
barycenters.

---

## 6. Validation

| Check | Reference | Result |
|---|---|---|
| RA, Dec, ecliptic positions, 10 bodies x 14 dates (1850 to 2149) | JPL Horizons (committed fixtures) | Planets within about 2 arcseconds; Moon and sidereal time within 0.0002 degrees to 2012 |
| AC and DC altitude is 0; MC and IC on the meridian | Skyfield topocentric altitude (WGS84) | Within 0.25 degrees (geodetic versus spherical latitude) |
| RA, Dec, sidereal time | Swiss Ephemeris, Moshier mode (dev dependency only) | Within 0.005 degrees (Moon 0.02) |
| MC longitude is RA minus GAST | Horizons numbers alone | Within 0.002 degrees to 2030 |
| Geodesic distances | Brute-force dense resampling with `geographiclib` | Within 0.1 km, including date line, 80 degrees north, curved lines |
| Grounding guard | Unit tests plus scripted-model turns | Invented distance, percentage, line, place and promise are all rejected |
| Whole journey | Playwright against the real backend, rule-based stand-in for the model | Birth to chart to places to compare to chat card to citation |

The assistant has been run against live Gemini: all 16 golden cases in `evaluation/golden.jsonl` pass
against the deployed API (grounded replies, correct refusals; tool selection is only checked by
`scripts/run_agent_eval.py`, which needs a local key).

---

## 7. Where to find things

```
src/astrolocator/
├── common/       settings (ASTRO_ prefix), JSON logging, secrets (SSM)
├── astro/        bodies, birth, ephemeris, lines, chart
├── geo/          proximity, cities, geocode
├── recommend/    framework, scoring, engine
├── agents/       common/ (providers, contracts, delegation, specialist, prompts),
│                 astro_guide_agent/ (agent, tools, evidence_ledger, grounding, a2ui_messages,
│                 chat, evaluation, prompts/), immigration_agent/ and careers_agent/
│                 (agent, tools, prompts/system.md)
├── web_search/   base, tavily_provider, factory, queries
├── lambda_httpx/ httpx transport for https://<function>.lambda (urls, events, transport)
├── servers/      common/ (app factory, restrictions, lambda_handler, services, errors,
│                 schemas), astrocartography/, agent/ (main, app, routes, ...) and
│                 specialists/ (a2a, main), dev.py
└── data/         cities.csv, interpretation/v0.1.1.yaml, ephemeris/ (kernel git-ignored,
                  SHA-256 committed), ATTRIBUTION.md
client/           Vite + React + TypeScript + Tailwind (src/, tests/integration/)
terraform/        main stack; bootstrap/ (state, lock, GitHub OIDC role)
docker/           agent-lambda.Dockerfile
scripts/          fetch_ephemeris, fetch_horizons_fixtures, build_cities, package_lambda,
                  bootstrap, run-services, run_agent_eval
evaluation/       golden.jsonl
tests/            unit/, integration/, validation/ (+ fixtures/), agents/, e2e/test_server.py
docs/             PHASE-0-DESIGN.md
.github/workflows/  ci (gitleaks, pytest matrix, client), deploy-terraform, deploy-client
```

---

## 8. Glossary

| Term | Meaning |
|---|---|
| Astrocartography | Mapping where on Earth each planet was rising, setting, or overhead or underfoot at the moment of birth. |
| MC (Midheaven) | The planet is at its highest point overhead. Traditionally linked to career and public life. |
| IC (Lower midheaven) | The planet is at its lowest point, beneath your feet. Traditionally linked to home and roots. |
| AC (Rising) | The planet is on the eastern horizon. Traditionally linked to identity. |
| DC (Setting) | The planet is on the western horizon. Traditionally linked to partnerships. |
| Right ascension, declination | A body's position on the celestial sphere; declination decides how far poleward its rising and setting lines reach. |
| Hour angle | How far a body is past the local meridian, in degrees; 0 on the MC line. |
| GAST | Greenwich apparent sidereal time: the Earth's rotation angle, which fixes where each line sits in longitude. |
| Ephemeris | A table of planetary positions; here JPL's DE440s kernel read by Skyfield. |
| Reference cities | The 278 bundled cities every ranking is compared against. Any other place can still be analysed. |
| Affinity, friction | Strength of supportive lines and of challenging lines near a place, kept separate. |
| Tier, percentile | "Stronger than N% of reference cities" for this chart. A ranking, not a probability. |
| Evidence ledger | The facts the tools returned during one chat turn; replies may only state those. |
| Grounding guard | The deterministic check that a reply contains no figure, line, place or promise missing from the evidence ledger. |
| A2UI | The protocol the assistant's interactive cards use; the browser renders them with the stock renderer. |
