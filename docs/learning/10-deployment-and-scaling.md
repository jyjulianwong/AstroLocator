« [Ch.9](09-testing-agentic-systems.md) · [Index](README.md) · Next: [Ch.11 — Observability, safety, and cost control](11-observability-safety-cost.md) »

# Chapter 10 — Deployment and scaling patterns

## The gap this chapter closes

Everything so far has been "how the agent behaves inside one process." This chapter is "how do
you run that process in production without the LLM dependency becoming a liability for the rest
of your product, and without a public endpoint in front of your API key turning into an
unbounded bill." These are harness-engineering concerns just as much as grounding or tool design
— they're just infrastructure-shaped instead of code-shaped.

## Pattern 1: split the deterministic path from the LLM path into separate deployables

`ARCHITECTURE.md`'s rule table (line 85):

> `servers/astrocartography/routes.py` and `servers/astrocartography/main.py` never import `agents/` or ADK | ADK and LiteLLM are over
> Lambda's 250 MB zip limit, so they exist only in the container image.

Concretely, this repo ships **two Lambdas from one codebase**: `servers/astrocartography/main.py` (a small zip,
everything except chat) and `servers/agent/main.py` (a container image, chat only), chosen via
`pyproject.toml` optional-dependency extras (`calc` vs `calc`+`server`+`agent`). The reasons,
from `docs/PHASE-0-DESIGN.md` §0 and §5 decision #2:

1. **Dependency weight.** ADK + LiteLLM are heavy (LiteLLM alone was measured at 186 MB in a
   sibling project's venv) — too big for Lambda's 250 MB unzipped zip limit, but fine as a
   container image (10 GB limit). The deterministic path's dependencies (numpy, one ephemeris
   library, a geodesy library) are small and fast to cold-start as a zip.
2. **Blast radius.** If the model provider is down, rate-limiting, or slow, only `/agent/v1/chat`
   degrades. Every other route — chart, recommendations, comparisons, the map — keeps working,
   because it's a separate Lambda with no code path that can even reach the LLM. This is explicit
   in the product's own status line: "the product works with the model provider down."
3. **Cost and cold-start shape.** The cheap, frequently-hit deterministic routes get a fast,
   lightweight cold start; the expensive, rarely-hit (rate-limited, see Pattern 3) chat route pays
   a heavier cold start only when it's actually used.

The general lesson, independent of AWS/Lambda specifics: **identify which parts of your system
have a hard, non-negotiable external dependency (an LLM provider, in this case) and make it
architecturally impossible for a failure in that dependency to take down the parts that don't need
it.** A monolith that imports the LLM SDK at module scope everywhere makes this impossible to
reason about later; this repo's import-direction rule (`astro ← geo ← recommend ← agent/server`,
enforced by the layer table in `ARCHITECTURE.md` §1) is what keeps the split honest as the
codebase grows — it's testable (`recommend -. "never imports" .-x AGENT` in the architecture
diagram) rather than just a convention people remember to follow.

## Pattern 2: bound everything that costs money per call

You met one instance of this in Chapter 2 (`chat_max_llm_calls`). The full set of bounds lives in
`src/astrolocator/common/settings.py` lines 33-38:

```python
chat_timeout_seconds: float = 24.0        # under API Gateway's 30s integration cap
chat_max_llm_calls: int = 8               # hard cap on round trips per turn
chat_max_output_tokens: int = 1200        # cap on what one model call can generate
chat_max_message_chars: int = 1000        # cap on what a user can send in
chat_max_history_messages: int = 16       # cap on how much history gets replayed
```

Each of these is a different *kind* of bound, worth distinguishing:

- **Latency bound** (`chat_timeout_seconds`): enforced in `servers/agent/routes.py` with
  `asyncio.wait_for(run_turn(...), timeout=settings.chat_timeout_seconds)` — wrapping the entire
  agent loop in a hard deadline, turned into a clean `504` (`_fail(504, "assistant_timeout", ...)`)
  rather than letting API Gateway's own 30s cutoff produce an opaque gateway error.
- **Work bound** (`chat_max_llm_calls`): caps the *number* of LLM round trips, independent of how
  long each one takes — this is what actually stops an agent loop that keeps calling tools
  forever.
- **Output-size bound** (`chat_max_output_tokens`): caps the *cost* of each individual call,
  passed straight into `generate_content_config` in `guide.py` line 38.
- **Input bounds** (`chat_max_message_chars`, `chat_max_history_messages`): cap what the *client*
  can make you pay to process — checked explicitly in `servers/agent/routes.py` (`if len(request.message) >
  settings.chat_max_message_chars: _fail(422, "message_too_long", ...)`) and via Pydantic
  `Field(max_length=...)` constraints on the request schema itself (`servers/agent/routes.py` lines 27, 32).

Notice the input bounds are enforced in **two layers** — Pydantic validation at the API boundary
*and* an explicit check inside the handler — because `ChatMessage.text` already has
`Field(max_length=4000)` but the handler separately enforces the tighter, configurable
`chat_max_message_chars` (1000 by default). The Pydantic limit is a hard ceiling against malformed
requests; the settings-driven limit is a tunable product/cost policy. Don't conflate "the type
system won't accept this" with "we don't want to pay for this" — they're different bounds for
different reasons, and conflating them makes the cheaper one (the Pydantic one, in this case) hard
to tune without a code change.

## Pattern 3: throttle and cost-cap at the infrastructure layer too

The application-level bounds above assume honest traffic volume — they don't stop someone hitting
your endpoint a thousand times a second. That's an infrastructure problem, solved in
`terraform/main.tf` and `terraform/variables.tf`, with the key insight being that **the chat route
gets a tighter throttle than everything else**:

```hcl
# terraform/variables.tf, lines 47-57 and 101-111
variable "api_throttle_rate"   { default = 10 }   # whole API, steady state
variable "api_throttle_burst"  { default = 20 }
variable "chat_throttle_rate"  { default = 2 }    # /v1/chat only
variable "chat_throttle_burst" { default = 5 }
```

```hcl
# terraform/main.tf, lines 278-307
resource "aws_apigatewayv2_route" "chat" {
  route_key = "POST /agent/v1/chat"
  target    = "integrations/${aws_apigatewayv2_integration.agent.id}"
}
resource "aws_apigatewayv2_stage" "default" {
  default_route_settings {
    throttling_rate_limit  = var.api_throttle_rate
    throttling_burst_limit = var.api_throttle_burst
  }
  route_settings {
    route_key              = aws_apigatewayv2_route.chat.route_key
    throttling_rate_limit  = var.chat_throttle_rate   # 2 rps vs 10 rps everywhere else
    throttling_burst_limit = var.chat_throttle_burst
  }
}
```

The comment right above the route in the Terraform file says it plainly: `"# The only route that
spends money, so it gets its own, much tighter throttle below."` Layer this with
`agent_reserved_concurrency` (default `-1`, i.e. unreserved on a fresh account, but *settable* to
a hard ceiling on simultaneous invocations — "a hard ceiling on LLM spend," per its own
description in `variables.tf` line 96) and you have three independent brakes on the same risk
(unbounded LLM cost from a public endpoint): per-turn call budget (Pattern 2), per-second request
throttle, and per-moment concurrency cap. **No single bound is sufficient on its own** — a
generous per-second throttle still lets a sustained attacker rack up concurrent invocations;
reserved concurrency alone doesn't stop a burst from queuing and then draining your account over
time once capacity frees up. This is defense in depth applied to *cost*, the same philosophy
Chapter 5 applies to *correctness*.

## Pattern 4: Cloudflare Turnstile as a cost gate, not a security feature

```python
# src/astrolocator/servers/agent/routes.py, lines 65-66
if not await turnstile.verify(request.turnstile_token, settings.turnstile_secret):
    _fail(403, "verification_failed", "Verification failed. Reload the page and try again.")
```

`turnstile.verify` (`servers/agent/turnstile.py`) returns `True` unconditionally if `secret` is empty —
i.e., the check is **fully disabled in local development** with zero code branching, just an empty
setting. In production it's one more filter specifically on the money-spending route, verifying
the request came from a real browser rendering the real page, not a script. It's not there to
secure the astrocartography data (there's nothing secret in a chart) — it exists purely to raise
the cost of automating abuse against Pattern 3's throttles. Recognizing "this control exists to
protect a budget, not to protect data" changes how you reason about its failure mode: `verify`
fails *closed* (any exception returns `False`, `servers/agent/turnstile.py` lines 19-20) because the
downside of a false negative (an annoyed real user) is far cheaper than the downside of a false
positive (unmetered spend) — exactly the same fail-closed instinct as the grounding fallback in
Chapter 5.

## Pattern 5: the deploy pipeline treats the agent image as a build artifact, not a snowflake

The CI workflow (`.github/workflows/deploy-terraform.yml`) builds the agent Lambda like this:

```yaml
# .github/workflows/deploy-terraform.yml, lines 160-169 (abridged)
- run: uv export --frozen --no-dev --no-emit-project --extra calc --extra server --extra agent \
    --no-hashes -o build/requirements-agent.txt
- run: docker buildx build --platform linux/amd64 --provenance=false --push \
    -f docker/agent-lambda.Dockerfile \
    -t "$ECR_URL:$IMAGE_TAG" -t "$ECR_URL:latest" .
```

and `docker/agent-lambda.Dockerfile` (Chapter 10's last piece):

```dockerfile
FROM public.ecr.aws/lambda/python:3.12
COPY build/requirements-agent.txt ./requirements.txt
RUN pip install --no-cache-dir uv && uv pip install --system --no-cache -r requirements.txt
COPY src/astrolocator ${LAMBDA_TASK_ROOT}/astrolocator
CMD ["astrolocator.servers.agent.main.handler"]
```

Three things worth internalizing as general agentic-deployment practice:

- **The lockfile, not `pyproject.toml` directly, drives the image build** (`uv export --frozen`),
  so the exact dependency graph CI tested against is the exact one that ships — no "works on my
  machine, different versions in prod" gap for a system whose correctness partly depends on
  specific ADK/LiteLLM/google-genai versions.
  (`docs/PHASE-0-DESIGN.md` risk R13: "ADK 2.x / A2UI churn... Pin versions; keep ADK behind
  `agents/`.")
- **Every image is tagged by commit SHA *and* `latest`**, and Terraform's `aws_lambda_function`
  resource has `lifecycle { ignore_changes = [image_uri] }` (`terraform/main.tf` line 244) — the
  image is pushed by CI, the running function is updated by a separate `update-function-code` call
  (not shown above, but referenced by the comment), decoupling "build and publish the artifact"
  from "roll it out," which is the standard container-deploy pattern applied to a Lambda that
  happens to be an agent.
- **The ephemeris kernel** (a 32MB data file the astronomy layer needs, unrelated to the LLM) is
  fetched in CI before the image build (`uv run python scripts/fetch_ephemeris.py`) and baked into
  the image by `COPY src/astrolocator ...` — a reminder that an agent's container often needs to
  carry non-model data dependencies too, and those need their own provenance story (this repo
  commits a SHA-256 of the kernel rather than the kernel itself, per `.gitignore`).

## Checkpoint

- [ ] If `agent_reserved_concurrency` were set to, say, `5` on an account with plenty of headroom,
      what would a user experience if request #6 arrived while 5 were in flight? Which Terraform
      resource and which HTTP status code would you expect to trace that back to?
- [ ] Why does the chat Lambda's `timeout` in Terraform (`var.calc_lambda_timeout_seconds`, reused
      for both Lambdas) get set to 29 seconds, one second under API Gateway's 30-second
      integration cap, while the *application-level* `chat_timeout_seconds` setting is 24 seconds
      — a full 5 seconds tighter still? What's each margin protecting against?
- [ ] Sketch, in one or two sentences, what would break (or what you'd have to change) if this
      system ran on a single long-lived server process instead of two independently-scaled,
      stateless Lambdas. Which of this chapter's five patterns depend specifically on "stateless,
      horizontally-scaled, independently-deployed" infrastructure, versus which would carry over
      unchanged to a single server?

« [Ch.9](09-testing-agentic-systems.md) · [Index](README.md) · Next: [Ch.11 — Observability, safety, and cost control](11-observability-safety-cost.md) »
