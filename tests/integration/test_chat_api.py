from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from astrolocator.common.settings import Settings, get_settings
from astrolocator.servers.agent import turnstile
from astrolocator.servers.agent.app import app
from astrolocator.servers.agent.routes import get_chat_model
from tests.agents.fakes import ScriptedLlm
from tests.integration.test_api import BIRTH

SECRET_PLACE = str(BIRTH["place_name"])


def scripted(*steps: Any) -> ScriptedLlm:
    return ScriptedLlm(script=list(steps), position=0, seen=[])


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(app, client=("81.2.69.142", 50000))
    app.dependency_overrides.clear()


def use(model: ScriptedLlm, **settings: Any) -> None:
    app.dependency_overrides[get_chat_model] = lambda: model
    app.dependency_overrides[get_settings] = lambda: Settings(**settings)


def body(message: str = "Tell me about Paris", **extra: Any) -> dict[str, Any]:
    return {"birth": BIRTH, "message": message, **extra}


def test_a_chat_turn(client: TestClient) -> None:
    use(
        scripted(
            ("analyse_city", lambda _: {"city": "Paris"}),
            lambda result: "Paris has a mix of influences; see the details panel.",
        )
    )
    response = client.post("/agent/v1/chat", json=body())
    assert response.status_code == 200
    data = response.json()
    assert data["grounded"] is True and "Paris" in data["reply"]
    assert data["evidence"] == [] and data["a2ui"] == []


def test_cards_come_back_as_a2ui(client: TestClient) -> None:
    use(
        scripted(
            ("show_recommendations", lambda _: {"goal": "love", "limit": 3}),
            "Here are your top places for love, in the card.",
        )
    )
    data: dict[str, Any] = client.post("/agent/v1/chat", json=body("Best places for love?")).json()
    assert any("createSurface" in m for m in data["a2ui"])


def test_the_model_never_sees_birth_details(client: TestClient) -> None:
    model = scripted(("get_chart_summary", lambda _: {}), "Here's an overview.")
    use(model)
    assert client.post("/agent/v1/chat", json=body("Overview please")).status_code == 200
    everything = " ".join(text for turn in model.seen for text in turn)
    assert SECRET_PLACE not in everything and "2000-11-04" not in everything
    assert "1.2833" not in everything


def test_birth_errors_are_reported_like_everywhere_else(client: TestClient) -> None:
    use(scripted("unused"))
    bad = {**BIRTH, "birth_date": "1700-01-01"}
    response = client.post("/agent/v1/chat", json={"birth": bad, "message": "hi"})
    assert response.status_code == 422 and response.json()["detail"]["code"] == "date_out_of_range"


def test_message_limits(client: TestClient) -> None:
    use(scripted("unused"), chat_max_message_chars=20)
    assert (
        client.post("/agent/v1/chat", json=body("x" * 21)).json()["detail"]["code"]
        == "message_too_long"
    )
    assert client.post("/agent/v1/chat", json=body("")).status_code == 422
    assert (
        client.post(
            "/agent/v1/chat", json=body("ok", history=[{"role": "system", "text": "x"}])
        ).status_code
        == 422
    )


def test_missing_model_key_is_a_clean_503(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(
        gemini_api_key="", ssm_gemini_param=""
    )
    response = client.post("/agent/v1/chat", json=body())
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "assistant_not_configured"


def test_provider_failure_does_not_leak_details(client: TestClient) -> None:
    class Broken(ScriptedLlm):
        async def generate_content_async(self, llm_request, stream=False):  # type: ignore[no-untyped-def]
            raise RuntimeError("secret-key-sk-123 rate limited")
            yield  # pragma: no cover

    use(Broken(script=[], position=0, seen=[]))
    response = client.post("/agent/v1/chat", json=body())
    assert response.status_code == 502
    assert "sk-123" not in response.text


def test_timeout(client: TestClient) -> None:
    use(scripted("never"), chat_timeout_seconds=0.0001)
    assert client.post("/agent/v1/chat", json=body()).status_code == 504


def test_turnstile_is_enforced_when_a_secret_is_set(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use(scripted("Fine."), turnstile_secret="secret")
    assert client.post("/agent/v1/chat", json=body()).status_code == 403
    assert client.post("/agent/v1/chat", json=body(turnstile_token="bad")).status_code == 403

    async def accept(token: str | None, secret: str, client: Any = None) -> bool:
        return token == "good"

    monkeypatch.setattr(turnstile, "verify", accept)
    assert client.post("/agent/v1/chat", json=body(turnstile_token="good")).status_code == 200


@pytest.mark.anyio
async def test_turnstile_verify_logic() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"success": b"response=ok" in request.content})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        assert await turnstile.verify("anything", "", http) is True  # disabled
        assert await turnstile.verify(None, "s", http) is False
        assert await turnstile.verify("ok", "s", http) is True
        assert await turnstile.verify("no", "s", http) is False


def test_asking_for_an_export_shows_a_download_surface(client: TestClient) -> None:
    use(scripted(("download_report", lambda _: {}), "Tap the button to get your report."))
    data = client.post("/agent/v1/chat", json=body("Export my results")).json()
    assert "download" not in data
    events = [
        c["action"]["event"]
        for m in data["a2ui"]
        for c in m.get("updateComponents", {}).get("components", [])
        if c.get("component") == "Button"
    ]
    assert events == [{"name": "download_report", "context": {"include_birth_details": "false"}}]
