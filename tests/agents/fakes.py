"""An offline stand-in for the model: plays a script of tool calls and replies."""

import json
from collections.abc import AsyncGenerator, Callable
from typing import Any

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from astrolocator.web_search.base import SearchError, SearchResult, WebSearchProvider

Latest = dict[str, Any]
# A step is a reply (text, possibly built from the latest tool result) or a tool call.
Step = str | Callable[[Latest], str] | tuple[str, Callable[[Latest], dict[str, Any]]]


class ScriptedLlm(BaseLlm):
    model: str = "scripted"
    script: list[Step] = []
    position: int = 0
    seen: list[list[str]] = []  # the text of every content in each request

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        self.seen.append(
            [
                "".join(p.text or "" for p in (c.parts or []))
                for c in llm_request.contents
                if any(p.text for p in (c.parts or []))
            ]
        )
        step = self.script[self.position]
        self.position += 1
        if isinstance(step, tuple):
            name, make_args = step
            part = types.Part(
                function_call=types.FunctionCall(
                    name=name, args=make_args(latest_result(llm_request))
                )
            )
        else:
            text = step(latest_result(llm_request)) if callable(step) else step
            part = types.Part(text=text)
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


def latest_result(llm_request: LlmRequest) -> Latest:
    """The most recent tool result's payload, or {}."""
    for content in reversed(llm_request.contents):
        for part in reversed(content.parts or []):
            response = part.function_response
            if response is not None and response.response is not None:
                payload = response.response
                return dict(payload.get("result", payload)) if isinstance(payload, dict) else {}
    return {}


def first_evidence_id(result: Latest) -> str:
    """Any evidence id anywhere in a tool result (depth-first)."""
    text = json.dumps(result)
    marker = '"evidence_id": "'
    start = text.index(marker) + len(marker)
    return text[start : text.index('"', start)]


class FakeSearchProvider(WebSearchProvider):
    """A search backend that answers from a table and records what it was asked."""

    name = "fake"

    def __init__(self, results: dict[str, list[SearchResult]] | None = None) -> None:
        self.results = results or {}
        self.calls: list[tuple[str, int]] = []
        self.fail_for: set[str] = set()

    async def search(self, query: str, max_results: int) -> list[SearchResult]:
        self.calls.append((query, max_results))
        if query in self.fail_for:
            raise SearchError("quota exceeded")
        return self.results.get(query, [])[:max_results]
