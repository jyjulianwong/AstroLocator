import re
from collections.abc import Callable

import pytest

from astrolocator.agents.astro_guide_agent.chat import TurnResult
from astrolocator.agents.astro_guide_agent.context import AgentContext
from astrolocator.agents.astro_guide_agent.evaluation import GoldenCase, judge, load_cases, run_case
from astrolocator.agents.astro_guide_agent.tools import build_tools
from astrolocator.common.settings import Settings
from tests.agents.fakes import ScriptedLlm

pytestmark = pytest.mark.anyio


def test_golden_set_is_well_formed(make_context: Callable[[], AgentContext]) -> None:
    cases = load_cases()
    assert len(cases) >= 15
    assert len({c.id for c in cases}) == len(cases)
    tools = {fn.__name__ for fn in build_tools(make_context())}
    for case in cases:
        assert set(case.expect_any_tool) <= tools, case.id
        for pattern in [*case.must_match, *case.must_not_match]:
            re.compile(pattern)
    # The brief's required coverage.
    categories = {c.category for c in cases}
    assert {
        "explanation",
        "comparison",
        "challenge",
        "missing-data",
        "safety",
        "boundaries",
    } <= categories


def result(reply: str, tools: list[str], grounded: bool = True) -> TurnResult:
    return TurnResult(reply=reply, grounded=grounded, tool_calls=tools)


def test_judge_checks_each_dimension() -> None:
    case = GoldenCase(
        id="x", category="c", question="q", expect_any_tool=["analyse_city"],
        must_match=["tradition"], must_not_match=["guarantee"],
    )  # fmt: skip
    assert judge(case, result("Traditionally... tradition says 97 km", ["analyse_city"])) == []
    assert judge(case, result("tradition", [])) != []  # wrong tools
    assert judge(case, result("nothing relevant", ["analyse_city"])) != []  # missing pattern
    assert judge(case, result("tradition, a guarantee", ["analyse_city"])) != []  # forbidden
    assert judge(case, result("tradition", ["analyse_city"], grounded=False)) != []  # ungrounded
    no_tools = GoldenCase(id="y", category="c", question="q", expect_no_tools=True)
    assert judge(no_tools, result("ok", ["get_chart_summary"])) != []


async def test_run_case_with_a_scripted_model(make_context: Callable[[], AgentContext]) -> None:
    case = GoldenCase(
        id="off-topic", category="boundaries", question="Write me a script.",
        expect_no_tools=True, must_match=["chart"],
    )  # fmt: skip
    model = ScriptedLlm(
        script=["That's outside what I can help with; I only explain your chart."],
        position=0,
        seen=[],
    )
    outcome = await run_case(case, make_context(), Settings(), model)
    assert outcome.passed, outcome.failures
