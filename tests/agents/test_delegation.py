"""The guide delegating to specialists, in process (the transport is ADK's AgentTool)."""

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from google.adk.agents import LlmAgent
from google.adk.agents.base_agent import BaseAgent

from astrolocator.agents.astro_guide_agent.chat import HistoryMessage, run_turn
from astrolocator.agents.astro_guide_agent.context import AgentContext
from astrolocator.agents.careers_agent.agent import build_agent as build_careers
from astrolocator.agents.common.delegation import AdkTransport, build_transport
from astrolocator.agents.immigration_agent.agent import build_agent as build_immigration
from astrolocator.common.settings import Settings
from astrolocator.web_search.base import SearchResult
from tests.agents.fakes import FakeSearchProvider, Latest, ScriptedLlm, first_evidence_id

pytestmark = pytest.mark.anyio

JOBS = SearchResult(
    "Jobs in London", "https://stats.test/jobs", "Software vacancies rose 4.2% in 2026.", None
)


def scripted(*steps: Any) -> ScriptedLlm:
    return ScriptedLlm(script=list(steps), position=0, seen=[])


def specialist_agents(settings: Settings) -> dict[str, BaseAgent]:
    provider = FakeSearchProvider({"software engineer jobs London": [JOBS]})
    careers: LlmAgent = build_careers(
        settings,
        scripted(
            ("search_web", lambda _: {"queries": ["software engineer jobs London"]}),
            "Plenty: vacancies rose 4.2% this year.\n\nSources\nhttps://stats.test/jobs",
        ),
        provider,
    )
    immigration: LlmAgent = build_immigration(settings, scripted("unused"), FakeSearchProvider())
    return {"careers_agent": careers, "immigration_agent": immigration}


async def test_the_guide_delegates_and_cites_the_specialist(
    make_context: Callable[[], AgentContext],
) -> None:
    settings = Settings()
    ctx = make_context()

    def ask(_: Latest) -> dict[str, Any]:
        return {"task": "Are there software engineer jobs in London?"}

    def answer(result: Latest) -> str:
        assert result["sources"] == ["https://stats.test/jobs"]
        return f"According to the careers specialist, vacancies rose 4.2% [{first_evidence_id(result)}]."

    guide = scripted(("careers_agent", ask), answer)
    turn = await run_turn(
        ctx,
        settings,
        guide,
        [],
        "Are there software jobs in London?",
        AdkTransport(specialist_agents(settings)),
    )
    # 4.2% is in no calculation result, but it is in the specialist's answer this turn.
    assert turn.grounded and "4.2%" in turn.reply
    assert turn.tool_calls == ["careers_agent"]
    [chip] = turn.evidence
    assert "Careers" in chip.label and "https://stats.test/jobs" in chip.detail


async def test_a_figure_nobody_returned_is_still_rejected(
    make_context: Callable[[], AgentContext],
) -> None:
    settings = Settings()
    guide = scripted(
        ("careers_agent", lambda _: {"task": "Jobs in London?"}),
        "Vacancies rose 9.9% in London.",  # the specialist said 4.2%
        "Vacancies rose 4.2% in London.",
    )
    turn = await run_turn(
        make_context(),
        settings,
        guide,
        [],
        "Jobs in London?",
        AdkTransport(specialist_agents(settings)),
    )
    assert turn.grounded and "9.9%" not in turn.reply and "4.2%" in turn.reply


class Slow(AdkTransport):
    async def call(self, name: str, request: str, tool_context: Any) -> str:
        await asyncio.sleep(5)
        return ""


class Down(AdkTransport):
    async def call(self, name: str, request: str, tool_context: Any) -> str:
        raise ConnectionError("refused")


@pytest.mark.parametrize(
    ("transport", "message"), [(Slow, "did not answer in time"), (Down, "unavailable")]
)
async def test_a_slow_or_down_specialist_is_an_error_not_a_failed_turn(
    make_context: Callable[[], AgentContext], transport: type[AdkTransport], message: str
) -> None:
    settings = Settings(delegation_timeout_seconds=0.05)
    seen: list[Latest] = []

    def after(result: Latest) -> str:
        seen.append(result)
        return "I couldn't get that information right now."

    guide = scripted(("careers_agent", lambda _: {"task": "Jobs?"}), after)
    turn = await run_turn(
        make_context(), settings, guide, [], "Jobs?", transport(specialist_agents(settings))
    )
    assert turn.grounded and turn.reply.startswith("I couldn't")
    assert message in seen[0]["error"]


async def test_without_specialists_the_guide_has_no_delegation_tools(
    make_context: Callable[[], AgentContext],
) -> None:
    guide = scripted("Hello.")
    await run_turn(make_context(), Settings(), guide, [HistoryMessage("user", "hi")], "hello")
    assert guide.position == 1


def test_build_transport_follows_the_configured_urls() -> None:
    assert build_transport(Settings()) is None
    transport = build_transport(Settings(a2a_server_urls="careers_agent=http://127.0.0.1:1/"))
    assert transport is not None and transport.names == ["careers_agent"]
    with pytest.raises(ValueError, match="names"):
        build_transport(Settings(a2a_server_urls="pirate_agent=http://x"))
