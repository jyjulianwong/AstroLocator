"""One chat turn: history in, a grounded reply plus UI out. Stateless.

The server keeps no conversation. Each request carries the earlier messages (text only);
they seed a fresh in-memory ADK session, the guide answers, and the reply is checked against
the evidence the tools returned (grounding.py). Tool results never come from the client, so
history can't forge facts.
"""

import logging
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import uuid4

from google.adk.agents.run_config import RunConfig
from google.adk.apps import App
from google.adk.events import Event
from google.adk.models.base_llm import BaseLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from astrolocator.agents.astro_guide_agent.agent import AGENT_NAME, build_guide
from astrolocator.agents.astro_guide_agent.context import AgentContext
from astrolocator.agents.astro_guide_agent.grounding import (
    Violation,
    check_reply,
    number_citations,
    strip_citations,
)
from astrolocator.agents.common.delegation import Transport
from astrolocator.common.settings import Settings

logger = logging.getLogger(__name__)

APP_NAME = "astrolocator"
USER = "visitor"
FALLBACK = (
    "I couldn't put together an answer I can fully back with your chart's calculations, so I'd "
    "rather not guess. Try asking in a different way, for example about a specific place or goal."
)


@dataclass(frozen=True)
class HistoryMessage:
    role: Literal["user", "assistant"]
    text: str


@dataclass
class EvidenceItem:
    n: int
    id: str
    label: str
    detail: str


@dataclass
class TurnResult:
    reply: str
    evidence: list[EvidenceItem] = field(default_factory=list)
    a2ui: list[dict[str, Any]] = field(default_factory=list)
    grounded: bool = True
    tool_calls: list[str] = field(default_factory=list)
    llm_calls: int = 0


def _blocking(violations: list[Violation]) -> list[Violation]:
    """What makes a reply unacceptable. A citation id that no tool returned is cosmetic: the
    reply's actual claims (distances, percentages, lines, places, promises) are checked on their
    own, and `number_citations` drops the dangling marker, so it is repaired, not rejected."""
    return [v for v in violations if v.kind != "unknown citation"]


def _final_text(event: Event) -> str:
    if not event.content or not event.content.parts:
        return ""
    return "".join(p.text or "" for p in event.content.parts if not p.thought)


async def run_turn(
    ctx: AgentContext,
    settings: Settings,
    model: str | BaseLlm,
    history: list[HistoryMessage],
    message: str,
    specialists: Transport | None = None,
) -> TurnResult:
    sessions = InMemorySessionService()
    runner = Runner(
        app=App(name=APP_NAME, root_agent=build_guide(ctx, settings, model, specialists)),
        session_service=sessions,
    )
    session_id = f"turn_{uuid4().hex[:8]}"
    session = await sessions.create_session(app_name=APP_NAME, user_id=USER, session_id=session_id)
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
    allowed_context = "\n".join([*(h.text for h in history), message])
    config = RunConfig(max_llm_calls=settings.chat_max_llm_calls)
    llm_calls = 0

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

    reply = await ask(message)
    violations = _blocking(check_reply(reply, ctx.evidence_ledger, ctx.directory, allowed_context))
    for attempt in range(1, settings.chat_max_grounding_retries + 1):
        if not (violations or not reply.strip()):
            break
        logger.info(
            "reply failed grounding",
            extra={
                "data": {
                    "attempt": attempt,
                    "kinds": sorted({v.kind for v in violations}) or ["empty"],
                }
            },
        )
        feedback = (
            "Your last reply was rejected before the person saw it. Problems: "
            + "; ".join(str(v) for v in violations or [Violation("empty", "no reply")])
            + ". Call the tools again if you need the facts, then answer using only what they "
            "return, cite ids exactly as returned, and do not mention this correction."
        )
        reply = await ask(feedback)
        violations = _blocking(
            check_reply(reply, ctx.evidence_ledger, ctx.directory, allowed_context)
        )

    if violations or not reply.strip():
        logger.info(
            "fell back after retries",
            extra={"data": {"kinds": sorted({v.kind for v in violations}) or ["empty"]}},
        )
        return TurnResult(
            reply=FALLBACK,
            grounded=False,
            a2ui=ctx.ui_messages,
            tool_calls=ctx.tool_calls,
            llm_calls=llm_calls,
        )
    text, cited = number_citations(reply, ctx.evidence_ledger)
    return TurnResult(
        reply=text,
        evidence=[
            EvidenceItem(
                n,
                evidence_id,
                ctx.evidence_ledger.evidence[evidence_id].label,
                ctx.evidence_ledger.evidence[evidence_id].detail,
            )
            for n, evidence_id in cited
        ],
        a2ui=ctx.ui_messages,
        tool_calls=ctx.tool_calls,
        llm_calls=llm_calls,
    )
