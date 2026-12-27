"""POST /agent/v1/chat: one grounded assistant turn. Stateless; birth details arrive per request
(as everywhere) and the model never sees them: it only calls tools that return results."""

import asyncio
import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from google.adk.models.base_llm import BaseLlm
from pydantic import BaseModel, Field

from astrolocator.agents.astro_guide_agent.chat import HistoryMessage, run_turn
from astrolocator.agents.astro_guide_agent.context import AgentContext
from astrolocator.agents.common import providers
from astrolocator.agents.common.delegation import Transport, build_transport
from astrolocator.common.settings import Settings, get_settings
from astrolocator.servers.agent import turnstile
from astrolocator.servers.common.errors import chart_for, fail
from astrolocator.servers.common.schemas import BirthRequest
from astrolocator.servers.common.services import Services, get_services

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/agent/v1")


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=4000)


class ChatRequest(BirthRequest):
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=60)
    turnstile_token: str | None = None


class EvidenceOut(BaseModel):
    n: int
    id: str
    label: str
    detail: str


class DownloadOut(BaseModel):
    include_birth_details: bool


class ChatResponse(BaseModel):
    reply: str
    evidence: list[EvidenceOut]
    a2ui: list[dict[str, object]]
    grounded: bool
    download: DownloadOut | None = None


def get_chat_model(settings: Annotated[Settings, Depends(get_settings)]) -> str | BaseLlm:
    """Overridable in tests with a scripted model."""
    try:
        return providers.build(settings)
    except providers.MissingKeyError:
        fail(503, "assistant_not_configured", "The assistant isn't available right now.")


_transports: dict[str, Transport | None] = {}


def get_specialists(settings: Annotated[Settings, Depends(get_settings)]) -> Transport | None:
    """The specialist agents' transport, built once per process (it holds the A2A clients).
    None when `ASTRO_A2A_SERVER_URLS` is empty. Overridable in tests."""
    if settings.a2a_server_urls not in _transports:
        _transports[settings.a2a_server_urls] = build_transport(settings)
    return _transports[settings.a2a_server_urls]


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    services: Annotated[Services, Depends(get_services)],
    settings: Annotated[Settings, Depends(get_settings)],
    model: Annotated[str | BaseLlm, Depends(get_chat_model)],
    specialists: Annotated[Transport | None, Depends(get_specialists)],
) -> ChatResponse:
    if not await turnstile.verify(request.turnstile_token, settings.turnstile_secret):
        fail(403, "verification_failed", "Verification failed. Reload the page and try again.")
    if len(request.message) > settings.chat_max_message_chars:
        fail(
            422,
            "message_too_long",
            f"Keep messages under {settings.chat_max_message_chars} characters.",
        )

    _, chart = chart_for(request.birth, services)
    ctx = AgentContext(
        chart=chart,
        engine=services.engine,
        directory=services.directory,
        framework=services.framework,
        geocoder=services.geocoder,
    )
    history = [
        HistoryMessage(m.role, m.text[: settings.chat_max_message_chars * 3])
        for m in request.history[-settings.chat_max_history_messages :]
    ]
    try:
        result = await asyncio.wait_for(
            run_turn(ctx, settings, model, history, request.message, specialists),
            timeout=settings.chat_timeout_seconds,
        )
    except TimeoutError:
        fail(504, "assistant_timeout", "That took too long. Try a simpler question.")
    except HTTPException:
        raise
    except Exception:
        # Provider errors (rate limits, outages). Details stay out of the response and logs
        # carry no message content.
        logger.exception("assistant turn failed")
        fail(502, "assistant_unavailable", "The assistant hit a problem. Try again in a moment.")

    logger.info(
        "chat turn",
        extra={
            "data": {
                "tools": result.tool_calls,
                "llm_calls": result.llm_calls,
                "grounded": result.grounded,
            }
        },
    )
    return ChatResponse(
        reply=result.reply,
        evidence=[
            EvidenceOut(n=e.n, id=e.id, label=e.label, detail=e.detail) for e in result.evidence
        ],
        a2ui=result.a2ui,
        grounded=result.grounded,
        download=DownloadOut(include_birth_details=result.download.include_birth_details)
        if result.download
        else None,
    )
