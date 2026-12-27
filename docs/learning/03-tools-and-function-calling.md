« [Ch.2](02-adk-core-concepts.md) · [Index](README.md) · Next: [Ch.4 — Context and state management](04-context-and-state.md) »

# Chapter 3 — Tools and function calling

## The gap this chapter closes

"Function calling" at the raw-API level means: you send a JSON schema describing a function, the
model returns `{"name": ..., "arguments": {...}}` instead of text, and *you* decide what to do with
that — call a real function, format the result, send it back. ADK automates the schema generation
and the result-feeding, but the interesting engineering is still yours: what should a tool's
*contract* look like so that (a) the model can use it correctly, (b) it can't be used to leak or
fabricate anything, and (c) failures are recoverable mid-conversation rather than fatal. This
chapter is about `src/astrolocator/agents/astro_guide_agent/tools.py`, 530 lines and eleven tools that are a good
template for "tool design" in general.

## How a Python function becomes a tool the model can call

`guide.py` just does this:

```python
# src/astrolocator/agents/astro_guide_agent/agent.py, line 36
tools=list(build_tools(ctx)),
```

`build_tools(ctx)` returns a plain `list[Callable[..., Any]]` — ordinary Python functions, not
decorated, not wrapped in an ADK-specific class. ADK inspects each function's **signature and
docstring** and builds the tool schema (name, parameter types, description) the model sees. This
is the first lesson: *your type hints and docstrings are now part of the API contract with the
model*, not just documentation for other developers. Compare two tools:

```python
# src/astrolocator/agents/astro_guide_agent/tools.py, lines 240-241
def find_nearest_cities(planet: str, angle: str, limit: int = 6) -> dict[str, Any]:
    """The reference cities closest to one planetary line (planet plus angle)."""
```

```python
# src/astrolocator/agents/astro_guide_agent/tools.py, lines 370-381
def recommend_cities(
    goals: list[str],
    mode: str = "best",
    limit: int = 5,
    career_weight: float = 0,
    love_weight: float = 0,
    home_weight: float = 0,
    growth_weight: float = 0,
) -> dict[str, Any]:
    """Rank reference cities. mode: 'best' (one goal), 'balanced' (weakest chosen goal as
    strong as possible), 'custom' (weigh goals with the *_weight arguments, any positive
    scale), or 'pareto' (cities nothing else beats on every chosen goal)."""
```

The second docstring is effectively a mini spec of the tool's modes, written in prose because
ADK's generated schema can't express "these four params only matter if mode=custom." This is a
recurring tool-design move: **flat, simple parameters** ("ADK passes their schema straight to the
model" — `tools.py` line 5 module docstring) plus a docstring that teaches the model the semantics
schema can't carry. Compare this to handing the model a deeply nested Pydantic model as a single
argument — technically possible, but harder for the model to construct reliably. Flat strings,
flat numbers, and a clear docstring consistently outperform clever schemas in practice.

## The tool contract: never raise, always return data

```python
# src/astrolocator/agents/astro_guide_agent/tools.py, lines 5-9 (module docstring)
"""...Tools take flat, simple parameters (ADK passes their schema straight to the model) and
return `{"error": ...}` rather than raising, so the model can tell the person what went wrong.
"""
```

And in practice:

```python
# src/astrolocator/agents/astro_guide_agent/tools.py, lines 79-80
def goal_error(goal: str) -> dict[str, Any]:
    return {"error": f"Unknown goal {goal!r}. Goals are: {', '.join(objectives)}."}
```

This is the opposite instinct from normal Python error handling, and it's correct for tools: an
uncaught exception inside a tool call usually surfaces to the model as an opaque failure it can't
reason about (or worse, crashes the whole turn). A tool that returns `{"error": "..."}` as *data*
lets the model read the error like any other tool result and decide what to do — ask a clarifying
question, try a different city name, or apologize. Every tool in this file that can fail for a
user-correctable reason (`goal_error`, the "Unknown planet" message in `parse_line`, "Couldn't
find a place called..." in `resolve`) follows this. Reserve real exceptions for things the model
genuinely cannot recover from (and that your retry/fallback layer, Chapter 5, should catch).

## Reading one tool end-to-end: `analyse_city`

```python
# src/astrolocator/agents/astro_guide_agent/tools.py, lines 320-337
def analyse_city(city: str) -> dict[str, Any]:
    """Everything about one place for this chart: the strength tier for each goal, the
    lines that support it and any friction, with distances. The place can be any city."""
    track("analyse_city")
    place = resolve(city)
    if isinstance(place, str):
        return {"error": place}
    analysis = ctx.engine.analyse_place(ctx.chart, place)
    payload = place_payload(analysis, objectives)
    nearest = []
    for prox in analysis.proximities[:4]:
        evidence_ledger.note_line(prox.body, prox.angle)
        evidence_ledger.note_distance(prox.distance_km)
        nearest.append(
            {"line": line_label(prox.body, prox.angle), "distance_km": _km(prox.distance_km)}
        )
    payload["nearest_lines_of_any_kind"] = nearest
    return payload
```

Five things happen here that are typical of a well-built tool, not just this one:

1. **`track("analyse_city")`** — every tool call records its own name into
   `ctx.tool_calls` (Chapter 4), which is how `evaluation.py`'s golden tests assert "the model
   called the tool we expected" (Chapter 9), independent of what the model said.
2. **`resolve(city)`** is a shared helper (lines 92-115) that tries the bundled reference-city
   directory first, then falls back to live geocoding. Tools share helpers through closures over
   `ctx` rather than each repeating the lookup — a normal "don't repeat yourself," but worth
   noticing because of *how* it's done (see "closures as the tool factory" below).
3. **String-typed errors propagate as `{"error": ...}`** exactly as described above.
4. **`place_payload(...)` writes to the evidence ledger** (`evidence_ledger.note_percentile`, inside `evidence_for`)
   as a side effect of building the response. The tool's return value and the evidence ledger's audit trail
   are produced by the *same* pass over the data — there's no separate "now go log what I just
   returned" step to forget.
5. **The return value is plain nested dicts/lists** — JSON-serializable by construction, which
   matters because it has to cross the ADK function-response boundary and (for `show_*` tools)
   sometimes becomes UI.

## Closures as the tool factory

```python
# src/astrolocator/agents/astro_guide_agent/tools.py, lines 65-68
def build_tools(ctx: AgentContext) -> list[Callable[..., Any]]:
    framework = ctx.framework
    objectives = list(framework.objectives)
    evidence_ledger = ctx.evidence_ledger
    ...
    return [get_chart_summary, get_planetary_lines, ..., offer_choices]
```

`build_tools` is a factory that **closes over `ctx`** and returns a fresh list of closures every
time it's called — once per chat turn (`guide.py` line 36, called inside `build_guide`, which is
itself called once per `run_turn`). This is the mechanism, not magic, by which the birth chart
gets into every tool without ever being a tool *parameter* the model could see or forge. Compare
this to a class-based tool design (`class AnalyseCityTool: def __init__(self, ctx): ...`) — it
would work the same way, but closures are the idiom this codebase (and ADK's plain-function tool
style) favors because the function signature the model sees stays clean: `analyse_city(city: str)`,
with zero sign of `ctx`, `evidence_ledger`, or `framework` anywhere in the schema. This is the mechanical
half of the "the model never sees birth data" rule; Chapter 4 is the design-level half.

## Interface tools vs. data tools

Look at the tool list's last section (lines 446-516): `show_recommendations`, `show_comparison`,
`offer_choices`. These don't return facts for the model to narrate — they **append to
`ctx.ui_messages`** and return a small acknowledgement (`{"shown": True, ...}`). The model's job is
to decide *that* a card should appear and for *which* goal/cities; the actual numbers on the card
come from the same deterministic engine every other tool uses. This distinction — "tools that
produce facts for the model to speak" vs. "tools that produce UI the model merely triggers" — is
the seam Chapter 6 (A2UI) builds on. Notice the docstring enforcing the split explicitly:

```python
# src/astrolocator/agents/astro_guide_agent/tools.py, lines 448-450
def show_recommendations(goal: str, limit: int = 5) -> dict[str, Any]:
    """Show an interactive card in the chat listing the best places for one goal, each
    with a button that opens the place in the chart panel. Describe the results in text too."""
```

"Describe the results in text too" is a prompt-level instruction embedded in the tool's own
docstring (reinforced again in `prompts/system.md` line 24) — belt-and-braces so the model doesn't
treat the card as a substitute for grounded prose.

## Checkpoint

- [ ] Find a tool in `tools.py` whose docstring encodes behavior that couldn't be expressed in a
      JSON Schema alone (hint: look at `recommend_cities`'s `mode` parameter again, or
      `compare_cities`). Why does that have to live in prose instead of the type system?
- [ ] `get_planetary_lines(planet: str = "", angle: str = "")` requires *at least one* of two
      optional params (lines 191-197). Where is that enforced — in the function signature, or in
      the function body? What would happen to the model's experience if it were only documented in
      the docstring and not actually checked?
- [ ] Why does every tool call `track(name)` even when the tool is just reading data (no UI, no
      mutation)? What later chapter's testing depends on that list existing?

« [Ch.2](02-adk-core-concepts.md) · [Index](README.md) · Next: [Ch.4 — Context and state management](04-context-and-state.md) »
