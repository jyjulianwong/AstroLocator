"""The real API with a rule-based stand-in for the model, for the browser tests.

    uv run --all-extras python -m tests.e2e.test_server

Everything else is real: the chart, the engine, the tools, the grounding guard, the A2UI
cards. Only the language model is replaced, by `RuleLlm`, so the chat can be tested offline.
"""

from collections.abc import AsyncGenerator
from typing import Any

import uvicorn
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from astrolocator.servers.agent.app import app as agent_app
from astrolocator.servers.agent.routes import get_chat_model
from astrolocator.servers.dev import app
from tests.agents.fakes import first_evidence_id, latest_result


class RuleLlm(BaseLlm):
    model: str = "rule-llm"

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        last = llm_request.contents[-1]
        part = (last.parts or [types.Part(text="")])[0]
        if part.function_response is not None:
            reply = self._after_tool(part.function_response.name or "", llm_request)
            yield self._text(reply)
            return
        text = (part.text or "").lower()
        if "rejected" in text:
            yield self._text(
                "I can't back that up with your chart. Ask me about a place or a goal."
            )
        elif "download" in text or "export" in text:
            yield self._call("download_report", {})
        elif "best places" in text or "career" in text:
            yield self._call("show_recommendations", {"goal": "career", "limit": 3})
        elif "compare" in text:
            yield self._call("show_comparison", {"cities": ["Paris", "Tokyo"]})
        elif "which next" in text or "choose" in text:
            yield self._call(
                "offer_choices", {"question": "Which goal next?", "options": ["Love", "Home"]}
            )
        elif "paris" in text:
            yield self._call("analyse_city", {"city": "Paris"})
        elif "invent" in text:
            yield self._text("Paris is only 3 km from your Saturn midheaven line, an 88% match.")
        else:
            yield self._text("Happy to help. Ask about a place or a goal.")

    @staticmethod
    def _after_tool(name: str, request: LlmRequest) -> str:
        if name == "analyse_city":
            evidence = first_evidence_id(latest_result(request))
            return f"Paris shows a clear set of influences in your chart [{evidence}]."
        if name == "show_recommendations":
            return "I've put your top places for career in a card below."
        if name == "show_comparison":
            return "Here is Paris next to Tokyo."
        if name == "download_report":
            return "Your report should download now, without your birth details."
        return "Done."

    @staticmethod
    def _text(text: str) -> LlmResponse:
        return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))

    @staticmethod
    def _call(name: str, args: dict[str, Any]) -> LlmResponse:
        call = types.FunctionCall(name=name, args=args)
        return LlmResponse(
            content=types.Content(role="model", parts=[types.Part(function_call=call)])
        )


agent_app.dependency_overrides[get_chat_model] = lambda: RuleLlm()

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
