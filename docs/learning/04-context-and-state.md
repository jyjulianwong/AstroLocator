« [Ch.3](03-tools-and-function-calling.md) · [Index](README.md) · Next: [Ch.5 — Grounding and hallucination control](05-grounding-and-hallucination-control.md) »

# Chapter 4 — Context and state management

## The gap this chapter closes

In a raw API call, "state" is just whatever list of messages you send. The moment you add tools,
you need a second kind of state: things the *tools* need (database handles, computed data,
per-request secrets) that are not part of the conversation and must never become part of it. Mixing
these two kinds of state up is one of the most common harness bugs — it's how private data leaks
into prompts, or how a tool ends up trusting something the user typed. This chapter is about
`src/astrolocator/agents/astro_guide_agent/context.py` — nineteen lines that are worth more than their size.

## Two kinds of state, two different trust boundaries

```python
# src/astrolocator/agents/astro_guide_agent/context.py
@dataclass
class AgentContext:
    chart: Chart
    engine: RecommendationEngine
    directory: CityDirectory
    framework: Framework
    geocoder: Geocoder
    evidence_ledger: EvidenceLedger = field(default_factory=EvidenceLedger)
    # A2UI messages produced by tools this turn, in order.
    ui_messages: list[dict[str, Any]] = field(default_factory=list)
    tool_calls: list[str] = field(default_factory=list)
```

- **Conversation state** (ADK's `Session`/`Event`s, Chapter 2): what the model has said and been
  told. This is fundamentally *text the model produces or consumes*, and in this system, text sent
  by the model is never fully trusted — it has to pass the grounding guard (Chapter 5) before a
  person sees it, and the user's own text in `history` is never trusted as fact either (see below).
- **Application state** (`AgentContext`): the birth chart, the recommendation engine, the evidence
  evidence ledger. This never goes *into* the model's context window as data — it's only reachable from
  inside tool closures (Chapter 3). The model can cause a tool to be called, but it cannot read
  `ctx.chart` directly, and nothing in `AgentContext` is serialized into a prompt.

This is the concrete answer to "where does ADK's session state end and my own state begin": ADK
owns the conversation; you own everything the conversation triggers. Conflating them — e.g.
stuffing the chart into the session as a system message "for convenience" — is exactly the mistake
the hard rule in `ARCHITECTURE.md` (line 86) is written to prevent: *"The model never sees birth
data; the chart sits in `AgentContext`; tool arguments carry only goals, place names, planets and
angles; tool results carry no birth date, time or place."*

## Where `AgentContext` is built, and why that's the trust boundary

```python
# src/astrolocator/servers/agent/routes.py, lines 74-81
_, chart = _chart_for(request.birth, services)
ctx = AgentContext(
    chart=chart,
    engine=services.engine,
    directory=services.directory,
    framework=services.framework,
    geocoder=services.geocoder,
)
```

The chart is computed from the birth data **before** the agent ever starts, in the HTTP handler,
from the request body — never from anything the model says. A malicious or confused model
cannot change whose chart it's explaining, because the chart was fixed the moment the context
object was constructed, long before the model is invoked (`guide.py` → `chat.py` → `run_turn`,
Chapter 2). This is "constructor injection" as a *security* pattern, not just a dependency-injection
nicety: by the time any model-controlled code path runs, the trusted inputs are already frozen into
an object the model has no reference to.

## `evidence_ledger`, `ui_messages`, `tool_calls`: outputs disguised as state

The last three fields are mutable accumulators that tools write into as a *side effect* of
answering the model's calls, and that `run_turn` reads back out once the turn is over
(`chat.py` lines 130-147, returned as part of `TurnResult`). They exist on `AgentContext` — not as
return values threaded through the call stack — because tools are plain functions called by ADK's
internals, not by code you control the return path of. If you need a tool's *side channel* output
(not what the model sees, but what your own code needs afterward), it has to live somewhere every
tool closure can reach and somewhere the orchestrating code can read back: a context object, not a
return value. This is a pattern worth generalizing: **any time a tool needs to communicate
something to your harness that isn't meant for the model to read back as text, put it on the
context, not in the tool's return value.** The evidence ledger (Chapter 5) and the A2UI surfaces
(Chapter 6) both use exactly this mechanism.

## Why statelessness (one `AgentContext` and one `Session` per HTTP request)

Re-read `chat.py`'s module docstring:

> The server keeps no conversation. Each request carries the earlier messages (text only); they
> seed a fresh in-memory ADK session, the guide answers, and the reply is checked against the
> evidence the tools returned. **Tool results never come from the client, so history can't forge
> facts.**

Unpack that last sentence, because it's the crux of the trust model: the client sends `history` as
plain `{role, text}` pairs (`servers/agent/routes.py` lines 25-32, `ChatMessage`/`ChatRequest`). It is
*replayed into the session as events* (Chapter 2), but **it is never replayed into the evidence
evidence ledger**. So even if someone tampered with the client and sent a fabricated history claiming
`"The tool told me London is 3km from a Saturn line"`, that claim becomes conversational context
the model might repeat — but `grounding.py`'s checks run against the evidence ledger built *this turn*, not
against anything claimed in history. (There is one narrow, deliberate exception: `check_reply`
takes an `allowed_context` string — the concatenation of this turn's history and message — so a
distance or percentage or city name *the user themselves just typed* can be echoed back without a
tool call, which is necessary for natural conversation ("you said Paris, right?") without
reopening the door to the model inventing numbers. See `grounding.py` lines 74-75 and Chapter 5.)

Statelessness is also what makes the two-Lambda deployment in Chapter 10 trivial: there is no
session affinity to manage, no sticky routing, no shared cache to keep in sync — every request is
a closed universe that rebuilds exactly as much state as it needs and discards all of it when it's
done.

## Contrast: what this would look like with real persistence

If AstroLocator needed to resume a conversation across days, or needed exactly-once tool
side-effects (e.g., "send an email"), you'd reach for ADK's persistent `SessionService`
implementations instead of `InMemorySessionService`, and you'd need to decide what belongs in the
*session* (conversation) versus a *separate* store for `AgentContext`-like application state (which
would then need its own persistence and its own trust boundary — e.g., "can this session's stored
chart be re-used, or must it be recomputed per request because interpretation data might have
changed?"). The fact that this repo chose "recompute `AgentContext` fresh every request, keep the
session in memory and ephemeral" is a direct consequence of the product having no accounts and no
database (`docs/PHASE-0-DESIGN.md` §1, "No database in the MVP") — not a limitation of ADK. Know
which constraint you're actually under before reaching for a stateful session store.

## Checkpoint

- [ ] If you added a tool that needed to call an external paid API (say, a weather lookup), would
      its API key belong on `AgentContext`, in `Settings` (`common/settings.py`), or passed as a
      tool argument? Justify it in terms of the trust boundary this chapter describes.
- [ ] `ctx.tool_calls` and `ctx.ui_messages` are both lists that tools append to. Could either of
      them instead have been implemented as ADK session *state* (`session.state[...]`) rather than
      fields on a plain dataclass? What would you gain or lose by doing that?
- [ ] Why is `history` (text) safe to trust for display/replay but not safe to trust as evidence?
      Write the one-sentence rule you'd give a new engineer joining this codebase.

« [Ch.3](03-tools-and-function-calling.md) · [Index](README.md) · Next: [Ch.5 — Grounding and hallucination control](05-grounding-and-hallucination-control.md) »
