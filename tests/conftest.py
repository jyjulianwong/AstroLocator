import pytest


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    """Async tests run on asyncio only (anyio's pytest plugin would otherwise add trio)."""
    return "asyncio"
