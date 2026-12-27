« [Index](README.md) · Next: [Ch.2 — ADK core concepts](02-adk-core-concepts.md) »

# Chapter 1 — Why a harness, not just an API call

## The gap this chapter closes

You know how to call `client.messages.create(...)` or `genai.GenerativeModel(...).generate_content(...)`
and get text back. That's an LLM *call*. A **harness** (also called an agent framework, or "the
scaffolding") is everything that turns a single stateless call into a system: multi-turn loops,
tool execution, state that persists across those turns, verification before output leaves the
process, and a UI protocol so the model's output can be more than a string. ADK (Agent Development
Kit) is Google's harness. This repo uses almost none of ADK's fancier features — it uses the
minimum that a *production, public-facing, cost-sensitive* assistant actually needs — which makes
it a good first case study: nothing here is decorative.

## What "agentic" buys you, concretely, in this repo

Look at `src/astrolocator/agents/astro_guide_agent/chat.py`. One HTTP request becomes:

1. An LLM call with tool schemas attached (not just a prompt).
2. The model choosing to call zero or more tools (`get_chart_summary`, `analyse_city`, ...).
3. Those tools running **deterministic Python**, not more LLM calls, and returning structured data.
4. The model getting the tool results fed back to it and producing a final reply.
5. That reply being **checked against what the tools actually returned** before the person sees it.
6. If the check fails, one automatic retry with the violation spelled out, then a safe fallback.

None of steps 2-6 happen with a bare API call. They are what "agent" means in practice: the model
is one participant in a loop that also includes your code, and your code gets the last word.

## Why this repo needed an agent at all

`ARCHITECTURE.md` is explicit about the shape: astronomy and geodesy produce facts
(`astro/`, `geo/`), a versioned YAML framework scores them (`recommend/`), and only *then* does an
LLM get involved — purely to explain those facts in plain language. The hard rule, stated in
`ARCHITECTURE.md` lines 79-91:

> The model never sees birth data... The model never calculates or ranks... Every number and
> ranking comes from a tool; `agent/grounding.py` rejects replies stating figures, lines or places
> no tool returned.

This is the single idea the rest of the pack keeps returning to. An LLM is good at *language*, not
arithmetic or lookups it wasn't trained on. A harness exists to give the model the lookups it needs
(tools) and to take away its ability to just assert a number (grounding). Everything else — ADK's
`Runner`, the evidence ledger, A2UI, the provider abstraction — is in service of that one split.

## Why ADK specifically (and what it isn't)

From `docs/PHASE-0-DESIGN.md` (§5, decision #7): "Single ADK orchestrator, plain function tools,
`contracts.py` seam" was chosen over a multi-agent graph or doing it from scratch on raw API calls,
because a single conversational agent with tools was enough for one assistant that explains one
chart. ADK gives three things for free that you'd otherwise hand-roll:

- A **Runner** that drives the generate → tool-call → tool-result → generate loop until the model
  stops calling tools or you hit a cap (see Chapter 2).
- A **Session** abstraction so "conversation so far" is a first-class object, not a list you
  re-serialize by hand every call (see Chapter 2 and 4).
- **Automatic tool-schema generation** from plain Python function signatures and docstrings — you
  write `def analyse_city(city: str) -> dict[str, Any]`, ADK builds the JSON schema the model sees
  (Chapter 3).

What ADK does *not* give you, and what this repo builds itself: grounding/hallucination defense
(Chapter 5), the UI protocol (Chapter 6), and the deployment shape (Chapter 10). ADK is the
conversation loop; everything that makes the conversation loop *safe to expose to the public
internet* is bespoke, because that part is domain-specific — your rules about what counts as a
hallucination are not something a generic framework can know.

## A note on scale

This is a *small* agent: one agent, eleven tools, one external call pattern per turn (at most
`chat_max_llm_calls` round trips, default 8 — `src/astrolocator/common/settings.py` line 35). That
is deliberate and is itself a lesson: the patterns here (evidence ledger, guard, bounded loop, stateless
session) are exactly the patterns that keep working as you add more tools or more agents, whereas
patterns that only work for a toy demo (trusting the model's text, unbounded tool loops, no budget
cap) break the moment you have real traffic. Chapters 7, 10 and 11 are where "one agent" becomes
"a system with other agents, real users, and a bill."

## Checkpoint

Before moving on, you should be able to answer these without re-reading:

- [ ] What are the two things the model is explicitly forbidden from doing in this system, and
      which two files enforce each one?
- [ ] Name one capability ADK gives you "for free" and one thing this repo had to build itself
      because ADK doesn't provide it.
- [ ] Open `src/astrolocator/agents/astro_guide_agent/chat.py` lines 67-78. Without reading further yet, predict what
      `Runner`, `App`, and `InMemorySessionService` each do, in one sentence each. You'll confirm
      or correct these in Chapter 2.

« [Index](README.md) · Next: [Ch.2 — ADK core concepts](02-adk-core-concepts.md) »
