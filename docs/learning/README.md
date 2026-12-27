# Agentic Engineering with AstroLocator — a working-example learning pack

This is a personal, chaptered course that uses **this repo** as the case study for upskilling on
Google ADK, A2A, A2UI, and the general engineering patterns that separate "I can call an LLM API"
from "I can build and scale an agentic system." It is not documentation of AstroLocator for other
readers — it's annotated, and it assumes you're sitting in this checkout with the ability to open
every file it points at. (Local-only: `docs/learning/` is git-ignored, see `.gitignore`.)

**Who this is for:** a proficient Python developer, comfortable with FastAPI/async/testing,
who understands LLMs (prompts, tokens, tool/function calling conceptually) but has not built a
*harness* — the code around the model that gives it tools, state, guardrails, a UI protocol, and a
deployment story. Every chapter leans on that Python fluency and spends its words on the
harness-engineering ideas that are new.

**How to use it:** read a chapter, open the files it cites at the exact lines given, then do the
checkpoint before moving on. Chapters build on each other in order — 1 through 6 are the spine,
7 through 12 are the "now make it a real system" half. Tick boxes as you go; nothing checks them
for you, this is just so you can see where you left off.

---

## Progress

### Part 1 — The agent itself (ADK fundamentals)

- [ ] **Ch.1** [Why a harness, not just an API call](01-why-a-harness.md)
- [ ] **Ch.2** [ADK core concepts: Agent, Runner, Session, Events](02-adk-core-concepts.md)
- [ ] **Ch.3** [Tools and function calling](03-tools-and-function-calling.md)
- [ ] **Ch.4** [Context and state management](04-context-and-state.md)

### Part 2 — Making it trustworthy

- [ ] **Ch.5** [Grounding and hallucination control](05-grounding-and-hallucination-control.md)
- [ ] **Ch.6** [A2UI: generative UI without letting the model touch pixels or numbers](06-a2ui-generative-ui.md)

### Part 3 — Multi-agent, portability, and verification

- [ ] **Ch.7** [A2A and multi-agent systems (the road not yet taken)](07-a2a-and-multi-agent.md)
- [ ] **Ch.8** [Model-provider abstraction](08-model-provider-abstraction.md)
- [ ] **Ch.9** [Testing agentic systems](09-testing-agentic-systems.md)

### Part 4 — Running it for real

- [ ] **Ch.10** [Deployment and scaling patterns](10-deployment-and-scaling.md)
- [ ] **Ch.11** [Observability, safety, and cost control](11-observability-safety-cost.md)
- [ ] **Ch.12** [Capstone: extend the agent yourself](12-capstone-exercises.md)

---

## The one-paragraph map

AstroLocator's assistant (`src/astrolocator/agents/astro_guide_agent/`) is **one ADK `LlmAgent`** ("the guide") with
eleven **tools** that wrap a deterministic recommendation engine. Every fact a tool returns is
recorded in an **evidence ledger**; a **grounding guard** deterministically rejects any reply that
states a number, line, or place the evidence ledger doesn't contain. Interactive cards in the chat are an
**A2UI** surface built by server code from tool results, never authored by the model. The agent
never sees birth data, never calculates anything, and runs **statelessly** — one fresh in-memory
ADK session per HTTP request — behind a FastAPI route that is itself one of two AWS Lambdas. A2A
(agent-to-agent, for calling *other* agents) was deliberately **not** used, which is as instructive
as if it had been — see Chapter 7.

If you remember nothing else: **the model only interprets; code calculates, renders, and verifies.**
Every chapter is some facet of enforcing that split at scale.

## Where things live (cheat sheet)

| Concern | File |
|---|---|
| One chat turn, retry-then-fallback loop | `src/astrolocator/agents/astro_guide_agent/chat.py` |
| The agent definition (model, prompt, tools) | `src/astrolocator/agents/astro_guide_agent/agent.py` |
| System prompt | `src/astrolocator/agents/astro_guide_agent/prompts/system.md` |
| Tools (the only thing the model can call) | `src/astrolocator/agents/astro_guide_agent/tools.py` |
| Per-turn state the tools close over | `src/astrolocator/agents/astro_guide_agent/context.py` |
| Evidence ledger | `src/astrolocator/agents/astro_guide_agent/evidence_ledger.py` |
| Deterministic grounding guard | `src/astrolocator/agents/astro_guide_agent/grounding.py` |
| A2UI card builders | `src/astrolocator/agents/astro_guide_agent/a2ui_messages.py` |
| Provider/model selection (Gemini / OpenRouter) | `src/astrolocator/agents/common/providers.py` |
| Golden evaluation harness | `src/astrolocator/agents/astro_guide_agent/evaluation.py`, `scripts/run_agent_eval.py`, `evaluation/golden.jsonl` |
| HTTP route, limits, Turnstile | `src/astrolocator/servers/agent/routes.py` |
| FastAPI app for the agent Lambda | `src/astrolocator/servers/agent/app.py` |
| Scripted-model test fakes | `tests/agents/fakes.py`, `tests/agents/conftest.py` |
| Offline behaviour tests | `tests/agents/astro_guide_agent/test_chat.py`, `tests/agents/astro_guide_agent/test_tools.py` |
| Agent Lambda container | `docker/agent-lambda.Dockerfile` |
| Agent Lambda + API Gateway infra | `terraform/main.tf` (search `aws_lambda_function" "agent"` and `route_key.*chat`) |
| Client: A2UI rendering, chat state | `client/src/lib/useChat.ts` |
| Design rationale and rejected alternatives | `docs/PHASE-0-DESIGN.md` |
| What exists today, with diagrams | `ARCHITECTURE.md` |
