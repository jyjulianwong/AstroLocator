import asyncio
import subprocess
import sys

import httpx
import pytest

from astrolocator.servers.dev import app as dev_app


def get(path: str) -> httpx.Response:
    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=dev_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path)

    return asyncio.run(request())


@pytest.mark.parametrize(
    ("prefix", "title"),
    [
        ("/astrocartography/v1", "AstroLocator Astrocartography API"),
        ("/agent/v1", "AstroLocator Agent API"),
    ],
)
def test_each_service_has_its_own_docs_and_health(prefix: str, title: str) -> None:
    assert get(f"{prefix}/health").json() == {"status": "ok"}
    assert get(f"{prefix}/docs").status_code == 200
    schema = get(f"{prefix}/openapi.json").json()
    assert schema["info"]["title"] == title
    assert all(path.startswith(f"{prefix}/") for path in schema["paths"])


@pytest.mark.parametrize(
    ("service", "forbidden"),
    [
        ("astrocartography", ("astrolocator.agents", "astrolocator.servers.agent", "google.adk")),
        ("agent", ("astrolocator.servers.astrocartography",)),
    ],
)
def test_services_do_not_import_each_other(service: str, forbidden: tuple[str, ...]) -> None:
    # A fresh interpreter: this one has already imported both.
    code = f"import sys, astrolocator.servers.{service}.main; print(*sys.modules)"
    loaded = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout.split()
    assert [m for m in loaded if m.startswith(forbidden)] == []
