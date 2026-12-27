"""An `httpx` transport that calls a Lambda function instead of opening a socket.

A request to `lambda://<function-name>/<path>` (or, for libraries that only fetch http URLs,
`https://<function-name>.lambda/<path>`) becomes an API Gateway HTTP API (payload
format 2.0) event, is sent with `lambda:Invoke`, and the function's reply becomes the
`httpx.Response`. Any ASGI app wrapped in Mangum answers it, so code that speaks HTTP (an A2A
client, for one) can reach a private Lambda with IAM as its only access control.

    client = httpx.AsyncClient(mounts=mounts(LambdaTransport()))
    await client.get("lambda://my-function/health")

This package imports nothing from AstroLocator. It needs `httpx`, and `boto3` (in the Lambda
runtime) unless you pass your own client. The response is read whole: an event stream arrives
complete, not incrementally.
"""

from astrolocator.lambda_httpx.transport import LambdaTransport, mounts
from astrolocator.lambda_httpx.urls import LAMBDA_SCHEME, function_name, https_url

__all__ = ["LAMBDA_SCHEME", "LambdaTransport", "function_name", "https_url", "mounts"]
