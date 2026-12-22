from typing import Any

from astrolocator.servers.common.lambda_handler import build_handler


def test_scheduled_pings_are_answered_without_touching_the_app() -> None:
    calls: list[Any] = []

    def http(event: Any, context: Any) -> dict[str, int]:
        calls.append(event)
        return {"statusCode": 200}

    handler = build_handler(http)
    assert handler({"source": "aws.events", "detail-type": "Scheduled Event"}, None) == {
        "warm": True
    }
    assert calls == []


def test_everything_else_goes_to_the_http_handler() -> None:
    handler = build_handler(lambda event, context: {"statusCode": 200, "echo": event["rawPath"]})
    assert handler({"rawPath": "/agent/v1/health"}, None) == {
        "statusCode": 200,
        "echo": "/agent/v1/health",
    }


def test_a_failing_warm_up_does_not_stop_the_function(monkeypatch: Any) -> None:
    import astrolocator.servers.common.lambda_handler as module

    def boom() -> None:
        raise RuntimeError("no kernel")

    monkeypatch.setattr(module, "warm_up", boom)
    handler = module.build_handler(lambda event, context: {"statusCode": 204})
    assert handler({"rawPath": "/"}, None) == {"statusCode": 204}
