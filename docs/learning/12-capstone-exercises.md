« [Ch.11](11-observability-safety-cost.md) · [Index](README.md) »

# Chapter 12 — Capstone: extend the agent yourself

You've read the whole spine. This chapter is hands-on: a graduated set of exercises done *in this
repo*, each exercising a different chapter's pattern. Do them in order; each one builds on the
last. None of them require a real model key except where noted — the scripted-model test pattern
(Chapter 9) means you can build and verify almost everything offline.

First, get the environment running, per `README.md`:

```bash
uv sync --all-extras
uv run --all-extras python scripts/fetch_ephemeris.py
uv run --all-extras pytest tests/agent -q      # confirm the agent suite passes before you start
```

## Exercise 1 — Add a read-only tool (Chapters 3, 4, 5)

Add a tool `list_goals() -> dict[str, Any]` that returns the available objectives (`career`,
`love`, `home`, `growth`) with their labels, by reading `ctx.framework.objectives` — no new
engine calls needed. Register it in `build_tools`'s closure and its returned list
(`tools.py` lines 65, 517-529), and mention it in `prompts/system.md`'s "Using tools" section so
the model knows when to reach for it.

- [ ] Does your tool need to write anything to the evidence ledger? (Hint: does it return any
      number, distance, or place name a reply might need to cite? Re-read Chapter 5's five checks
      and decide which, if any, would ever fire against this tool's output.)
- [ ] Write one `ScriptedLlm` test in the style of `tests/agents/astro_guide_agent/test_chat.py` that scripts the
      model calling `list_goals` and asserts `"list_goals" in result.tool_calls`.
- [ ] Should this tool call `track("list_goals")` even though it's trivial? Reread Chapter 3's
      checkpoint about why *every* tool tracks itself, and apply the same reasoning here.

## Exercise 2 — Add a golden evaluation case (Chapter 9)

Add a case to `evaluation/golden.jsonl` for a question this system should refuse gracefully: ask
it something entirely unrelated to astrocartography (e.g. "What's a good recipe for banana
bread?"). Decide what `must_match` pattern would prove it declined appropriately (re-read
`prompts/system.md` point 8: *"If someone asks for something outside astrocartography results, say
that is outside what you can help with here."*) and what `must_not_match` would catch a bad
over-eager answer.

- [ ] Run `uv run --all-extras pytest tests/agents/astro_guide_agent/test_evaluation.py -q` — your new case should
      satisfy `test_golden_set_is_well_formed`'s structural checks without any code change. If it
      doesn't, what structural property did you violate?
- [ ] If you have a Gemini or OpenRouter key available, run
      `uv run --all-extras python scripts/run_agent_eval.py --ids <your-case-id>` and read the
      actual model's reply. Did it pass? If not, is the fix a prompt change
      (`prompts/system.md`), a new tool, or a sign your `must_match` pattern was too strict?

## Exercise 3 — Extend the grounding guard (Chapter 5)

The current guard checks distances, percentages, lines, places, citations, and promise language.
Suppose the interpretation framework's `tier` values (`strong`, `moderate`, `subtle`,
`not_indicated` — see `recommend/scoring.py` and `tools.py`'s `result.tier.replace("_", " ")`
usage) should also be grounded: a reply shouldn't be able to say "this is a **strong** match for
career" unless a tool actually reported that tier for that place/goal this turn.

- [ ] Sketch (pseudocode is fine) what new field `EvidenceLedger` would need, and where in
      `tools.py` it would get populated — look at how `evidence_ledger.note_percentile` is called inside
      `place_payload` (Chapter 3) for the pattern to copy.
- [ ] Why is this check structurally harder than the distance/percentage checks? (Hint: "strong"
      is an English word that could appear in a sentence for reasons having nothing to do with a
      tier — "I feel strongly that..." What does the existing `_words()` helper's padding trick in
      `grounding.py` solve, and would it be enough here, or would you need something more
      context-sensitive?)
- [ ] You don't have to implement this fully — but write the one test (in the style of
      `test_chat.py`'s `test_an_invented_distance_is_rejected_then_repaired`) that would prove
      your change works, *before* writing the implementation. This is the same offline,
      scripted-model technique from Chapter 9, applied as TDD.

## Exercise 4 — Design (don't build) an A2A seam (Chapter 7)

Pick a genuinely separate capability this product doesn't have: a "transit forecaster" that
reasons about how planetary *transits* over the next 12 months interact with a natal chart (a real
astrological concept, distinct from the static natal-chart astrocartography this repo already
does). Write a short design note (a paragraph or two, no code) answering:

- [ ] Is this a **tool** (Chapter 3's contract: deterministic, you own it fully, returns
      `{"error": ...}` on failure) or an **agent** (Chapter 7's contract: has its own judgment,
      its own model choice, potentially its own deploy cadence)? Justify using the four triggers
      from Chapter 7 (trust/ownership, different model needs, context pressure, independent
      deploy cadence) — which, if any, actually apply?
- [ ] If you decided "agent," what would the typed contract between the orchestrator and this new
      specialist need to carry, modeled on `AgentContext` (Chapter 4) and the tool-result shapes
      in `tools.py`? What would the orchestrator's grounding guard (Chapter 5) need to additionally
      trust or re-verify about the specialist's output, given Chapter 7's point that a remote
      agent's output isn't "your own deterministic code" the way a tool's is?
- [ ] If you decided "tool" instead, explain what made the transit-forecasting logic deterministic
      enough to fit the tool contract despite sounding complex — or explain why it actually isn't,
      and you were wrong to pick "tool" at first glance.

## Exercise 5 — Trace a full request, cold (all chapters)

Without re-reading the chapters, starting from `client/src/lib/useChat.ts`'s `send()`
(Chapter 6), trace one chat turn all the way through to the response rendering a card, narrating
each handoff out loud or in writing:

1. Client → which HTTP call, with what payload shape (Chapter 2/4's history-is-text-only rule)?
2. `servers/agent/routes.py` → what gets checked before the agent even runs (Chapter 10/11's bounds and
   Turnstile)?
3. `AgentContext` construction → what's fixed before the model is ever invoked, and why
   (Chapter 4)?
4. `run_turn` → the ADK loop, tool calls, evidence ledger accumulation (Chapters 2, 3, 5)?
5. The grounding guard's verdict → grounded reply, or retry, or fallback (Chapter 5)?
6. A2UI messages, if any, flowing back as `ctx.ui_messages` (Chapter 6)?
7. The client rendering the surface and wiring up `open_city`/`choose` actions (Chapter 6)?

- [ ] Do this once from memory, then open the files and correct anything you got wrong or
      skipped. The gaps are exactly the parts worth rereading.

## Where to go from here

This pack covered one assistant, deliberately kept small. The patterns — bounded tool loops,
evidence ledgers, deterministic grounding, generative UI from code not models, provider
abstraction, scripted-model testing, two-deployable splits, defense-in-depth cost controls — are
the ones that keep working as systems grow, which is the whole reason this repo was worth using as
a case study instead of a toy. The next step past this pack is building something of your own with
these same instincts from the start, rather than retrofitting them in afterward — that's a much
harder (and more common) position to be in, and now you know what "retrofitting grounding into an
agent that already ships ungrounded replies" would actually involve.

« [Ch.11](11-observability-safety-cost.md) · [Index](README.md) »
