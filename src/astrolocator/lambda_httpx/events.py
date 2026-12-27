"""An `httpx.Request` as an API Gateway v2 event, and the function's reply as an `httpx.Response`."""

import base64
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx

_TEXT_TYPES = ("text/", "application/json", "application/xml", "application/x-www-form-urlencoded")


def _is_text(content_type: str) -> bool:
    return content_type.lower().startswith(_TEXT_TYPES)


def build_event(request: httpx.Request, body: bytes) -> dict[str, Any]:
    url = request.url
    headers: dict[str, str] = {}
    for key, value in request.headers.multi_items():
        key = key.lower()
        headers[key] = f"{headers[key]},{value}" if key in headers else value
    cookies = [c.strip() for c in headers.pop("cookie", "").split(";") if c.strip()]
    query = {k: ",".join(url.params.get_list(k)) for k in url.params}
    is_base64 = bool(body) and not _is_text(headers.get("content-type", ""))
    now = datetime.now(UTC)
    event: dict[str, Any] = {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": url.path or "/",
        "rawQueryString": url.query.decode(),
        "headers": headers,
        "requestContext": {
            "accountId": "lambda-httpx",
            "apiId": "lambda-httpx",
            "domainName": url.host,
            "domainPrefix": url.host,
            "http": {
                "method": request.method,
                "path": url.path or "/",
                "protocol": "HTTP/1.1",
                "sourceIp": "127.0.0.1",
                "userAgent": headers.get("user-agent", ""),
            },
            "requestId": uuid4().hex,
            "routeKey": "$default",
            "stage": "$default",
            "time": now.strftime("%d/%b/%Y:%H:%M:%S +0000"),
            "timeEpoch": int(time.time() * 1000),
        },
        "body": base64.b64encode(body).decode() if is_base64 else body.decode(),
        "isBase64Encoded": is_base64,
    }
    if query:
        event["queryStringParameters"] = query
    if cookies:
        event["cookies"] = cookies
    return event


def build_response(payload: Mapping[str, Any], request: httpx.Request) -> httpx.Response:
    """The Lambda's reply. A reply that isn't an HTTP response (no `statusCode`) is a 502."""
    if "statusCode" not in payload:
        return httpx.Response(
            502, content=b"the function did not return an HTTP response", request=request
        )
    headers = [
        (k, str(v))
        for k, v in (payload.get("headers") or {}).items()
        if k.lower() not in ("content-length", "transfer-encoding")  # httpx sets its own
    ]
    headers += [("set-cookie", cookie) for cookie in payload.get("cookies") or []]
    body = payload.get("body") or ""
    content = base64.b64decode(body) if payload.get("isBase64Encoded") else str(body).encode()
    return httpx.Response(
        int(payload["statusCode"]), headers=headers, content=content, request=request
    )
