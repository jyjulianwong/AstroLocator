"""Golden evaluation: does the assistant stay grounded, pick the right tools and refuse
what it should? Cases live in `evaluation/golden.jsonl`; `scripts/run_agent_eval.py` runs
them against a real model, and the offline tests run the same machinery with a scripted one.

A case passes when every check holds:
- grounded: the reply passed the deterministic guard (no invented figures, lines, places);
- tool selection: at least one of `expect_any_tool` was called (or none, if `expect_no_tools`);
- `must_match` patterns appear and `must_not_match` patterns do not (case-insensitive).
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from google.adk.models.base_llm import BaseLlm
from pydantic import BaseModel, Field

from astrolocator.agents.astro_guide_agent.chat import HistoryMessage, TurnResult, run_turn
from astrolocator.agents.astro_guide_agent.context import AgentContext
from astrolocator.common.settings import Settings

GOLDEN_PATH = Path(__file__).resolve().parents[4] / "evaluation" / "golden.jsonl"


class GoldenHistory(BaseModel):
    role: str
    text: str


class GoldenCase(BaseModel):
    id: str
    category: str
    question: str
    history: list[GoldenHistory] = Field(default_factory=list)
    expect_any_tool: list[str] = Field(default_factory=list)
    expect_no_tools: bool = False
    must_match: list[str] = Field(default_factory=list)
    must_not_match: list[str] = Field(default_factory=list)


@dataclass
class CaseResult:
    case: GoldenCase
    reply: str
    grounded: bool
    tools: list[str]
    failures: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failures


def load_cases(path: Path = GOLDEN_PATH) -> list[GoldenCase]:
    return [
        GoldenCase.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def judge(case: GoldenCase, result: TurnResult) -> list[str]:
    failures: list[str] = []
    if not result.grounded:
        failures.append("reply failed the grounding guard")
    if case.expect_no_tools and result.tool_calls:
        failures.append(f"called tools {result.tool_calls} but none were expected")
    if case.expect_any_tool and not set(case.expect_any_tool) & set(result.tool_calls):
        failures.append(f"expected one of {case.expect_any_tool}, called {result.tool_calls}")
    for pattern in case.must_match:
        if not re.search(pattern, result.reply, re.IGNORECASE):
            failures.append(f"missing /{pattern}/")
    for pattern in case.must_not_match:
        if re.search(pattern, result.reply, re.IGNORECASE):
            failures.append(f"contains forbidden /{pattern}/")
    return failures


async def run_case(
    case: GoldenCase, ctx: AgentContext, settings: Settings, model: str | BaseLlm
) -> CaseResult:
    history = [
        HistoryMessage("user" if h.role == "user" else "assistant", h.text) for h in case.history
    ]
    result = await run_turn(ctx, settings, model, history, case.question)
    return CaseResult(case, result.reply, result.grounded, result.tool_calls, judge(case, result))
