« [Ch.1](01-why-a-harness.md) · [Index](README.md) · Next: [Ch.3 — Tools and function calling](03-tools-and-function-calling.md) »

# Chapter 2 — ADK core concepts: Agent, Runner, Session, Events

## The concepts, defined once

ADK (`google.adk`) separates five concerns that a hand-rolled "while True: call the model" loop
usually tangles together:

| Concept | What it is | Analogy if you've used OpenAI/Anthropic SDKs directly |
|---|---|---|
| `LlmAgent` | A model + instructions + tools + generation config. The *definition* of an agent. | Your `system_prompt` + `tools=[...]` + model name, bundled as one object |
| `App` | A named root agent, ready to run. | Not much of an analogue — ADK's unit of "what am I running" |
| `Runner` | Drives one turn: sends messages, executes tool calls the model asks for, feeds results back, repeats until the model is done or a cap is hit. | The manual `while response.stop_reason == "tool_use": ...` loop you'd otherwise write |
| `SessionService` / `Session` | Holds the event history for one conversation, identified by `(app_name, user_id, session_id)`. | Your own list of `messages` dicts — except ADK makes it an addressable, appendable object instead of a parameter you thread through |
| `Event` | One thing that happened: a message, a tool call, a tool result. The session is a list of these. | One entry in `messages=[...]`, but typed and richer (carries function calls/responses, not just text) |

This repo uses all five, every one in exactly one file, which makes it a clean place to see what
each is for.

## Walking the loop: `run_turn`

Open `src/astrolocator/agents/astro_guide_agent/chat.py`. The whole lifecycle for one HTTP request is here:

```python
# src/astrolocator/agents/astro_guide_agent/chat.py, lines 74-80
sessions = InMemorySessionService()
runner = Runner(
    app=App(name=APP_NAME, root_agent=build_guide(ctx, settings, model)),
    session_service=sessions,
)
session_id = f"turn_{uuid4().hex[:8]}"
session = await sessions.create_session(app_name=APP_NAME, user_id=USER, session_id=session_id)
```

Four lines, four of the five concepts. `build_guide(...)` (Chapter 3) returns the `LlmAgent`. It's
wrapped in an `App` and handed to a `Runner` backed by a brand-new `InMemorySessionService`. Notice
what's *not* here: no persistence, no Redis, no database row for "session 47". A new session is
created **per HTTP request** and thrown away when the request finishes. That's a design decision,
not an ADK limitation — Chapter 4 explains why statelessness is correct here, and Chapter 10
explains why it's also what makes two independent Lambdas viable.

### Seeding history as events

The client sends prior turns as plain text (never tool results — see Chapter 4 for why that
matters for trust). `chat.py` replays them into the fresh session as `Event`s before asking
anything new:

```python
# src/astrolocator/agents/astro_guide_agent/chat.py, lines 81-91
for item in history[-settings.chat_max_history_messages :]:
    await sessions.append_event(
        session,
        Event(
            author="user" if item.role == "user" else AGENT_NAME,
            content=types.Content(
                role="user" if item.role == "user" else "model",
                parts=[types.Part(text=strip_citations(item.text))],
            ),
        ),
    )
```

This is the generic shape of "resume a conversation without a database": the session object is
ephemeral, but you can rebuild its event log from whatever you *do* persist (here: nothing
server-side — the browser's `localStorage` is the only place history lives, per
`ARCHITECTURE.md`'s "no database" rule). `strip_citations` (Chapter 5) scrubs display-only markers
like `[3]` out of the replayed assistant turns, because those markers aren't something the model
should see or imitate.

### Running the loop and reading events back

```python
# src/astrolocator/agents/astro_guide_agent/chat.py, lines 96-111
async def ask(text: str) -> str:
    nonlocal llm_calls
    reply = ""
    async for event in runner.run_async(
        user_id=USER,
        session_id=session_id,
        new_message=types.Content(role="user", parts=[types.Part(text=text)]),
        run_config=config,
    ):
        if event.author == AGENT_NAME:
            if event.get_function_calls():
                llm_calls += 1
            elif event.is_final_response():
                llm_calls += 1
                reply = _final_text(event) or reply
    return reply
```

`runner.run_async(...)` *is* the tool loop. Internally ADK: sends the message and tool schemas to
the model → gets back either a final answer or one/more function calls → if function calls, it
invokes the actual Python functions you registered as tools and feeds the results back to the
model as another message → repeats. You see this as a stream of `Event`s. The code above only
cares about two kinds of event from its own agent: one that carries function calls (count it as a
call, keep looping) and one that's the final response (grab the text). This is exactly the loop
you'd write by hand against a raw API — ADK just hands you the already-executed result as an
event stream instead of making you write the dispatch-to-Python-function step yourself.

`_final_text` (lines 61-64) is worth noting: it filters out `p.thought` parts. Some models can
emit chain-of-thought-like "thinking" content as part of a response; this code explicitly only
joins the *non*-thought parts into the text that reaches the user — another small place where the
harness is doing cleanup the raw API wouldn't do for you.

### Bounding the loop

```python
# src/astrolocator/agents/astro_guide_agent/chat.py, line 93
config = RunConfig(max_llm_calls=settings.chat_max_llm_calls)
```

`chat_max_llm_calls` defaults to 8 (`src/astrolocator/common/settings.py` line 35). This is a
*hard cap* on how many model round-trips one turn can make — necessary because (a) API Gateway's
HTTP API has a 30-second integration timeout (`docs/PHASE-0-DESIGN.md` §0 point 1, and
`chat_timeout_seconds: float = 24.0` in `settings.py`), and (b) every round-trip costs money against
a key *you* hold on a public page (`docs/PHASE-0-DESIGN.md` risk R6). An unbounded agent loop is a
cost and latency bug waiting to ship. This is the first of several "bound everything" patterns —
Chapter 10/11 generalize it.

## `AGENT_NAME` as an identity, not just a string

`guide.py` defines `AGENT_NAME = "astro_guide"` and `chat.py` filters events by
`event.author == AGENT_NAME`. In a single-agent system this looks redundant (who else would author
events?), but it's the exact mechanism that matters the moment you have *more than one* agent in a
session (sub-agents, or A2A-delegated remote agents, Chapter 7): events are authored by name, and
your code decides which authors' events it cares about. Learning to read this line now means
multi-agent event-stream code won't be a new mental model later, just more branches on the same
`if event.author == ...`.

## Checkpoint

- [ ] In your own words: what's the difference between `App`, `Runner`, and `Session`? Which one
      would you expect to be expensive to create per-request, and is that the one recreated every
      turn here?
- [ ] Why is a brand new `InMemorySessionService` created inside `run_turn` instead of once at
      import time and reused across requests?
- [ ] `runner.run_async` is called **twice** in one turn in the retry path (look at lines 113-124).
      What triggers the second call, and what message does it send? (Don't worry about the full
      answer — Chapter 5 covers the grounding guard that triggers this — just locate the code.)

« [Ch.1](01-why-a-harness.md) · [Index](README.md) · Next: [Ch.3 — Tools and function calling](03-tools-and-function-calling.md) »
