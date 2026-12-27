"""The guide: one conversational ADK agent over the deterministic tools.

A single orchestrator (no multi-agent graph): it understands the question, picks tools,
and explains what they return. Instructions are a callable because ADK treats `{name}` in a
string instruction as a state placeholder and the prompt must stay verbatim.
"""

from pathlib import Path

from google.adk.agents import LlmAgent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.models.base_llm import BaseLlm
from google.genai import types

from astrolocator.agents.astro_guide_agent.context import AgentContext
from astrolocator.agents.astro_guide_agent.tools import build_tools
from astrolocator.common.settings import Settings

AGENT_NAME = "astro_guide_agent"
_PROMPT = (Path(__file__).parent / "prompts" / "system.md").read_text(encoding="utf-8")


def build_guide(ctx: AgentContext, settings: Settings, model: str | BaseLlm) -> LlmAgent:
    status = (
        f"Interpretation framework {ctx.framework.version} ({ctx.framework.status.replace('-', ', ')}). "
        f"Decay length {ctx.framework.decay.lambda_km:g} km. Reference cities: {len(ctx.directory.cities)}."
    )

    def instruction(_: ReadonlyContext) -> str:
        return f"{_PROMPT}\n\n# This session\n\n{status}"

    return LlmAgent(
        name=AGENT_NAME,
        model=model,
        instruction=instruction,
        tools=list(build_tools(ctx)),
        generate_content_config=types.GenerateContentConfig(
            temperature=0.3, max_output_tokens=settings.chat_max_output_tokens
        ),
    )
