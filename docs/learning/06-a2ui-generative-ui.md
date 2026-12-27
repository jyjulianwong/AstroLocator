« [Ch.5](05-grounding-and-hallucination-control.md) · [Index](README.md) · Next: [Ch.7 — A2A and multi-agent systems](07-a2a-and-multi-agent.md) »

# Chapter 6 — A2UI: generative UI without letting the model touch pixels or numbers

## The gap this chapter closes

Once an agent can do more than chat — show a list, a comparison, a clickable choice — you need a
way for the model to cause structured UI to appear without (a) the model hand-writing HTML/JSX
(unsafe, unreliable, and a second place numbers could be wrong) or (b) you hard-coding "if the
user asks for recommendations, always show card X" (inflexible — the model should decide *when*
a card is warranted). **A2UI** (Agent-to-UI) is a protocol for exactly this middle ground: the
model triggers a *known, fixed vocabulary* of UI components, your server fills in the data, and a
generic client-side renderer draws it. This repo's A2UI implementation is small enough to read in
full (`src/astrolocator/agents/astro_guide_agent/a2ui_messages.py`, 100 lines) and pairs with a real open-source
client renderer (`@a2ui/web_core`) on the frontend — a genuine instance of this emerging protocol,
not a toy.

## The protocol shape: surfaces, components, actions

A2UI messages are a stream of small JSON ops, not a single blob of UI:

```python
# src/astrolocator/agents/astro_guide_agent/a2ui_messages.py, lines 18-26
def _surface(components: list[dict[str, Any]]) -> list[Message]:
    surface_id = f"surface_{uuid4().hex[:8]}"
    return [
        {"version": VERSION, "createSurface": {"surfaceId": surface_id, "catalogId": CATALOG_ID}},
        {
            "version": VERSION,
            "updateComponents": {"surfaceId": surface_id, "components": components},
        },
    ]
```

Every card is `createSurface` (give this UI region an id and a catalog it's allowed to use) + an
`updateComponents` (the actual component tree). `CATALOG_ID` points at A2UI's **basic catalog** —
a fixed, versioned set of allowed component types (`Column`, `Row`, `Text`, `Button`). The model
never gets to invent a new component kind; it's constrained to what the catalog defines, the same
way tool calling constrains the model to functions you registered (Chapter 3). This is the UI
equivalent of an allowlist.

Look at how a recommendation card is actually assembled:

```python
# src/astrolocator/agents/astro_guide_agent/a2ui_messages.py, lines 56-67 (inside recommendations())
for i, row in enumerate(rows):
    context = {k: row[k] for k in ("city_id", "lat", "lon", "name") if k in row}
    components += [
        {"id": f"row_{i}", "component": "Column", "children": [f"row_{i}_text", f"row_{i}_open"]},
        _text(f"row_{i}_text", f"**{row['headline']}**  \n{row['detail']}"),
        *_button(f"row_{i}_open", f"row_{i}_label", "open_city", context),
        _text(f"row_{i}_label", row["open_label"]),
    ]
```

A `Button`'s payload is `{"action": {"event": {"name": "open_city", "context": {...}}}}` — when
clicked, the client doesn't run arbitrary code; it emits a named event with a context dict, and
*the client* decides what `open_city` means (Chapter 6's second half, below). This is the same
shape as a tool call, just inverted: the server declares "clicking this fires event X with
context Y," and the client's event handler is effectively the client's own small tool dispatcher.

## Who builds the data: never the model

This is the rule stated three times in this repo (module docstring of `a2ui_messages.py`, the
`ARCHITECTURE.md` hard-rules table, and `tools.py`'s `show_recommendations`/`show_comparison`):

```python
# src/astrolocator/agents/astro_guide_agent/a2ui_messages.py, lines 1-7
"""A2UI v1.0 surfaces the chat embeds, built from tool results by code.

The model decides *that* a card should appear and for which places or goal; it never
writes UI, and never supplies the numbers on the card: they come from the deterministic
engine. Clicks come back as standard A2UI actions (`open_city`, `open_compare`, `choose`),
which the client turns into panel navigation or the next message.
"""
```

Trace it: `show_recommendations(goal, limit)` in `tools.py` (lines 448-482) is a tool the model
calls with only a goal name and a limit — two small, auditable arguments. The function body then
calls `ctx.engine.best_fit(...)` (the same deterministic engine every other tool uses), builds
`rows` from *that* data, and only then calls `a2ui_messages.recommendations(title, rows)`. The
model supplies the *intent* ("show recommendations for career"); your code supplies every number,
every place name, every label. If the model hallucinated a city name, it literally has no channel
to put that hallucination into the card — the card's data path never touches model-generated text
except the tool's two arguments, which the evidence ledger/guard machinery (Chapter 5) isn't even needed
for here, because there's no free-text surface in these particular tool calls for a lie to hide
in. **Grounding by construction, not by after-the-fact checking** — the strongest form of defense,
when you can get it to apply.

## The client half: a generic renderer, a small action dispatcher

The server doesn't know what `open_city` ends up doing in the UI — that's the client's job, and
it's a small, explicit mapping:

```typescript
// client/src/lib/useChat.ts, lines 38-62
const onAction = useCallback(
  (action: ActionLike) => {
    const context = action.context ?? {};
    const text = (key: string) => (context[key] === undefined ? "" : String(context[key]));
    if (action.name === "open_city") {
      navigate(text("city_id") ? `/city/${text("city_id")}` : `/place?lat=...&lon=...`);
      setMobileView("chart");
    } else if (action.name === "open_compare") {
      ...
    } else if (action.name === "choose" && text("option")) {
      void sendRef.current(text("option"));
    }
  },
  [navigate, setMobileView],
);
```

Three event names, three behaviors: `open_city`/`open_compare` navigate the deterministic chart
panel (no new API call — A2UI just drives routing to UI that already works without the model at
all, per `ARCHITECTURE.md`'s "panels are deterministic and fully usable without the LLM");
`choose` (from `offer_choices` in `tools.py`, Chapter 3) sends the user's pick back as the next
chat message, turning a click into ordinary conversational input. This is a key generative-UI
pattern: **UI actions resolve to either (a) pure client-side navigation of data you already have,
or (b) a normal next turn in the existing conversation protocol** — never a bespoke new backend
endpoint per button.

The actual rendering is handed off entirely to the library:

```typescript
// client/src/lib/useChat.ts, lines 66-80
const proc = new MessageProcessor([basicCatalog], async (action) => {
  onActionRef.current(action as ActionLike);
});
...
processor.current?.processMessages(response.a2ui as never);
```

`MessageProcessor` from `@a2ui/web_core` consumes the exact same `createSurface`/`updateComponents`
stream the Python side emits, and turns it into a `SurfaceModel` the React tree renders via
`basicCatalog`'s component implementations. Your application code never writes a `<RecommendationCard>`
component by hand — you only ever emit catalog-conformant JSON and handle the catalog's generic
action events. That's the entire point of a standardized protocol over a bespoke "my chat app's
card format": the renderer, the catalog, and the wire format are reusable across any agent that
speaks A2UI, not just this one.

## Why this is the generalizable pattern, not a one-off

If you've only ever seen "the LLM returns Markdown and maybe some custom JSON my frontend
special-cases," A2UI is worth sitting with because it generalizes three things that custom JSON
usually doesn't:

- **A fixed component catalog** means a new agent, or a new tool, can emit UI without the
  frontend needing a new case for it — only a new *catalog version* needs frontend work, and
  catalogs are meant to be shared/standardized, not one per app.
- **Actions as named events with context**, not callbacks, means the UI layer and the agent layer
  never need to share code or types — they share a wire protocol, the same separation you already
  rely on for tool calling.
- **Surfaces, not pages**, means multiple cards can coexist in a transcript (each gets its own
  `surfaceId`), independently updatable — useful the moment an agent needs to, say, update a
  progress indicator in place rather than always appending a new card.

## Checkpoint

- [ ] `offer_choices` (`tools.py` lines 508-515) caps options at 5 and requires at least 2. Is
      that validation about the A2UI protocol's limits, or a product/UX decision? Where would you
      look to find out if A2UI's basic catalog has its own component-count limits?
- [ ] If you wanted to add a new card type (say, a small bar chart of percentile scores), what
      would have to change in `a2ui_messages.py`, in the `basicCatalog`/catalog version, and in
      `tools.py`? Which of those three could you *not* avoid changing no matter how you designed
      the new tool?
- [ ] The `choose` action re-sends the picked option as a normal chat message rather than, say,
      an API field the model could inspect directly. What does this buy in terms of keeping the
      event-handling code (`useChat.ts`) small, and what's the cost (hint: think about what
      `check_reply`'s `allowed_context` has to account for as a result — reread Chapter 5 if
      needed)?

« [Ch.5](05-grounding-and-hallucination-control.md) · [Index](README.md) · Next: [Ch.7 — A2A and multi-agent systems](07-a2a-and-multi-agent.md) »
