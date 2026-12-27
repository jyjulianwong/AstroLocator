import pytest

from astrolocator.agents.common import contracts
from astrolocator.agents.common.contracts import ContractError, SpecialistResult


def test_a_result_survives_the_wire() -> None:
    result = SpecialistResult(answer="Yes.", sources=["https://a.test"], searched=True)
    assert contracts.decode_result(contracts.encode_result(result)) == result


@pytest.mark.parametrize("message", ["plain text", "{}", '{"answer": 3}', "[]"])
def test_a_message_that_is_not_a_result_is_a_contract_error(message: str) -> None:
    with pytest.raises(ContractError):
        contracts.decode_result(message)


def test_requests_are_trimmed_and_bounded_and_never_empty() -> None:
    assert contracts.encode_request("  Can I work in Canada?  ") == "Can I work in Canada?"
    assert len(contracts.encode_request("x" * 5000)) == contracts.MAX_TASK_CHARS
    with pytest.raises(ContractError):
        contracts.encode_request("   ")


def test_sources_are_split_from_the_end_of_a_reply() -> None:
    body, urls = contracts.split_sources(
        "Short answer.\n\n- point\n\n**Sources**\n- https://a.test/x.\nhttps://b.test\nhttps://a.test/x"
    )
    assert body == "Short answer.\n\n- point"
    assert urls == ["https://a.test/x", "https://b.test"]
    assert contracts.split_sources("No list here.") == ("No list here.", [])


def test_every_specialist_has_a_contract_description() -> None:
    assert set(contracts.CONTRACTS) == {"immigration_agent", "careers_agent"}
    assert all(c.description for c in contracts.CONTRACTS.values())
