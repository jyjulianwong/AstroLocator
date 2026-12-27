import asyncio
import base64
import io
import json
import time
from collections.abc import Callable
from typing import Any, cast

import httpx
import pytest
from fastapi import FastAPI, Request, Response
from mangum import Mangum

from astrolocator.lambda_httpx import LambdaTransport, function_name, is_lambda_url, mounts
from astrolocator.lambda_httpx.events import build_event

pytestmark = pytest.mark.anyio

app = FastAPI()


@app.get("/echo")
def echo(request: Request, q: str = "") -> dict[str, Any]:
    return {"q": q, "tags": request.query_params.getlist("tag"), "ua": request.headers.get("x-a")}


@app.post("/json")
async def post_json(request: Request) -> dict[str, Any]:
    return {"got": await request.json(), "cookie": request.headers.get("cookie")}


@app.post("/bytes")
async def post_bytes(request: Request) -> Response:
    return Response(content=(await request.body())[::-1], media_type="application/octet-stream")


@app.get("/cookies")
def cookies(response: Response) -> dict[str, bool]:
    response.set_cookie("a", "1")
    response.set_cookie("b", "2")
    return {"ok": True}


class FakeLambda:
    """`lambda:Invoke` answered by a function in this process."""

    def __init__(self, function: Callable[[dict[str, Any]], Any]) -> None:
        self.function = function
        self.invoked: list[str] = []

    def invoke(self, **kwargs: Any) -> dict[str, Any]:
        self.invoked.append(kwargs["FunctionName"])
        assert kwargs["InvocationType"] == "RequestResponse"
        reply = self.function(json.loads(kwargs["Payload"]))
        return {"Payload": io.BytesIO(json.dumps(reply).encode())}


def client_for(function: Callable[[dict[str, Any]], Any]) -> tuple[httpx.AsyncClient, FakeLambda]:
    fake = FakeLambda(function)
    return httpx.AsyncClient(mounts=mounts(LambdaTransport(fake))), fake


def run_mangum(handler: Mangum, event: dict[str, Any]) -> Any:
    """What the Lambda runtime does: a Mangum handler runs on a thread that owns a loop."""
    asyncio.set_event_loop(asyncio.new_event_loop())
    return handler(event, cast(Any, None))


def asgi() -> tuple[httpx.AsyncClient, FakeLambda]:
    handler = Mangum(app, lifespan="off")
    return client_for(lambda event: run_mangum(handler, event))


def test_the_function_name_comes_from_the_host() -> None:
    assert function_name("https://my-func-1.lambda/a/b?x=1") == "my-func-1"
    assert function_name("https://my_func.lambda:443/a") == "my_func"
    with pytest.raises(ValueError, match="not a Lambda URL"):
        function_name("https://my-func.example.com/")
    with pytest.raises(ValueError, match="valid Lambda function name"):
        function_name("https://bad.name.lambda/")
    with pytest.raises(ValueError, match="valid Lambda function name"):
        function_name(f"https://{'a' * 64}.lambda/")


def test_only_lambda_hosts_are_lambda_urls() -> None:
    assert is_lambda_url("https://my-func.lambda")
    assert not is_lambda_url("http://127.0.0.1:8301")
    assert not is_lambda_url("https://example.com/.lambda")


async def test_a_host_that_is_not_mounted_never_reaches_a_function() -> None:
    client, fake = asgi()
    with pytest.raises(httpx.ConnectError):
        await client.get("https://definitely-not-mounted.invalid/")
    assert fake.invoked == []


async def test_get_with_query_and_headers_reaches_an_asgi_app() -> None:
    client, fake = asgi()
    response = await client.get(
        "https://my-func.lambda/echo?q=hi&tag=a&tag=b", headers={"x-a": "yes"}
    )
    assert response.status_code == 200
    assert response.json() == {"q": "hi", "tags": ["a", "b"], "ua": "yes"}
    assert fake.invoked == ["my-func"]


async def test_a_json_body_and_cookies_arrive_intact() -> None:
    client, _ = asgi()
    response = await client.post(
        "https://my-func.lambda/json", json={"n": [1, 2]}, headers={"cookie": "s=1; t=2"}
    )
    assert response.json() == {"got": {"n": [1, 2]}, "cookie": "s=1; t=2"}


async def test_binary_bodies_go_and_come_back_as_base64() -> None:
    seen: list[dict[str, Any]] = []
    handler = Mangum(app, lifespan="off")

    def function(event: dict[str, Any]) -> Any:
        seen.append(event)
        return run_mangum(handler, event)

    client, _ = client_for(function)
    response = await client.post("https://my-func.lambda/bytes", content=b"\x00\x01\xff")
    assert response.content == b"\xff\x01\x00"
    assert seen[0]["isBase64Encoded"] is True
    assert base64.b64decode(seen[0]["body"]) == b"\x00\x01\xff"


async def test_a_not_found_and_set_cookies_are_passed_through() -> None:
    client, _ = asgi()
    assert (await client.get("https://my-func.lambda/missing")).status_code == 404
    response = await client.get("https://my-func.lambda/cookies")
    assert set(response.cookies) == {"a", "b"}


def test_the_event_is_an_api_gateway_v2_event() -> None:
    request = httpx.Request("POST", "https://f.lambda/x/y?a=1&a=2", json={"k": 1})
    event = build_event(request, request.read())
    assert event["version"] == "2.0" and event["rawPath"] == "/x/y"
    assert event["rawQueryString"] == "a=1&a=2"
    assert event["queryStringParameters"] == {"a": "1,2"}
    assert event["requestContext"]["http"]["method"] == "POST"
    assert json.loads(event["body"]) == {"k": 1} and event["isBase64Encoded"] is False


async def test_a_failed_invoke_is_a_connect_error() -> None:
    def refuse(event: dict[str, Any]) -> Any:
        raise PermissionError("AccessDenied")

    client, _ = client_for(refuse)
    with pytest.raises(httpx.ConnectError, match="AccessDenied"):
        await client.get("https://my-func.lambda/")


async def test_a_slow_function_is_a_read_timeout() -> None:
    def slow(event: dict[str, Any]) -> Any:
        time.sleep(0.5)
        return {"statusCode": 200}

    client, _ = client_for(slow)
    with pytest.raises(httpx.ReadTimeout):
        await client.get("https://my-func.lambda/", timeout=0.05)


@pytest.mark.parametrize("reply", [{"warm": True}, "text", None])
async def test_a_reply_that_is_not_http_is_a_502(reply: Any) -> None:
    client, _ = client_for(lambda event: reply)
    assert (await client.get("https://my-func.lambda/")).status_code == 502


async def test_a_function_error_is_a_502_with_its_message() -> None:
    class Crashing(FakeLambda):
        def invoke(self, **kwargs: Any) -> dict[str, Any]:
            return {
                "FunctionError": "Unhandled",
                "Payload": io.BytesIO(b'{"errorMessage": "boom"}'),
            }

    client = httpx.AsyncClient(mounts=mounts(LambdaTransport(Crashing(lambda e: None))))
    response = await client.get("https://my-func.lambda/")
    assert response.status_code == 502 and b"boom" in response.content
