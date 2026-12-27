"""The Immigration Agent: an LlmAgent whose only tool is web search."""

from datetime import UTC, datetime

from google.adk.agents import LlmAgent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.models.base_llm import BaseLlm
from google.genai import types

from astrolocator.agents.common.contracts import CONTRACTS
from astrolocator.agents.common.prompts import load_prompt
from astrolocator.agents.common.specialist import finalise_reply
from astrolocator.agents.immigration_agent.tools import build_tools
from astrolocator.common.settings import Settings
from astrolocator.web_search.base import WebSearchProvider

AGENT_NAME = "immigration_agent"
DESCRIPTION = CONTRACTS[AGENT_NAME].description
_PROMPT = load_prompt(__file__)


def build_agent(settings: Settings, model: str | BaseLlm, provider: WebSearchProvider) -> LlmAgent:
    # A callable, not a string: ADK treats {name} in a string instruction as a state
    # placeholder, and the prompt must stay verbatim.
    def instruction(_: ReadonlyContext) -> str:
        return f"{_PROMPT}\n\n# Today\n\nToday's date is {datetime.now(UTC):%Y-%m-%d}."

    return LlmAgent(
        name=AGENT_NAME,
        description=DESCRIPTION,
        model=model,
        instruction=instruction,
        tools=list(build_tools(settings, provider)),
        after_model_callback=finalise_reply,
        generate_content_config=types.GenerateContentConfig(
            temperature=0.2, max_output_tokens=settings.specialist_max_output_tokens
        ),
    )
