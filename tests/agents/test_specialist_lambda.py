import pytest

from astrolocator.servers.specialists import main


def test_scheduled_pings_are_answered_without_building_the_agent() -> None:
    # No ASTRO_SPECIALIST_NAME, no keys: a warm-up ping must not need either.
    assert main.handler({"source": "aws.events"}, None) == {"warm": True}
    assert main._app is None


@pytest.mark.anyio
async def test_a_function_without_a_specialist_name_fails_its_request_clearly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ASTRO_SPECIALIST_NAME", raising=False)
    with pytest.raises(KeyError, match="ASTRO_SPECIALIST_NAME"):
        await main.app({"type": "http"}, None, None)  # type: ignore[arg-type]
