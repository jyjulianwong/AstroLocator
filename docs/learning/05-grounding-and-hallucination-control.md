« [Ch.4](04-context-and-state.md) · [Index](README.md) · Next: [Ch.6 — A2UI generative UI](06-a2ui-generative-ui.md) »

# Chapter 5 — Grounding and hallucination control

## The gap this chapter closes

Prompt engineering ("never make up numbers") reduces hallucination; it does not prevent it. This
is the single most important lesson for moving from "I built a chatbot" to "I built something I'd
let the public hit with my API key": **you need a deterministic, code-level check that runs on
every model output before a user sees it**, because no amount of prompting makes an LLM's output
verifiably correct. This repo implements that check twice over — an evidence ledger that records
ground truth, and a grounding guard that checks replies against it — and the system prompt itself
says so:

```markdown
# src/astrolocator/agents/astro_guide_agent/prompts/system.md, line 3 (point 3)
3. Never invent a planetary line, a distance, a percentage, a ranking or a place. If a tool did
   not return it, you do not say it.
```

That's the prompt layer. It is necessary but, as the module docstring of `grounding.py` says
outright, not sufficient:

```python
# src/astrolocator/agents/astro_guide_agent/grounding.py, lines 1-5
"""Deterministic checks that a reply says nothing the calculation didn't produce.

Prompts alone don't stop a model inventing a distance or a city, so every reply is checked
against the turn's evidence ledger before it reaches the user...
```

## Part 1: the evidence ledger — recording what's actually true this turn

```python
# src/astrolocator/agents/astro_guide_agent/evidence_ledger.py
@dataclass
class EvidenceLedger:
    evidence: dict[str, Evidence] = field(default_factory=dict)
    distances_km: list[float] = field(default_factory=list)
    percentiles: set[int] = field(default_factory=set)
    lines: set[tuple[Body, Angle]] = field(default_factory=set)
    places: set[str] = field(default_factory=set)
```

Every category of fact the model might state in prose gets its own bucket: distances, percentiles,
which planet/angle lines were discussed, which place names were returned. Tools populate this —
**never the model** — as a side effect of computing their normal return value (see `evidence_for`
in `tools.py`, Chapter 3). Each fact that gets an id also gets a short human-readable `Evidence`
record (`id`, `label`, `detail`), which is what later becomes the numbered citation list the UI
shows (`EvidenceItem` in `chat.py`, `EvidenceOut` in `servers/agent/routes.py`).

This is the generalizable idea: **an evidence ledger is a write-once, per-turn fact store that
only your own code can write to.** It's the same shape as an audit log, just scoped to a single
request and checked synchronously instead of reviewed later.

## Part 2: the grounding guard — checking the reply against the evidence ledger

`check_reply` (`grounding.py` lines 68-129) runs five independent, regex-based checks over the
model's raw reply text:

1. **Citations** — every `[ev:...]` marker must name an id actually in `evidence_ledger.evidence`.
2. **Distances** — every `"97 km"`-shaped number must be within 1% (or 1km, whichever is larger)
   of a distance a tool returned *this turn*, or one already present in `allowed_context`.
3. **Percentages** — same idea, matched against `evidence_ledger.percentiles` within ±1.
4. **Planetary lines** — any `"Saturn midheaven"`-shaped phrase must correspond to a
   `(Body, Angle)` pair in `evidence_ledger.lines`.
5. **Place names** — any reference-city name mentioned must be one a tool returned this turn
   (`evidence_ledger.places`), or already present in the conversation.
6. **Promises** — a fixed pattern of guarantee/certainty/probability language is rejected outright,
   regardless of the evidence ledger, because no amount of grounding makes "this guarantees career success"
   an honest thing for this product to say (`_PROMISE` regex, lines 43-47).

```python
# src/astrolocator/agents/astro_guide_agent/grounding.py, lines 84-91
stripped = _CITATION.sub("", reply)
context_km = _numbers(_KM, allowed_context)
for km in _numbers(_KM, stripped):
    known = evidence_ledger.distances_km + context_km
    if not any(abs(km - d) <= max(1.0, 0.01 * d) for d in known):
        violations.append(
            Violation("unsupported distance", f"{km:g} km matches no tool result")
        )
```

Notice this is **text pattern matching against structured ground truth**, not a second LLM call
asking "does this look right?" — that distinction matters. An LLM-as-judge check is still a model
guessing; it inherits the same failure mode it's supposed to catch (a confidently wrong judge is
just as bad as a confidently wrong generator), and it costs another round trip. A regex-plus-set
check against data your own code produced is deterministic, free, and fast enough to run on every
single reply with no sampling or rate-limiting concerns. **Prefer code-level verification over an
LLM judge whenever the thing you're checking is actually structured data; reserve LLM-as-judge for
qualities (tone, relevance) that genuinely have no deterministic test.** (Chapter 9 revisits this
distinction for evaluation, where `evaluation.py`'s `judge()` function does both: it reuses this
same deterministic `grounded` flag *and* does pattern-matching on top, with no LLM judge at all.)

### Why `allowed_context` exists — grounding without being absurd

A pure "nothing not from a tool this turn" rule breaks ordinary conversation: if the user says
"what about London?" and the model replies "you asked about London, but I haven't looked at it in
this turn," that's a perfectly honest reply that *mentions* London without any tool having
returned it. `allowed_context` (the concatenation of history + the current message,
`chat.py` line 92) is threaded into `check_reply` precisely so facts **the user themselves
supplied** aren't treated as hallucinations:

```python
# tests/agents/astro_guide_agent/test_chat.py, lines 85-92
async def test_a_name_from_the_conversation_may_be_repeated(...):
    model = llm("You asked about London, but I haven't looked at it in this turn.")
    history = [HistoryMessage("user", "What about London?")]
    result = await run_turn(ctx, SETTINGS, model, history, "and?")
    assert result.grounded
```

This is a subtlety worth internalizing: a grounding guard that's *too* strict just makes the
assistant evasive or broken in ordinary cases, which erodes trust in a different way than
hallucination does. Good grounding design draws the line at "the model may repeat what it was
told, by a tool or by the user — it may not introduce anything new."

## Part 3: retry-then-fallback — what happens when the guard fails

Back in `chat.py`:

```python
# src/astrolocator/agents/astro_guide_agent/chat.py, lines 113-133
reply = await ask(message)
violations = check_reply(reply, ctx.evidence_ledger, ctx.directory, allowed_context)
if violations or not reply.strip():
    feedback = (
        "Your last reply was rejected before the person saw it. Problems: "
        + "; ".join(str(v) for v in violations or [Violation("empty", "no reply")])
        + ". Call the tools again if you need the facts, then answer using only what they "
        "return, cite ids exactly as returned, and do not mention this correction."
    )
    reply = await ask(feedback)
    violations = check_reply(reply, ctx.evidence_ledger, ctx.directory, allowed_context)

if violations or not reply.strip():
    return TurnResult(reply=FALLBACK, grounded=False, ...)
```

This is **one automatic self-correction attempt**, with the violation list fed straight back to
the model as a correction prompt — not a generic "try again," but the specific reasons, so the
model has something actionable (`tests/agents/astro_guide_agent/test_chat.py` confirms the correction message, not
the raw violation text, is what the model sees: `"3 km" not in result.reply`, but the model's
*next* input did contain the word `"rejected"`). If the second attempt also fails, the system
falls back to a fixed, honest, zero-risk message (`FALLBACK`, `chat.py` line 31) rather than ever
letting a failed-guard reply reach the user. **A fallback that admits uncertainty is always safer
than a "best effort" reply that might be wrong** — this is the harness-level equivalent of "fail
closed, not open."

The cost model matters here: this retry can double your per-turn LLM calls in the worst case,
which is exactly the kind of thing `chat_max_llm_calls` (Chapter 2) has to budget for — a bounded
loop and a retry-then-fallback guard are two halves of the same cost/safety design, not
independent decisions.

## A2UI and the guard: UI never needs grounding

Note what the guard does *not* check: A2UI surfaces (`ctx.ui_messages`, Chapter 6) pass straight
through, unchecked, because they were never produced by the model's text in the first place — they
were built by `tools.py` code from the engine's own data, the same way every other tool result
was. The guard only has to police the one channel that's genuinely model-authored: the reply
string. This is why Chapter 6's "the model never writes UI or numbers" rule isn't just a nice
property — it's what keeps the surface area the grounding guard has to defend small enough to be
tractable with regexes.

## Checkpoint

- [ ] `number_citations` (lines 132-145) runs *after* grounding passes. Why does citation
      renumbering have to happen after the guard, not before or instead of it?
- [ ] Write a reply (in your head, or actually try it against `check_reply` in a REPL) that would
      pass the citation check and the distance check but still get rejected. Which check catches
      it, and why does having five independent checks (rather than one big one) matter for
      debuggability?
- [ ] The guard treats "promise" language (`_PROMISE` regex) as an unconditional violation with no
      `allowed_context` exception. Why shouldn't a user be able to unlock promise-language replies
      just by typing "guarantee" themselves first?
- [ ] Suppose you wanted to add a check for "the reply didn't contradict an earlier assistant
      turn." Would that fit naturally into `check_reply`'s regex-against-evidence ledger model, or does it
      need a different mechanism? What does that tell you about the limits of this pattern?

« [Ch.4](04-context-and-state.md) · [Index](README.md) · Next: [Ch.6 — A2UI generative UI](06-a2ui-generative-ui.md) »
