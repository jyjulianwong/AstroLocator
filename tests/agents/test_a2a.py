"""The guide and the specialists over real A2A: two servers on local ports, a turn through them."""

import socket
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import pytest
import uvicorn

from astrolocator.agents.astro_guide_agent.chat import run_turn
from astrolocator.agents.astro_guide_agent.context import AgentContext
from astrolocator.agents.common.delegation import build_transport
from astrolocator.common.settings import Settings
from astrolocator.servers.specialists.a2a import create_app
from astrolocator.web_search.base import SearchResult
from tests.agents.fakes import FakeSearchProvider, Latest, ScriptedLlm, first_evidence_id

pytestmark = pytest.mark.anyio

VISA = SearchResult(
    "Skilled Worker visa", "https://www.gov.uk/skilled-worker-visa", "Stay up to 5 years.", None
)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@contextmanager
def serve_in_thread(app: Any, port: int) -> Iterator[str]:
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    assert server.started, "specialist server did not start"
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def immigration_url() -> Iterator[str]:
    port = free_port()
    model = ScriptedLlm(
        script=[
            ("search_web", lambda _: {"queries": ["UK Skilled Worker visa length of stay"]}),
            "You can stay up to 5 years.\n\nSources\nhttps://www.gov.uk/skilled-worker-visa",
        ],
        position=0,
        seen=[],
    )
    provider = FakeSearchProvider({"UK Skilled Worker visa length of stay": [VISA]})
    app = create_app("immigration_agent", Settings(), "127.0.0.1", port, model, provider)
    with serve_in_thread(app, port) as url:
        yield url


async def test_a_turn_goes_through_a_real_a2a_server_and_back(
    immigration_url: str, make_context: Callable[[], AgentContext]
) -> None:
    card = httpx.get(f"{immigration_url}/.well-known/agent-card.json").json()
    assert card["name"] == "immigration_agent" and "visas" in card["description"]

    settings = Settings(a2a_server_urls=f"immigration_agent={immigration_url}")
    transport = build_transport(settings)
    assert transport is not None

    def answer(result: Latest) -> str:
        assert result["sources"] == ["https://www.gov.uk/skilled-worker-visa"]
        return f"A Skilled Worker visa lasts up to 5 years [{first_evidence_id(result)}]."

    guide = ScriptedLlm(
        script=[
            (
                "immigration_agent",
                lambda _: {"task": "How long can I stay on a UK Skilled Worker visa?"},
            ),
            answer,
        ],
        position=0,
        seen=[],
    )
    turn = await run_turn(
        make_context(), settings, guide, [], "How long does a UK work visa last?", transport
    )
    assert turn.grounded and "5 years" in turn.reply
    assert [e.label for e in turn.evidence] == ["Immigration specialist (web search)"]
