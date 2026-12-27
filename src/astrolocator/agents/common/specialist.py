"""The specialist's side of the contract, for ADK agents.

A specialist's search tool calls `remember_sources` with what it returned, and the agent's
`after_model_callback` is `finalise_reply`: the model's last message becomes a
`contracts.SpecialistResult` as JSON, so what travels back to the guide is typed and its
sources are checked, never taken from the model's say-so.
"""

from typing import Any

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_response import LlmResponse
from google.adk.tools.tool_context import ToolContext
from google.genai import types

from astrolocator.agents.common import contracts

# `temp:` state lives for one invocation only, so one call's sources never leak into the next.
_SEEN = "temp:seen_urls"
_SEARCHED = "temp:searched"


def remember_sources(tool_context: ToolContext, search_result: dict[str, Any]) -> None:
    """Note that a search ran and which URLs it returned (see `web_search.queries`)."""
    state = tool_context.state
    state[_SEARCHED] = True
    seen = list(state.get(_SEEN) or [])
    for search in search_result.get("searches", []):
        seen.extend(r["url"] for r in search.get("results", []) if r.get("url"))
    state[_SEEN] = list(dict.fromkeys(seen))


def finalise_reply(
    callback_context: CallbackContext, llm_response: LlmResponse
) -> LlmResponse | None:
    """Rewrite the model's final text message into the contract's result. Tool calls pass."""
    content = llm_response.content
    if content is None or not content.parts or any(p.function_call for p in content.parts):
        return None
    text = "".join(p.text or "" for p in content.parts if not p.thought).strip()
    if not text:
        return None
    body, listed = contracts.split_sources(text)
    seen = set(callback_context.state.get(_SEEN) or [])
    result = contracts.SpecialistResult(
        answer=body,
        sources=[url for url in listed if url in seen],
        searched=bool(callback_context.state.get(_SEARCHED)),
    )
    return LlmResponse(
        content=types.Content(
            role="model", parts=[types.Part(text=contracts.encode_result(result))]
        )
    )
