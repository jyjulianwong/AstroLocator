import json
from collections.abc import Callable

import pytest

from astrolocator.agents.astro_guide_agent.context import AgentContext
from astrolocator.agents.astro_guide_agent.tools import build_tools


def tool_map(ctx: AgentContext) -> dict[str, Callable[..., dict]]:  # type: ignore[type-arg]
    return {fn.__name__: fn for fn in build_tools(ctx)}


def test_every_tool_has_a_docstring_and_simple_parameters(
    make_context: Callable[[], AgentContext],
) -> None:
    for name, fn in tool_map(make_context()).items():
        assert fn.__doc__ and len(fn.__doc__) > 30, name
        for key, annotation in fn.__annotations__.items():
            if key == "return":
                continue
            assert "dict" not in str(annotation), f"{name} has a nested parameter"


def test_analyse_city_returns_evidence_and_records_the_ledger(
    make_context: Callable[[], AgentContext],
) -> None:
    ctx = make_context()
    result = tool_map(ctx)["analyse_city"]("Paris")
    assert result["place"] == "Paris"
    assert set(result["goals"]) == {"career", "love", "home", "growth"}
    ids = [
        line["evidence_id"]
        for goal in result["goals"].values()
        for line in goal["supportive_lines"] + goal["friction_lines"]
    ]
    assert ids and all(i in ctx.evidence_ledger.evidence for i in ids)
    assert "paris" in ctx.evidence_ledger.places
    assert ctx.evidence_ledger.distances_km and ctx.evidence_ledger.lines


def test_unknown_place_goal_planet_are_errors_not_exceptions(
    make_context: Callable[[], AgentContext],
) -> None:
    tools = tool_map(make_context())
    assert "Couldn't find" in tools["analyse_city"]("Atlantis")["error"]
    assert "Unknown goal" in tools["recommend_cities"](["wealth"])["error"]
    assert "Unknown planet" in tools["explain_line"]("vulcan", "midheaven")["error"]
    assert "Unknown angle" in tools["explain_line"]("venus", "diagonal")["error"]
    assert "between 2 and 4" in tools["compare_cities"](["Paris"])["error"]
    assert tools["get_planetary_lines"]()["error"]


def test_a_place_outside_the_reference_set_is_geocoded(
    make_context: Callable[[], AgentContext],
) -> None:
    ctx = make_context()
    result = tool_map(ctx)["analyse_city"]("Geneva, Switzerland")
    assert result["place"].startswith("Geneva")


@pytest.mark.parametrize("mode", ["best", "balanced", "custom", "pareto"])
def test_recommend_modes(make_context: Callable[[], AgentContext], mode: str) -> None:
    result = tool_map(make_context())["recommend_cities"](
        ["career", "love"], mode=mode, limit=3, career_weight=70, love_weight=30
    )
    assert result["mode"] == mode and 1 <= len(result["results"]) <= 3
    assert all(r["place"] for r in result["results"])


def test_explain_line_lists_readings_from_the_framework(
    make_context: Callable[[], AgentContext],
) -> None:
    ctx = make_context()
    result = tool_map(ctx)["explain_line"]("Venus", "DC")
    assert {r["goal"] for r in result["readings_by_goal"]} >= {"love"}
    assert "not scientific" in result["note"]
    assert all(r["evidence_id"] in ctx.evidence_ledger.evidence for r in result["readings_by_goal"])


def test_score_breakdown_shows_weights_and_decay(make_context: Callable[[], AgentContext]) -> None:
    result = tool_map(make_context())["get_score_breakdown"]("Paris", "career")
    row = result["contributions"][0]
    assert {
        "rule_weight",
        "distance_decay_factor",
        "distance_km",
        "traditional_meaning",
    } <= row.keys()
    assert result["influence_fades_with_distance_over_km"] > 0


def test_ui_tools_build_a2ui_from_engine_results(make_context: Callable[[], AgentContext]) -> None:
    ctx = make_context()
    tools = tool_map(ctx)
    tools["show_recommendations"]("career", 3)
    tools["show_comparison"](["Paris", "London"])
    tools["offer_choices"]("Which next?", ["Love", "Home"])
    create = [m for m in ctx.ui_messages if "createSurface" in m]
    assert len(create) == 3
    buttons = [
        c["action"]["event"]["name"]
        for m in ctx.ui_messages
        for c in m.get("updateComponents", {}).get("components", [])
        if c["component"] == "Button"
    ]
    assert {"open_city", "open_compare", "choose"} <= set(buttons)
    assert tools["offer_choices"]("x", ["only one"])["error"]


def test_no_birth_data_leaks_into_tool_results(make_context: Callable[[], AgentContext]) -> None:
    ctx = make_context()
    tools = tool_map(ctx)
    blob = json.dumps(
        [
            tools["get_chart_summary"](),
            tools["analyse_city"]("Paris"),
            tools["get_planetary_lines"]("sun", "midheaven"),
            tools["find_nearest_cities"]("moon", "rising"),
        ]
    )
    assert "2000" not in blob and "09:03" not in blob and "chart_" not in blob


def test_download_report_leaves_birth_details_out_unless_asked(
    make_context: Callable[[], AgentContext],
) -> None:
    ctx = make_context()
    tools = tool_map(ctx)
    assert not ctx.ui_messages
    assert tools["download_report"]()["includes_birth_details"] is False
    assert len(ctx.ui_messages) == 2 and "false" in str(ctx.ui_messages)
    tools["download_report"](include_birth_details=True)
    assert "'include_birth_details': 'true'" in str(ctx.ui_messages[2:])
