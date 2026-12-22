import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from astrolocator.servers.agent.app import app as agent_app
from astrolocator.servers.astrocartography.app import app as calc_app
from astrolocator.servers.common import restrictions

UK_IP = "81.2.69.142"
US_IP = "8.8.8.8"


def client(ip: str, app: FastAPI = calc_app) -> TestClient:
    return TestClient(app, client=(ip, 50000))


@pytest.mark.parametrize("ip", [UK_IP, "127.0.0.1", "192.168.1.20"])
def test_uk_and_local_addresses_are_let_through(ip: str) -> None:
    assert client(ip).get("/astrocartography/v1/framework").status_code == 200


@pytest.mark.parametrize("ip", [US_IP, "2001:4860:4860::8888", "not-an-ip"])
def test_other_and_unknown_addresses_are_refused(ip: str) -> None:
    response = client(ip).get("/astrocartography/v1/framework")
    assert response.status_code == 403
    assert response.json()["detail"] == {
        "restricted": True,
        "code": "region_blocked",
        "title": restrictions.REGION_BLOCKED.title,
        "message": restrictions.REGION_BLOCKED.message,
    }


@pytest.mark.parametrize(
    ("app", "path"), [(calc_app, "/astrocartography/v1/chart"), (agent_app, "/agent/v1/chat")]
)
def test_both_apps_refuse_before_reading_the_request(app: FastAPI, path: str) -> None:
    response = client(US_IP, app).post(path, json={})
    assert response.json()["detail"]["restricted"] is True


@pytest.mark.parametrize(
    ("app", "prefix"), [(calc_app, "/astrocartography/v1"), (agent_app, "/agent/v1")]
)
def test_health_is_open_to_everyone(app: FastAPI, prefix: str) -> None:
    assert client(US_IP, app).get(f"{prefix}/health").status_code == 200


def test_a_browser_gets_a_page() -> None:
    response = client(US_IP).get(
        "/astrocartography/v1/framework", headers={"Accept": "text/html,*/*"}
    )
    assert response.status_code == 403
    assert response.headers["content-type"].startswith("text/html")
    assert restrictions.REGION_BLOCKED.title in response.text


def test_a_forwarded_header_cannot_change_the_caller() -> None:
    response = client(US_IP).get(
        "/astrocartography/v1/framework", headers={"X-Forwarded-For": UK_IP}
    )
    assert response.status_code == 403


def test_the_client_origin_can_read_a_refusal() -> None:
    from fastapi.middleware.cors import CORSMiddleware

    origin = "https://astrolocator.jyjwong.com"
    app = FastAPI()
    restrictions.apply_restrictions(app)
    app.add_middleware(CORSMiddleware, allow_origins=[origin], allow_methods=["POST"])
    caller = client(US_IP, app)

    refused = caller.post("/v1/chart", headers={"Origin": origin})
    preflight = caller.options(
        "/v1/chart", headers={"Origin": origin, "Access-Control-Request-Method": "POST"}
    )

    assert refused.status_code == 403
    assert refused.headers["access-control-allow-origin"] == origin
    assert preflight.status_code == 200


def test_the_first_matching_rule_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    blocked = restrictions.Restriction("ip_blocked", "Blocked", "This address is blocked.")
    monkeypatch.setattr(restrictions, "RULES", (lambda ip: blocked, restrictions.georestriction))
    assert (
        client(UK_IP).get("/astrocartography/v1/framework").json()["detail"]["code"] == "ip_blocked"
    )
