"""Both specialists, run end to end with a scripted model and a fake search backend."""

from collections.abc import Callable
from typing import Any
from uuid import uuid4

import pytest
from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from astrolocator.agents.careers_agent import agent as careers
from astrolocator.agents.common.contracts import decode_result
from astrolocator.agents.immigration_agent import agent as immigration
from astrolocator.common.settings import Settings
from astrolocator.web_search.base import SearchResult, WebSearchProvider
from tests.agents.fakes import FakeSearchProvider, ScriptedLlm

pytestmark = pytest.mark.anyio

Build = Callable[[Settings, str | BaseLlm, WebSearchProvider], LlmAgent]
SPECIALISTS: list[tuple[str, Build, str]] = [
    ("immigration_agent", immigration.build_agent, "UK Skilled Worker visa 2026"),
    ("careers_agent", careers.build_agent, "software engineer jobs London 2026"),
]
HIT = SearchResult("Source", "https://example.test/a", "Relevant facts.", "2026-03-01")


async def ask(agent: LlmAgent, question: str) -> str:
    sessions = InMemorySessionService()
    runner = Runner(app_name="test", agent=agent, session_service=sessions)
    session = await sessions.create_session(app_name="test", user_id="u", session_id=uuid4().hex)
    reply = ""
    async for event in runner.run_async(
        user_id="u",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text=question)]),
    ):
        if event.is_final_response() and event.content and event.content.parts:
            reply = "".join(p.text or "" for p in event.content.parts)
    return reply


@pytest.mark.parametrize(("name", "build", "query"), SPECIALISTS)
async def test_a_specialist_searches_then_answers_from_the_results(
    name: str, build: Build, query: str
) -> None:
    provider = FakeSearchProvider({query: [HIT]})

    def answer(result: dict[str, Any]) -> str:
        url = result["searches"][0]["results"][0]["url"]
        return f"Answer.\n\nSources\n{url}\nhttps://invented.test/page"

    model = ScriptedLlm(
        script=[("search_web", lambda _: {"queries": [query]}), answer], position=0, seen=[]
    )
    agent = build(Settings(specialist_max_searches=2), model, provider)
    result = decode_result(await ask(agent, "question"))
    assert agent.name == name and agent.description
    assert provider.calls == [(query, 5)]
    assert result.answer == "Answer."
    assert result.searched
    # Only a URL the search itself returned is a source; the invented one is dropped.
    assert result.sources == ["https://example.test/a"]


@pytest.mark.parametrize(("name", "build", "query"), SPECIALISTS)
async def test_an_answer_without_a_search_says_so(name: str, build: Build, query: str) -> None:
    model = ScriptedLlm(script=["From memory.\n\nSources\nhttps://x.test"], position=0, seen=[])
    agent = build(Settings(), model, FakeSearchProvider())
    result = decode_result(await ask(agent, "question"))
    assert not result.searched and result.sources == []


@pytest.mark.parametrize(("name", "build", "query"), SPECIALISTS)
async def test_the_prompt_is_verbatim_dated_and_keeps_birth_data_out(
    name: str, build: Build, query: str
) -> None:
    model = ScriptedLlm(script=["ok"], position=0, seen=[])
    agent = build(Settings(), model, FakeSearchProvider())
    await ask(agent, "hi")
    instruction = agent.instruction
    assert callable(instruction)
    text = str(instruction(None))  # type: ignore[arg-type]
    assert "search_web" in text and "Today's date is 20" in text
    assert "never ask for" in text.lower() and "birth" in text.lower()
