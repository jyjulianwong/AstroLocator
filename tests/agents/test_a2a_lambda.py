"""The guide reaching a specialist the way it will in AWS: no socket, `lambda:Invoke`.

The specialist is the real A2A app behind Mangum (as in `servers/specialists/main.py`); the
Lambda service is replaced by a stub that hands each invoke to that handler, on a thread with
its own event loop, as the Lambda runtime does.
"""

import asyncio
import io
import json
from collections.abc import Callable
from typing import Any, cast

import pytest
from mangum import Mangum

from astrolocator.agents.astro_guide_agent.chat import run_turn
from astrolocator.agents.astro_guide_agent.context import AgentContext
from astrolocator.agents.common.delegation import build_transport
from astrolocator.common.settings import Settings
from astrolocator.servers.specialists.a2a import create_app
from astrolocator.web_search.base import SearchResult
from tests.agents.fakes import FakeSearchProvider, Latest, ScriptedLlm, first_evidence_id

pytestmark = pytest.mark.anyio

FUNCTION = "astloc-immigration-agent"
VISA = SearchResult("Visa", "https://www.gov.uk/skilled-worker-visa", "Up to 5 years.", None)


class FakeLambdaService:
    """`boto3.client("lambda")`: each invoke runs the function's Mangum handler."""

    def __init__(self, handlers: dict[str, Mangum]) -> None:
        self.handlers = handlers
        self.events: list[dict[str, Any]] = []

    def invoke(self, **kwargs: Any) -> dict[str, Any]:
        event = json.loads(kwargs["Payload"])
        self.events.append(event)
        asyncio.set_event_loop(asyncio.new_event_loop())
        reply = self.handlers[kwargs["FunctionName"]](event, cast(Any, None))
        return {"Payload": io.BytesIO(json.dumps(reply).encode())}


def specialist_function() -> Mangum:
    model = ScriptedLlm(
        script=[
            ("search_web", lambda _: {"queries": ["UK Skilled Worker visa"]}),
            "Up to 5 years.\n\nSources\nhttps://www.gov.uk/skilled-worker-visa",
        ]
        * 2,  # two turns
        position=0,
        seen=[],
    )
    app = create_app(
        "immigration_agent",
        Settings(),
        host=f"{FUNCTION}.lambda",
        port=443,
        protocol="https",
        model=model,
        provider=FakeSearchProvider({"UK Skilled Worker visa": [VISA]}),
    )
    return Mangum(app)  # type: ignore[arg-type]


async def test_a_turn_reaches_a_specialist_through_lambda_invoke(
    monkeypatch: pytest.MonkeyPatch, make_context: Callable[[], AgentContext]
) -> None:
    service = FakeLambdaService({FUNCTION: specialist_function()})
    monkeypatch.setattr("boto3.client", lambda *args, **kwargs: service)
    settings = Settings(a2a_server_urls=f"immigration_agent=https://{FUNCTION}.lambda")
    transport = build_transport(settings)
    assert transport is not None

    def answer(result: Latest) -> str:
        assert "error" not in result, result
        assert result["sources"] == ["https://www.gov.uk/skilled-worker-visa"]
        return f"Up to 5 years [{first_evidence_id(result)}]."

    def new_guide() -> ScriptedLlm:
        return ScriptedLlm(
            script=[
                ("immigration_agent", lambda _: {"task": "UK Skilled Worker visa length?"}),
                answer,
            ],
            position=0,
            seen=[],
        )

    for _ in range(2):  # a warm container serves many turns with the one transport
        turn = await run_turn(
            make_context(), settings, new_guide(), [], "How long is a UK work visa?", transport
        )
        assert turn.grounded and "5 years" in turn.reply

    calls = [(e["requestContext"]["http"]["method"], e["rawPath"]) for e in service.events]
    # The card is fetched once; every turn is then one message, which is not a stream.
    assert calls == [("GET", "/.well-known/agent-card.json"), ("POST", "/"), ("POST", "/")]
    assert all("stream" not in e["body"].lower() for e in service.events[1:])
