"""Calls the calc Lambda handler from an unpacked build, with nothing else on the import path.

    uv run --no-project --python 3.12 python -I scripts/smoke_lambda_package.py build/package

Catches what the full development environment hides: a dependency's missing package metadata
(importlib.metadata reads *.dist-info at import time), a missing data file, a wrong platform
wheel. Runs on Linux x86_64 (the Lambda platform), so it works in CI, not on a Mac.
"""

import json
import sys

UK_IP = "81.2.69.142"
US_IP = "8.8.8.8"


def event(
    method: str, path: str, body: dict[str, object] | None = None, ip: str = UK_IP
) -> dict[str, object]:
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": path,
        "rawQueryString": "",
        "headers": {"content-type": "application/json"},
        "requestContext": {
            "http": {
                "method": method,
                "path": path,
                "sourceIp": ip,
                "protocol": "HTTP/1.1",
            },
            "stage": "$default",
            "requestId": "smoke",
            "domainName": "localhost",
            "time": "",
            "timeEpoch": 0,
            "accountId": "0",
            "apiId": "smoke",
        },
        "body": json.dumps(body) if body else None,
        "isBase64Encoded": False,
    }


def main(package_dir: str) -> int:
    sys.path.insert(0, package_dir)
    from astrolocator.servers.astrocartography.main import handler  # noqa: E402

    birth = {
        "birth_date": "2000-11-04",
        "birth_time": "17:03:00",
        "place_name": "Smoke test",
        "latitude": 1.2833,
        "longitude": 103.8508,
        "time_accuracy": "exact",
    }
    checks = [
        (
            "GET /astrocartography/v1/health",
            event("GET", "/astrocartography/v1/health"),
            lambda b: b["status"] == "ok",
        ),
        (
            "POST /astrocartography/v1/chart",
            event("POST", "/astrocartography/v1/chart", {"birth": birth}),
            lambda b: b["birth"]["timezone"] == "Asia/Singapore" and len(b["chart"]["lines"]) == 40,
        ),
        (
            "POST /astrocartography/v1/recommend",
            event(
                "POST",
                "/astrocartography/v1/recommend",
                {"birth": birth, "mode": "best", "objectives": ["career"], "limit": 1},
            ),
            lambda b: b["ranked"][0]["analysis"]["place"]["name"] != "",
        ),
    ]
    failed = 0
    refused = handler(event("GET", "/astrocartography/v1/framework", ip=US_IP), None)  # type: ignore[arg-type]
    good = refused["statusCode"] == 403
    print(
        f"{'ok  ' if good else 'FAIL'} GET /astrocartography/v1/framework from outside the UK -> {refused['statusCode']}"
    )
    failed += not good
    for name, request, ok in checks:
        response = handler(request, None)  # type: ignore[arg-type]
        body = json.loads(response["body"])
        good = response["statusCode"] == 200 and ok(body)
        print(f"{'ok  ' if good else 'FAIL'} {name} -> {response['statusCode']}")
        failed += not good
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "build/package"))
