« [Ch.10](10-deployment-and-scaling.md) · [Index](README.md) · Next: [Ch.12 — Capstone](12-capstone-exercises.md) »

# Chapter 11 — Observability, safety, and cost control

## The gap this chapter closes

An agent that works in your terminal and an agent you can operate in production are different
things. "Operate" means: when it breaks at 3am, can you tell what happened without reading model
output transcripts line by line? When someone complains their private birth data leaked, can you
prove it didn't, from logs alone? When the bill spikes, do you find out before your card does?
This chapter collects the small, unglamorous pieces of this repo that answer those questions —
individually simple, collectively what separates a demo from an operable service.

## Structured logging, and the one line that could leak personal data

```python
# src/astrolocator/common/logging.py, lines 9-26
class JSONFormatter(logging.Formatter):
    """... CloudWatch Logs Insights and local `jq` both work better against structured
    JSON than free-text messages... `print()` is never an acceptable substitute for logging."""
    def format(self, record: logging.LogRecord) -> str:
        payload = {"timestamp": ..., "level": record.levelname, "logger": record.name,
                   "message": record.getMessage()}
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload)
```

Every log line is one JSON object, which is what lets you later query "every chat turn where
`grounded=false`" with a structured query instead of grepping free text. Now the privacy-critical
part — what actually gets logged for a chat turn:

```python
# src/astrolocator/servers/agent/routes.py, lines 101-110
logger.info(
    "chat turn",
    extra={"data": {"tools": result.tool_calls, "llm_calls": result.llm_calls, "grounded": result.grounded}},
)
```

Read that list again: **tool names, a call count, a boolean.** Not the user's message. Not the
model's reply. Not the birth chart. This is a deliberate, auditable omission, not an accident —
`ARCHITECTURE.md`'s hard-rules table states it as policy: *"Birth details are never stored or
logged server-side... no access logging; a test asserts the place never appears in a response or
in logs."* The exception-handling path is equally careful:

```python
# src/astrolocator/servers/agent/routes.py, lines 95-99
except Exception:
    # Provider errors (rate limits, outages). Details stay out of the response and logs
    # carry no message content.
    logger.exception("assistant turn failed")
    _fail(502, "assistant_unavailable", "The assistant hit a problem. Try again in a moment.")
```

`logger.exception` captures the stack trace (useful for debugging *your* code) but the comment is
explicit that this must never leak into a form that carries user message content — because a
provider error's exception message can, depending on the SDK, quote back part of the request that
triggered it. **The rule to take away: decide what's loggable *before* you write the `except`
block, not by checking after the fact what an exception happens to contain.** A system that
promises "we never log birth data" has to make that true at every single logging call site, not
just the happy path — this is why it shows up as a documented test obligation in `ARCHITECTURE.md`,
not just a comment.

## Secrets: environment locally, SSM in production, one function either way

```python
# src/astrolocator/common/secrets.py
@lru_cache(maxsize=16)
def _ssm_value(parameter: str, region: str) -> str:
    import boto3  # imported lazily so local code never needs AWS
    client = boto3.client("ssm", region_name=region)
    return str(client.get_parameter(Name=parameter, WithDecryption=True)["Parameter"]["Value"])

def resolve_secret(value: str, ssm_parameter: str, region: str) -> str:
    """`value` wins (local development); otherwise read `ssm_parameter` (cached per container)."""
    if value or not ssm_parameter:
        return value
    fetched = _ssm_value(ssm_parameter, region)
    return "" if fetched == "unset" else fetched
```

Three details worth lifting out as reusable patterns: **(1)** `boto3` is imported *inside* the
cached function, not at module top — so a developer running tests locally, with no AWS credentials
at all, never pays the import cost or risks an error from a library that's simply irrelevant to
them; this mirrors Chapter 8's lazy `import litellm`. **(2)** `@lru_cache` on the SSM fetch means
one network round-trip per parameter per warm Lambda container, not one per request — API keys
don't change mid-flight, so re-fetching them every invocation would be pure waste. **(3)** the
`"unset"` sentinel handles an AWS-specific wrinkle (SSM `SecureString` parameters can't be empty
strings) without leaking that wrinkle into any caller — `Provider.api_key()` (Chapter 8) just gets
back `""` for "this provider has no key configured," the same as it would locally. This is a small
but real lesson in abstraction hygiene: when a backing store has a quirky constraint, absorb the
quirk at the boundary, don't propagate it.

## Alarms and a monthly budget: the business-level safety net

Everything in Chapter 10 (bounded loops, throttles, reserved concurrency, Turnstile) is designed
to keep cost *bounded per request*. This repo also has a backstop for "what if all of that still
adds up to more than I'm willing to spend" — `terraform/main.tf`'s alarms:

```hcl
resource "aws_cloudwatch_metric_alarm" "agent_errors" {
  metric_name = "Errors"  namespace = "AWS/Lambda"  period = 300  statistic = "Sum"
  threshold = 5  comparison_operator = "GreaterThanOrEqualToThreshold"
  alarm_actions = [aws_sns_topic.alerts.arn]
  dimensions = { FunctionName = aws_lambda_function.agent.function_name }
}

resource "aws_budgets_budget" "monthly" {
  budget_type = "COST"  limit_amount = tostring(var.monthly_budget_usd)  limit_unit = "USD"
  notification {
    comparison_operator = "GREATER_THAN"  threshold = 80  threshold_type = "PERCENTAGE"
    notification_type = "FORECASTED"  subscriber_email_addresses = [var.alert_email]
  }
}
```

Two different signals, both routed to the same email via SNS: an **error-rate alarm**, scoped
specifically to the agent Lambda's own CloudWatch error metric (separate from the calc Lambda's —
so "the model provider is down" and "the deterministic engine is broken" page you with different,
identifiable alarms), and a **spend forecast alarm** at 80% of a monthly budget, independent of
whether anything is technically "erroring" — a system can run perfectly and still cost more than
intended if a quiet traffic spike is genuine, not abusive. Neither alarm requires you to be
watching a dashboard; both are "tell me, don't make me ask," which is the right default for a
side project with no on-call rotation, and the right *starting point* even for something bigger.

## Separating "configuration" from "secrets" from "constants" (`Settings`)

Re-read `common/settings.py` (quoted in full in Chapter 10) with this lens: every field is either
(a) a non-sensitive, environment-overridable default (`chat_timeout_seconds`, `log_level`), (b) a
sensitive value that's empty by default and resolved through `resolve_secret` (`gemini_api_key`),
or (c) a *pointer* to where a sensitive value lives in production (`ssm_gemini_param`). Notice
what's **not** here: there is no field for the actual production secret value — only the pointer.
This is what the module docstring means by *"secrets are fetched from SSM at runtime by the
caller, never stored here"* — `Settings` itself never holds a plaintext production API key; it
only ever holds either a local-dev convenience value or the *name* of where to go get the real
one. This distinction (value vs. pointer-to-value) is the difference between a config object that
would leak secrets if accidentally logged in full, and one that's safe to log in full, including
in a stack trace. Worth checking in your own systems: can you safely `repr()` your settings
object? If not, you've probably put a real secret where a pointer should be.

## `@lru_cache` as "per-container singleton," and why that's safe *because* of Chapter 4's statelessness

```python
# src/astrolocator/servers/common/services.py, lines 23-24
@lru_cache(maxsize=1)
def get_services() -> Services:
    ...
```

`Services` bundles the ephemeris, city directory, interpretation framework, and recommendation
engine — all expensive-ish to construct, all **read-only facts about the universe**, shared safely
across every request a warm Lambda container handles. This is safe specifically because none of
it is per-request *or* per-user state — contrast with `AgentContext` (Chapter 4), which is
deliberately rebuilt fresh every single request precisely because it *does* carry per-request data
(the birth chart). **A process-wide cache is only as safe as your certainty that nothing inside it
is request-scoped** — mixing the two (e.g. accidentally caching something chart-specific in
`Services`) is a classic way multi-tenant leakage bugs get introduced into otherwise-careful
systems. The fact that this repo's own design docs call the chart "the one thing recomputed every
request" and everything in `Services` "the one thing cached once" is the whole safety argument,
stated as an invariant you could write a test for.

## Checkpoint

- [ ] If you added a new tool that called a third-party API with its own rate limits, where would
      you add an alarm for *that* dependency's failures — a new CloudWatch alarm dimension, a log
      field, both? What would you want paged on versus just visible in a dashboard?
- [ ] `resolve_secret`'s `lru_cache` means a compromised or rotated API key won't take effect in an
      already-warm Lambda container until it's recycled. Is that an acceptable trade-off here, and
      what would you check before deciding the same trade-off is fine in a system you're
      responsible for?
- [ ] Spend one minute trying to think of a field you'd add to `Settings` that would be *unsafe*
      to log in full. Where would it have to be restructured (value vs. pointer, per Chapter 8's
      `key_setting`/`ssm_setting` split) to make logging the whole settings object always safe?

« [Ch.10](10-deployment-and-scaling.md) · [Index](README.md) · Next: [Ch.12 — Capstone](12-capstone-exercises.md) »
