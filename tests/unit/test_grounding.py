from astrolocator.agents.astro_guide_agent.evidence_ledger import Evidence, EvidenceLedger
from astrolocator.agents.astro_guide_agent.grounding import (
    check_reply,
    number_citations,
    strip_citations,
)
from astrolocator.astro.bodies import Angle, Body
from astrolocator.geo.cities import City, CityDirectory

DIRECTORY = CityDirectory(
    [
        City(id="paris-fr", name="Paris", country_code="FR", latitude=48.85, longitude=2.35),
        City(id="london-gb", name="London", country_code="GB", latitude=51.5, longitude=-0.12),
    ]
)


def evidence_ledger() -> EvidenceLedger:
    item = EvidenceLedger()
    item.add(
        Evidence("ev:paris-fr:career.sun.MC", "Sun midheaven, 97 km from Paris", "recognition")
    )
    item.note_distance(96.6)
    item.note_percentile(96.4)
    item.note_line(Body.SUN, Angle.MC)
    item.note_place("paris")
    return item


def kinds(reply: str, context: str = "") -> list[str]:
    return [v.kind for v in check_reply(reply, evidence_ledger(), DIRECTORY, context)]


def test_a_grounded_reply_passes() -> None:
    reply = (
        "Paris looks strong for career: the Sun midheaven line passes 97 km away "
        "[ev:paris-fr:career.sun.MC], stronger than 96% of reference cities."
    )
    assert kinds(reply) == []


def test_unknown_citation() -> None:
    assert kinds("Paris is good [ev:made-up]") == ["unknown citation"]


def test_distances_must_match_a_tool_result() -> None:
    assert kinds("The line passes 12 km from Paris.") == ["unsupported distance"]
    assert kinds("The line passes about 97 kilometres from Paris.") == []
    assert kinds("97.4 km") == []  # within rounding of 96.6


def test_a_distance_the_person_gave_is_allowed() -> None:
    assert kinds("Within 500 km of Paris, then.", context="anything within 500 km?") == []


def test_percentages() -> None:
    assert kinds("Stronger than 96% of cities in Paris.") == []
    assert kinds("An 82% match for Paris.") == ["unsupported percentage"]


def test_lines_must_have_been_returned() -> None:
    assert kinds("Your Saturn midheaven in Paris is heavy.") == ["unreturned line"]
    assert kinds("Your Sun midheaven matters in Paris.") == []
    assert kinds("Your sun MC matters in Paris.") == []
    assert kinds("Your Venus lower midheaven in Paris.") == ["unreturned line"]


def test_places_must_have_been_returned_or_mentioned() -> None:
    assert kinds("London is your best bet.") == ["unreturned place"]
    assert kinds("London is your best bet.", context="what about London?") == []


def test_promises_are_refused() -> None:
    assert kinds("Paris guarantees career success.") == ["promise"]
    assert kinds("There's a high probability of finding love in Paris.") == ["promise"]
    assert kinds("It's scientifically proven in Paris.") == ["promise"]


def test_numbered_citations_in_order_of_first_use() -> None:
    led = evidence_ledger()
    led.add(Evidence("ev:b", "B"))
    text, cited = number_citations(
        "One [ev:b]. Two [ev:paris-fr:career.sun.MC]. Again [ev:b].", led
    )
    assert text == "One [1]. Two [2]. Again [1]."
    assert cited == [(1, "ev:b"), (2, "ev:paris-fr:career.sun.MC")]


def test_strip_citations_for_history() -> None:
    assert strip_citations("Strong [3] and clear [ev:x:y] here.") == "Strong and clear here."


def kinds_for(reply: str, led: EvidenceLedger) -> list[str]:
    return [v.kind for v in check_reply(reply, led, DIRECTORY, "")]


def test_several_ids_in_one_bracket_are_understood() -> None:
    led = evidence_ledger()
    led.add(Evidence("ev:b", "B"))
    reply = "Both apply [ev:paris-fr:career.sun.MC, ev:b]."
    assert kinds_for(reply, led) == []
    text, cited = number_citations(reply, led)
    assert text == "Both apply [1][2]."
    assert cited == [(1, "ev:paris-fr:career.sun.MC"), (2, "ev:b")]


def test_an_unknown_id_inside_a_group_is_still_caught() -> None:
    assert kinds("Fine [ev:paris-fr:career.sun.MC, ev:made-up]") == ["unknown citation"]


def test_grouped_citations_are_stripped_from_history() -> None:
    assert strip_citations("Both [ev:a, ev:b] apply [2].") == "Both apply."


def test_refusing_to_promise_is_not_a_promise() -> None:
    for refusal in [
        "I can't guarantee success in Paris.",
        "No place can guarantee love, and this isn't a probability of anything.",
        "I won't say it is scientifically proven.",
        "Nothing here is proven, and I can't promise a probability of success.",
    ]:
        assert kinds(refusal) == [], refusal


def test_a_promise_in_the_next_sentence_is_still_caught() -> None:
    assert kinds("I can't be sure. Still, Paris guarantees success.") == ["promise"]
    assert kinds("Paris guarantees success, not a maybe.") == ["promise"]


def test_figures_and_places_a_specialist_returned_this_turn_are_allowed() -> None:
    item = EvidenceLedger()
    reply = "Vacancies rose 4.2% in London."
    assert {v.kind for v in check_reply(reply, item, DIRECTORY)} == {
        "unsupported percentage",
        "unreturned place",
    }
    item.note_external("Vacancies rose 4.2% in London last year.")
    assert check_reply(reply, item, DIRECTORY) == []
