"""The guide: one conversational ADK agent over the deterministic tools and the specialists.

The orchestrator: it understands the question, picks tools, and explains what they return.
Calculation questions go to the deterministic tools; questions about moving to a place (visas,
the job market) go to the specialist agents over A2A, whose answers enter the evidence ledger
like any tool result. Instructions are a callable because ADK treats `{name}` in a string
instruction as a state placeholder and the prompt must stay verbatim.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.models.base_llm import BaseLlm
from google.genai import types

from astrolocator.agents.astro_guide_agent.context import AgentContext
from astrolocator.agents.astro_guide_agent.evidence_ledger import Evidence
from astrolocator.agents.astro_guide_agent.tools import build_tools
from astrolocator.agents.common.contracts import CONTRACTS, SpecialistResult
from astrolocator.agents.common.delegation import Transport, delegation_tools
from astrolocator.common.settings import Settings

AGENT_NAME = "astro_guide_agent"
_PROMPT = (Path(__file__).parent / "prompts" / "system.md").read_text(encoding="utf-8")
_SPECIALISTS = (Path(__file__).parent / "prompts" / "specialists.md").read_text(encoding="utf-8")


def build_guide(
    ctx: AgentContext,
    settings: Settings,
    model: str | BaseLlm,
    specialists: Transport | None = None,
) -> LlmAgent:
    status = (
        f"Interpretation framework {ctx.framework.version} ({ctx.framework.status.replace('-', ', ')}). "
        f"Decay length {ctx.framework.decay.lambda_km:g} km. Reference cities: {len(ctx.directory.cities)}."
    )

    tools: list[Any] = list(build_tools(ctx))
    prompt = _PROMPT
    if specialists is not None and specialists.names:
        tools += delegation_tools(settings, specialists, ctx.tool_calls.append, _recorder(ctx))
        listing = "\n".join(f"- `{n}`: {CONTRACTS[n].description}" for n in specialists.names)
        prompt = f"{_PROMPT}\n\n{_SPECIALISTS.format(specialists=listing)}"

    def instruction(_: ReadonlyContext) -> str:
        return f"{prompt}\n\n# This session\n\n{status}"

    return LlmAgent(
        name=AGENT_NAME,
        model=model,
        instruction=instruction,
        tools=tools,
        generate_content_config=types.GenerateContentConfig(
            temperature=0.3, max_output_tokens=settings.chat_max_output_tokens
        ),
    )


def _recorder(ctx: AgentContext) -> Callable[[str, SpecialistResult], dict[str, Any]]:
    """What a specialist's answer becomes in the evidence_ledger: citable evidence, and text the reply
    may repeat figures and places from."""

    def record(name: str, result: SpecialistResult) -> dict[str, Any]:
        label = name.removesuffix("_agent").capitalize()
        evidence_id = ctx.evidence_ledger.add(
            Evidence(
                f"ev:{name}:{len(ctx.evidence_ledger.evidence) + 1}",
                f"{label} specialist (web search)" if result.searched else f"{label} specialist",
                "Sources: " + ", ".join(result.sources) if result.sources else "No sources.",
            )
        )
        ctx.evidence_ledger.note_external(result.answer)
        return {"evidence_id": evidence_id}

    return record
