from collections.abc import Callable
from typing import Any

import pytest

from astrolocator.agents.astro_guide_agent.chat import FALLBACK, HistoryMessage, run_turn
from astrolocator.agents.astro_guide_agent.context import AgentContext
from astrolocator.common.settings import Settings
from tests.agents.fakes import Latest, ScriptedLlm, first_evidence_id

pytestmark = pytest.mark.anyio
SETTINGS = Settings(chat_max_llm_calls=8)


def llm(*steps: Any) -> ScriptedLlm:
    return ScriptedLlm(script=list(steps), position=0, seen=[])


def analyse(args: Latest) -> dict[str, Any]:
    return {"city": "Paris"}


async def test_a_grounded_turn_returns_numbered_evidence(
    make_context: Callable[[], AgentContext],
) -> None:
    ctx = make_context()

    def answer(result: Latest) -> str:
        return f"Here is what the calculation shows for Paris [{first_evidence_id(result)}]."

    model = llm(("analyse_city", analyse), answer)
    result = await run_turn(ctx, SETTINGS, model, [], "Tell me about Paris")
    assert result.grounded and result.reply.endswith("[1].")
    assert len(result.evidence) == 1 and result.evidence[0].label
    assert result.tool_calls == ["analyse_city"]


async def test_an_invented_distance_is_rejected_then_repaired(
    make_context: Callable[[], AgentContext],
) -> None:
    ctx = make_context()
    good = lambda result: f"The line passes close to Paris [{first_evidence_id(result)}]."  # noqa: E731
    model = llm(
        ("analyse_city", analyse),
        "Paris has a Sun midheaven line 3 km away, an 88% match.",  # invented numbers
        good,
    )
    result = await run_turn(ctx, SETTINGS, model, [], "Paris?")
    assert result.grounded
    assert "3 km" not in result.reply and "88%" not in result.reply
    # The rejection reason was sent back to the model, not to the person.
    assert any("rejected" in text for turn in model.seen for text in turn)


async def test_a_reply_is_repaired_on_a_later_retry(
    make_context: Callable[[], AgentContext],
) -> None:
    ctx = make_context()
    good = lambda result: f"The line passes close to Paris [{first_evidence_id(result)}]."  # noqa: E731
    model = llm(
        ("analyse_city", analyse),
        "Paris has a Sun midheaven line 3 km away.",
        "Paris has a Sun midheaven line 4 km away.",
        good,
    )
    result = await run_turn(ctx, SETTINGS, model, [], "Paris?")
    assert result.grounded and "km away" not in result.reply


async def test_a_persistent_fabrication_falls_back(
    make_context: Callable[[], AgentContext],
) -> None:
    ctx = make_context()
    model = llm(
        "London guarantees success with a Saturn midheaven line 5 km away.",
        "London guarantees success with a Saturn midheaven line 5 km away.",
        "London guarantees success with a Saturn midheaven line 5 km away.",
    )
    result = await run_turn(ctx, SETTINGS, model, [], "Where should I live?")
    assert not result.grounded and result.reply == FALLBACK
    assert "London" not in result.reply


async def test_history_is_seeded_without_citation_markers(
    make_context: Callable[[], AgentContext],
) -> None:
    ctx = make_context()
    model = llm("Happy to help.")
    history = [
        HistoryMessage("user", "What about Paris?"),
        HistoryMessage("assistant", "Paris is subtle for career [2]."),
    ]
    await run_turn(ctx, SETTINGS, model, history, "Thanks")
    seen = model.seen[0]
    assert (
        "What about Paris?" in seen and "Paris is subtle for career." in seen and "Thanks" in seen
    )
    assert not any("[2]" in text for text in seen)


async def test_a_name_from_the_conversation_may_be_repeated(
    make_context: Callable[[], AgentContext],
) -> None:
    ctx = make_context()
    model = llm("You asked about London, but I haven't looked at it in this turn.")
    history = [HistoryMessage("user", "What about London?")]
    result = await run_turn(ctx, SETTINGS, model, history, "and?")
    assert result.grounded


async def test_ui_cards_are_returned(make_context: Callable[[], AgentContext]) -> None:
    ctx = make_context()
    model = llm(
        ("show_recommendations", lambda _: {"goal": "career", "limit": 3}),
        lambda result: "I've put the top places for career in a card for you.",
    )
    result = await run_turn(ctx, SETTINGS, model, [], "Show me the best career places")
    assert any("createSurface" in m for m in result.a2ui)


async def test_an_empty_reply_is_retried_then_falls_back(
    make_context: Callable[[], AgentContext],
) -> None:
    ctx = make_context()
    model = llm("", "", "")
    result = await run_turn(ctx, SETTINGS, model, [], "hi")
    assert result.reply == FALLBACK and not result.grounded


@pytest.mark.parametrize("model", ["gemini/gemini-2.5-flash", "gemini-2.5-flash", "openrouter/x/y"])
def test_provider_parsing(model: str) -> None:
    from astrolocator.agents.common.providers import parse

    assert parse(model).model_id


def test_unknown_provider_is_rejected() -> None:
    from astrolocator.agents.common.providers import parse

    with pytest.raises(ValueError, match="unknown model provider"):
        parse("mystery/model")


async def test_a_made_up_citation_id_is_dropped_not_fatal(
    make_context: Callable[[], AgentContext],
) -> None:
    ctx = make_context()

    def answer(result: Latest) -> str:
        real = first_evidence_id(result)
        return f"Paris has these influences [{real}] and more [ev:invented:id]."

    model = llm(("analyse_city", analyse), answer)
    result = await run_turn(ctx, SETTINGS, model, [], "Tell me about Paris")
    assert result.grounded
    assert "invented" not in result.reply and "[ev:" not in result.reply
    assert len(result.evidence) == 1
    assert model.position == 2  # no retry was spent on it


async def test_a_made_up_citation_does_not_excuse_a_made_up_figure(
    make_context: Callable[[], AgentContext],
) -> None:
    ctx = make_context()
    model = llm(
        "Paris is 3 km from Saturn midheaven [ev:invented:id].",
        "Still 3 km [ev:invented:id].",
        "Yes, 3 km [ev:invented:id].",
    )
    result = await run_turn(ctx, SETTINGS, model, [], "Paris?")
    assert not result.grounded and result.reply == FALLBACK
