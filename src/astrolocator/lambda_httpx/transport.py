import asyncio
import json
from typing import Any, Protocol

import httpx

from astrolocator.lambda_httpx.events import build_event, build_response
from astrolocator.lambda_httpx.urls import HOST_SUFFIX, LAMBDA_SCHEME, function_name


class LambdaClient(Protocol):
    """The part of boto3's Lambda client used here."""

    def invoke(self, **kwargs: Any) -> dict[str, Any]: ...


class LambdaTransport(httpx.AsyncBaseTransport):
    """Sends each request to the function its `lambda://` host names, with `lambda:Invoke`.

    Failures map onto `httpx`'s own: an invoke that can't be made (no permission, no such
    function, throttled) is `httpx.ConnectError`; a call that outlasts the request's read
    timeout is `httpx.ReadTimeout`; a function that crashes or returns something that isn't an
    HTTP response is a 502. The invoke runs in a worker thread, which a timeout abandons rather
    than stops: the function's own timeout is what ends it.
    """

    def __init__(self, client: LambdaClient | None = None, region: str | None = None) -> None:
        self._client = client
        self._region = region

    def _lambda(self) -> LambdaClient:
        if self._client is None:
            try:
                import boto3
            except ImportError as exc:
                raise RuntimeError(
                    "lambda:// URLs need boto3 (it is in the Lambda runtime)"
                ) from exc
            self._client = boto3.client("lambda", region_name=self._region)
        return self._client

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        name = function_name(request.url)
        event = build_event(request, await request.aread())
        timeout = (request.extensions.get("timeout") or {}).get("read")
        try:
            reply = await asyncio.wait_for(
                asyncio.to_thread(
                    self._lambda().invoke,
                    FunctionName=name,
                    InvocationType="RequestResponse",
                    Payload=json.dumps(event).encode(),
                ),
                timeout=timeout,
            )
        except TimeoutError as exc:
            raise httpx.ReadTimeout(f"{name} did not reply in {timeout}s", request=request) from exc
        except Exception as exc:  # botocore's ClientError, BotoCoreError, or a stub's
            raise httpx.ConnectError(f"invoking {name} failed: {exc}", request=request) from exc
        payload = reply["Payload"].read()
        if reply.get("FunctionError"):
            return httpx.Response(502, content=payload, request=request)
        try:
            data = json.loads(payload)
        except ValueError:
            return httpx.Response(
                502, content=b"the function's reply was not JSON", request=request
            )
        return build_response(data if isinstance(data, dict) else {}, request)


def mounts(transport: LambdaTransport) -> dict[str, httpx.AsyncBaseTransport]:
    """For `httpx.AsyncClient(mounts=...)`: both URL forms go to `transport`."""
    return {f"{LAMBDA_SCHEME}://": transport, f"all://*{HOST_SUFFIX}": transport}
