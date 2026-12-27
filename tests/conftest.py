import pytest


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    """Async tests run on asyncio only (anyio's pytest plugin would otherwise add trio)."""
    return "asyncio"


@pytest.fixture(autouse=True)
def no_specialists_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer's `.env` may point the guide at specialist servers (`ASTRO_A2A_SERVER_URLS`).
    Tests that want specialists pass them explicitly; the rest must not depend on that file."""
    monkeypatch.setenv("ASTRO_A2A_SERVER_URLS", "")
