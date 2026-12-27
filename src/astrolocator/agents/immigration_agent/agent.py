"""The Immigration Agent: an LlmAgent whose only tool is web search."""

from datetime import UTC, datetime

from google.adk.agents import LlmAgent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.models.base_llm import BaseLlm
from google.genai import types

from astrolocator.agents.common.prompts import load_prompt
from astrolocator.agents.immigration_agent.tools import build_tools
from astrolocator.common.settings import Settings
from astrolocator.web_search.base import WebSearchProvider

AGENT_NAME = "immigration_agent"
# Shown on the A2A agent card and to the guide's model as the delegation tool's description.
DESCRIPTION = "Expert on travel, visas, border control, entry eligibility, length of stay and the rules for moving to and living in another country. Searches the web for current information. Ask it about a specific country, route or situation."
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
        generate_content_config=types.GenerateContentConfig(
            temperature=0.2, max_output_tokens=settings.specialist_max_output_tokens
        ),
    )
