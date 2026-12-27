« [Ch.6](06-a2ui-generative-ui.md) · [Index](README.md) · Next: [Ch.8 — Model-provider abstraction](08-model-provider-abstraction.md) »

# Chapter 7 — A2A and multi-agent systems (the road not yet taken)

> **Update, 2026-12-27.** The trigger this chapter names has happened: two real specialists now
> exist (the Immigration and Careers agents), and the guide delegates to them over A2A. The
> chapter below is the reasoning that led there and is kept as written, so read "A2A is not used"
> as the state *before* this change. What was built is in `ARCHITECTURE.md` (sections 2.4 and 2.4a
> and 4) and `CHANGELOG.md` (2026-12-27): a typed contract (`agents/common/contracts.py`, the seam
> this chapter describes), one never-raising delegation tool per specialist, specialists served as
> A2A servers locally and as private Lambdas invoked with `lambda:Invoke` when deployed, and
> specialist answers entered into the evidence ledger so the grounding guard still holds.

## Why this chapter is different from the others

Every other chapter points at code that exists. This one is about a decision the repo's author
made *not* to write code — and that decision, documented in the open, is more instructive than a
toy A2A integration would have been. You'll leave this chapter able to explain what A2A is, why a
competent team chose not to use it here, and exactly where the seam for it would go if a second
agent ever became necessary. That's the actual skill: knowing when a pattern is premature, not
just knowing the pattern.

## What A2A is, conceptually

Function/tool calling (Chapters 2-3) is how an agent calls **deterministic code**. A2A
(Agent2Agent) is a protocol for how an agent calls **another agent** — a separate, independently
deployed, possibly differently-built service that itself wraps an LLM and makes its own decisions,
exposed over a standard interface (an "agent card" describing its capabilities, and a task/message
request-response or streaming protocol). The distinction that matters: a *tool* is a known,
bounded, deterministic function you wrote and trust completely (Chapter 3's "never raise, always
return data" contract is only possible because you own the whole implementation). A *remote agent*
reached over A2A is another black box with its own model, its own judgment, and its own failure
modes — you're composing agents, not composing functions. That changes what you can guarantee:
grounding (Chapter 5) over your own tools is built on "the evidence ledger only contains facts my own
deterministic code produced"; grounding over a remote agent's output requires trusting (or
independently re-verifying) a *different team's* harness, which is a materially harder problem.

In the Google ADK ecosystem specifically, A2A is the standard that lets an ADK agent (or any
A2A-compliant agent, regardless of what framework built it) delegate a sub-task to another agent
over HTTP, discoverable via an agent card, rather than hand-rolling a bespoke RPC between two
Python services. It's the right tool when you have **genuinely separate specialists** — different
teams, different deploy cadences, different trust domains, or an agent built in a different stack
entirely — not a mechanism for splitting one team's one codebase into multiple processes for its
own sake.

## What this repo decided, in its own words

Two documents record the decision. `ARCHITECTURE.md`'s one-line summary:

```markdown
> - A2A is not used; the A2A seam wasn't needed with a single agent.
```

`docs/PHASE-0-DESIGN.md` is more detailed, and shows the decision being made explicitly rather
than by default. In the "where I disagree with the brief" table (line 85-86):

```markdown
| MCP server, optional | Right to defer | Direct ADK function tools. LasagnaStack-Agent's
  `contracts.py` seam is the later MCP/A2A hook |
| "Do not implement A2A in MVP" vs your stated stack | Genuine tension, see §9 |
  Build the typed contract seam now; add no remote agents |
```

And the final open-questions resolution (§9, line 507):

```markdown
1. **A2A:** typed contract seam now, no remote agents until a real specialist exists.
```

Read that sequence carefully — it's a template for how to make this kind of call on your own
projects:

1. **Name the tension explicitly** rather than silently picking a side. The author's own stated
   technology stack said "ADK + A2A seam"; the actual requirement ("do not implement A2A in MVP")
   pointed the other way. Writing both down, in a design doc someone else could review, is the
   actual engineering discipline — not the choice itself.
2. **Separate "use the protocol" from "build the seam that would make adopting the protocol
   cheap later."** The decision is not "A2A, yes or no forever" — it's "not yet, but leave a seam."
3. **Define what would change the answer**: "no remote agents until a real specialist exists."
   That's a concrete, falsifiable trigger condition, not a vague "we'll revisit later."

## Where the seam actually is in this codebase

The seam referenced above is the **tool boundary itself** (Chapter 3), not a separate abstraction
layer that was built and left unused. Look again at how `build_tools(ctx)` returns plain callables
and `build_guide` hands them to `LlmAgent(tools=...)` (`guide.py` line 36). ADK's `LlmAgent`
accepts tools that are plain functions *or* other agents wrapped as callable tools *or*, with the
A2A extension installed, remote agents described by an agent card — from the orchestrating
`LlmAgent`'s point of view, these all show up the same way: something in the `tools=[...]` list
that it can call and get a result from. (The design doc's reference to "LasagnaStack-Agent's
`contracts.py` seam" — a sibling project's pattern of typed request/result dataclasses with zero
ADK imports — is the same idea pushed one step further: define the *contract* a specialist must
satisfy independently of whether that specialist today is a local Python function, and tomorrow is
a remote A2A agent behind that same contract.)

Concretely, if AstroLocator ever grew a second, genuinely distinct capability — say, a "transit
forecaster" that reasons about *moving* planetary influences over the next year, built and
iterated on by a different part of the project with its own model/prompt/eval cycle — the honest
way to add it is:

1. Define what it needs as input and returns as output as a small typed contract (mirroring
   `AgentContext`/tool-result shapes here), independent of transport.
2. Decide: is this a **tool** (a function your orchestrator calls directly, in-process, that you
   fully trust and can unit test like `tools.py`) or an **agent** (something with its own prompt,
   its own model choice, its own retry/grounding logic, deployed and versioned separately)?
3. Only if it's genuinely the second thing — a separate agent with separate judgment — does A2A
   (agent card, task protocol) earn its complexity. If it's "a function that happens to be
   complicated," it's still a tool; wrap it the way `tools.py` wraps `RecommendationEngine`.

## The single-orchestrator alternative, and why it's usually right for longer than you'd think

The decision record (`PHASE-0-DESIGN.md` §5, decision #7) frames "single ADK orchestrator, plain
function tools" as the choice *for this product*: "one conversational agent... understands the
question, picks tools, and explains what they return" (`guide.py` module docstring, line 3). The
general lesson: a single orchestrating `LlmAgent` with more tools scales further than people
expect before you actually need a second agent. The reasons to split into multiple agents are
specific and checkable, not vibes:

- **Different trust/ownership domains** — a specialist another team owns and deploys.
- **Different model needs per task** — one sub-task genuinely benefits from a different model
  (cheaper/faster for routing, a reasoning-heavy model for one hard step) and the cost of a second
  LLM-driven decision point is worth it.
- **Context window pressure** — one agent's prompt + tool schemas + conversation has grown large
  enough that a focused sub-agent with its own smaller context measurably improves quality.
- **Independent deploy cadence** — a specialist needs to ship on its own schedule, which a tool
  living in your monorepo can't do.

None of these applied to an assistant that explains one chart through eleven tools over one
deterministic engine — which is exactly why the honest answer here was "not yet."

## Checkpoint

- [ ] In your own words, what's the difference in trust model between calling a tool (Chapter 3)
      and calling a remote agent over A2A? Why does `check_reply`'s grounding guard (Chapter 5)
      get harder, not easier, to write correctly once some of your "tool results" are actually
      produced by someone else's LLM?
- [ ] Name one of the four triggers above that, if it became true for AstroLocator's assistant,
      would make you revisit the "no A2A" decision. Sketch (in a sentence or two, no code needed)
      what new agent you'd add and what contract it would need to satisfy.
- [ ] The design doc distinguishes "build the typed contract seam now" from "add no remote agents."
      Point at the actual Python construct in this repo that *is* that seam (hint: it's not a
      file named `contracts.py` — this repo didn't need to go even that far). What's the simplest
      possible seam, and why was even `contracts.py` from the sibling project judged unnecessary
      here?

« [Ch.6](06-a2ui-generative-ui.md) · [Index](README.md) · Next: [Ch.8 — Model-provider abstraction](08-model-provider-abstraction.md) »
