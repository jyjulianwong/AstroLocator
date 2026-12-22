from fastapi.testclient import TestClient

from astrolocator.common.settings import get_settings
from astrolocator.server.app import app


def test_health() -> None:
    response = TestClient(app, client=("81.2.69.142", 50000)).get("/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_settings_defaults() -> None:
    assert get_settings().aws_region == "eu-west-2"
