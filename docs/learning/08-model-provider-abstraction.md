« [Ch.7](07-a2a-and-multi-agent.md) · [Index](README.md) · Next: [Ch.9 — Testing agentic systems](09-testing-agentic-systems.md) »

# Chapter 8 — Model-provider abstraction

## The gap this chapter closes

Hard-coding `genai.GenerativeModel("gemini-2.5-flash")` (or the Anthropic/OpenAI equivalent)
directly in your application code works until the day you need to switch providers — for cost, for
an outage, for quality, or because a client wants to bring their own key. `src/astrolocator/agents/common/providers.py`
(99 lines) is a compact example of the standard fix: one small module that turns a config string
into "the right SDK object," so the rest of the codebase (`guide.py`, `chat.py`) never imports a
provider SDK directly and never branches on which provider is active.

## The string-as-config-interface pattern

```python
# src/astrolocator/agents/common/providers.py, lines 1-9 (module docstring)
"""LLM providers: what a model string means and how to build it for ADK.

`ASTRO_AGENT_MODEL` is `<provider>/<model id>`:

    gemini/gemini-2.5-flash                  Gemini, native in ADK (a bare name works too)
    openrouter/anthropic/claude-sonnet-4.5   OpenRouter, through ADK's LiteLlm

Adding a provider LiteLLM supports is one entry in `PROVIDERS` and a key setting.
"""
```

One environment variable (`ASTRO_AGENT_MODEL` → `Settings.agent_model`,
`common/settings.py` line 28) is the entire surface for picking a model, in local dev and in
production alike. `provider/model-id` as a convention is simple enough to type by hand and
unambiguous enough to parse with `str.partition("/")`:

```python
# src/astrolocator/agents/common/providers.py, lines 76-83
def parse(model: str) -> ModelRef:
    head, _, rest = model.partition("/")
    if rest and head in PROVIDERS:
        return ModelRef(PROVIDERS[head], rest)
    if rest:
        known = ", ".join(f"{p}/..." for p in PROVIDERS)
        raise ValueError(f"unknown model provider in {model!r}; use one of: {known}")
    return ModelRef(PROVIDERS[DEFAULT_PROVIDER], model)
```

`gemini-2.5-flash` with no slash defaults to the `gemini` provider (a convenience for the common
case); `openrouter/anthropic/claude-sonnet-4.5` splits once, leaving `anthropic/claude-sonnet-4.5`
as the model id *OpenRouter itself* expects — the first `/` picks your provider abstraction, any
further `/`s are the downstream provider's own namespacing, left untouched. This is the kind of
small parsing decision that's easy to get wrong (e.g. splitting on every `/` and losing the
downstream id) and worth reading once so you recognize the pattern.

## The `Provider` table: one record type, N providers, zero new code paths elsewhere

```python
# src/astrolocator/agents/common/providers.py, lines 25-37
@dataclass(frozen=True)
class Provider:
    name: str
    key_setting: str   # Settings field holding the key
    ssm_setting: str   # Settings field naming the SSM parameter (deployed)
    build: Callable[[str, str], AdkModel]

    def api_key(self, settings: Settings) -> str:
        return resolve_secret(
            str(getattr(settings, self.key_setting, "") or ""),
            str(getattr(settings, self.ssm_setting, "") or ""),
            settings.aws_region,
        )
```

```python
# src/astrolocator/agents/common/providers.py, lines 61-67
PROVIDERS: dict[str, Provider] = {
    "gemini": Provider("gemini", "gemini_api_key", "ssm_gemini_param", _gemini),
    "openrouter": Provider(
        "openrouter", "openrouter_api_key", "ssm_openrouter_param", _litellm("openrouter")
    ),
}
DEFAULT_PROVIDER = "gemini"
```

Each provider is one row: a name, which `Settings` field holds its local API key, which setting
names its SSM parameter in production (Chapter 11 covers `resolve_secret`'s local-vs-SSM
fallback), and a `build` function that turns `(model_id, api_key)` into whatever ADK actually
wants. Adding a third provider — say, direct Anthropic — means adding one dict entry and, if it
needs a new secret, one new `Settings` field; nothing in `guide.py`, `chat.py`, or `tools.py`
changes. That's the test of whether an abstraction earns its keep: **does adding a new case touch
one place, or does it ripple?**

## Two genuinely different "build" strategies behind one interface

```python
# src/astrolocator/agents/common/providers.py, lines 44-46
def _gemini(model_id: str, api_key: str) -> AdkModel:
    # ADK's native Gemini path takes the model name; the key is read from GOOGLE_API_KEY.
    return model_id
```

```python
# src/astrolocator/agents/common/providers.py, lines 49-58
def _litellm(prefix: str) -> Callable[[str, str], AdkModel]:
    def build(model_id: str, api_key: str) -> AdkModel:
        import litellm
        litellm.suppress_debug_info = True
        for name in ("LiteLLM", "LiteLLM Router", "LiteLLM Proxy", "litellm"):
            logging.getLogger(name).setLevel(logging.WARNING)
        return LiteLlm(model=f"{prefix}/{model_id}", api_key=api_key or None)
    return build
```

For Gemini, ADK has a **native** path — you just pass the model name as a bare string, and ADK's
own Gemini integration handles everything (the type alias `AdkModel = str | BaseLlm` exists
precisely because "just a string" is a valid, first-class model reference for ADK, not a
shorthand). For OpenRouter (and by extension anything else), there's no ADK-native integration, so
the repo goes through **LiteLLM**, a separate library that itself abstracts "which of 100+
providers" behind one interface, wrapped in ADK's `LiteLlm(BaseLlm)` adapter. The `_litellm`
closure does one more thing worth noticing: it's **defensive logging configuration**, silencing
three different logger names LiteLLM is known to spam at INFO level, done once at the point where
LiteLLM is lazily imported — `import litellm` happens *inside* the function, not at module level,
so that loading `providers.py` (which every test and every request does) never pays LiteLLM's
import cost unless an OpenRouter model is actually selected.

## Side-channel integration quirks: `GOOGLE_API_KEY`

```python
# src/astrolocator/agents/common/providers.py, lines 86-94
def build(settings: Settings) -> AdkModel:
    ref = parse(settings.agent_model)
    key = ref.provider.api_key(settings)
    if not key:
        raise MissingKeyError(f"{ref.provider.env_var} (or its SSM parameter) is not set")
    if ref.provider.name == "gemini" and not os.environ.get("GOOGLE_API_KEY"):
        os.environ["GOOGLE_API_KEY"] = key
    return ref.provider.build(ref.model_id, key)
```

This is worth calling out because it's a common, slightly uncomfortable reality of provider SDKs:
ADK's native Gemini path doesn't take the API key as an explicit parameter the way `LiteLlm(...,
api_key=...)` does — it reads `GOOGLE_API_KEY` from the process environment, an SDK-level
convention this codebase didn't choose. The fix is contained to one `if` inside `build()`, and the
mutation is guarded (`not os.environ.get(...)`) so a key already set in the environment (e.g. by
the deployment platform) isn't silently overwritten. **When a dependency insists on reading a
global for configuration, isolate the global-setting to one place, document why, and guard against
clobbering something already set** — rather than letting every call site that builds a model
independently decide whether to poke the environment.

## Errors as a typed exception, caught at the HTTP boundary

```python
# src/astrolocator/agents/common/providers.py, lines 97-98
class MissingKeyError(RuntimeError):
    """The configured model's API key isn't available."""
```

```python
# src/astrolocator/servers/agent/routes.py, lines 50-55
def get_chat_model(settings: Annotated[Settings, Depends(get_settings)]) -> str | BaseLlm:
    """Overridable in tests with a scripted model."""
    try:
        return providers.build(settings)
    except providers.MissingKeyError:
        _fail(503, "assistant_not_configured", "The assistant isn't available right now.")
```

A deliberately *specific* exception type, caught exactly once, at the FastAPI dependency boundary,
and turned into a `503` the client can present sensibly ("the assistant isn't available" — not
"the assistant has an error" or a stack trace). Contrast this with the tool-layer convention from
Chapter 3 (return `{"error": ...}`, never raise): the difference is *who* is expected to handle the
failure. A missing API key is an operator problem, not something the model can route around by
trying a different tool argument — raising and catching it once at the system boundary is correct
precisely because no amount of retrying inside the agent loop would fix it.

## Checkpoint

- [ ] `get_chat_model` is itself overridable via FastAPI's dependency injection
      ("Overridable in tests with a scripted model"). Which chapter's testing technique does this
      directly enable, and what gets substituted in place of a real `Provider.build(...)` call?
- [ ] If you added Anthropic directly (not via OpenRouter/LiteLLM), would you write a new `_litellm`-style
      closure, a new bespoke `_anthropic` function, or reuse `_litellm("anthropic")`? What does
      LiteLLM's own provider coverage determine about that choice?
- [ ] Why does `_gemini`'s `build` function ignore its `api_key` parameter entirely (it only
      returns `model_id`) while still being invoked uniformly as `ref.provider.build(ref.model_id, key)`
      alongside `_litellm`'s build, which *does* use its key? What does keeping a uniform call
      signature across both branches buy you, even when one branch doesn't need all the arguments?

« [Ch.7](07-a2a-and-multi-agent.md) · [Index](README.md) · Next: [Ch.9 — Testing agentic systems](09-testing-agentic-systems.md) »
