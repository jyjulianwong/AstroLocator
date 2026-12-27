"""A specialist as a Lambda: one container image, one function per specialist.

The function's `ASTRO_SPECIALIST_NAME` picks the agent. The handler is the A2A app behind
Mangum, so the guide reaches it with `lambda:Invoke` (`astrolocator.lambda_httpx`), not
through API Gateway: it has no public route.

    CMD ["astrolocator.servers.specialists.main.handler"]
"""

import os
from typing import Any

from mangum import Mangum
from starlette.types import Receive, Scope, Send

from astrolocator.common.settings import get_settings
from astrolocator.lambda_httpx.urls import HOST_SUFFIX
from astrolocator.servers.common.lambda_handler import build_handler
from astrolocator.servers.specialists.a2a import create_app

_app: Any = None


async def app(scope: Scope, receive: Receive, send: Send) -> None:
    """The specialist's A2A app, built on first use: the model and search keys come from SSM,
    so a missing key fails a request with a clear error, not the function's start."""
    global _app
    if _app is None:
        name = os.environ["ASTRO_SPECIALIST_NAME"]
        function = os.environ.get("AWS_LAMBDA_FUNCTION_NAME", name)
        # The card tells the guide to call this function by name (see `lambda_httpx`).
        _app = create_app(
            name, get_settings(), host=f"{function}{HOST_SUFFIX}", port=443, protocol="https"
        )
    await _app(scope, receive, send)


handler = build_handler(Mangum(app), warm=lambda: None)
