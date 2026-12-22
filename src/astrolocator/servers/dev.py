"""Local development only: both services on one port, split by path as API Gateway does.

uvicorn astrolocator.servers.dev:app
"""

from starlette.types import Receive, Scope, Send

from astrolocator.servers.agent.app import app as agent_app
from astrolocator.servers.astrocartography.app import app as astrocartography_app


async def app(scope: Scope, receive: Receive, send: Send) -> None:
    is_agent = scope["type"] == "http" and scope["path"].startswith("/agent/")
    await (agent_app if is_agent else astrocartography_app)(scope, receive, send)
