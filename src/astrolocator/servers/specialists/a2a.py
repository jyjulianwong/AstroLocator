"""One specialist as an A2A server: the far side of `agents.common.delegation.remote_agent`.

    python -m astrolocator.servers.specialists immigration_agent --port 8301

serves the specialist's `LlmAgent` unchanged. The contract (`agents/common/contracts.py`) is
what is on the wire, so the specialist neither knows nor cares that A2A carries it. The guide
finds it by `ASTRO_A2A_SERVER_URLS=immigration_agent=http://127.0.0.1:8301`;
scripts/run-services.sh starts both.

Each A2A call is one stateless task: the request carries everything the specialist needs, and
its session lives only in this process's memory.
"""

import logging
from collections.abc import Callable

from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm

from astrolocator.agents.careers_agent.agent import build_agent as build_careers
from astrolocator.agents.common import providers
from astrolocator.agents.immigration_agent.agent import build_agent as build_immigration
from astrolocator.common.settings import Settings
from astrolocator.web_search.base import WebSearchProvider
from astrolocator.web_search.factory import build_web_search_provider

logger = logging.getLogger(__name__)

Build = Callable[[Settings, str | BaseLlm, WebSearchProvider], LlmAgent]
BUILDERS: dict[str, Build] = {
    "immigration_agent": build_immigration,
    "careers_agent": build_careers,
}
DEFAULT_PORTS = {"immigration_agent": 8301, "careers_agent": 8302}


def build_specialist(
    name: str, settings: Settings, model: str | BaseLlm, provider: WebSearchProvider
) -> LlmAgent:
    if name not in BUILDERS:
        raise ValueError(f"unknown specialist {name!r}; choose from {sorted(BUILDERS)}")
    return BUILDERS[name](settings, model, provider)


def create_app(
    name: str,
    settings: Settings,
    host: str,
    port: int,
    model: str | BaseLlm | None = None,
    provider: WebSearchProvider | None = None,
    protocol: str = "http",
) -> object:
    """The ASGI app serving specialist `name`, its agent card at `/.well-known/agent-card.json`.
    The card says where to call it: `{protocol}://{host}:{port}` (a Lambda says
    `https://<function name>.lambda`, which the guide's `lambda_httpx` transport understands).
    `model` and `provider` are for tests; by default both come from `settings`."""
    from google.adk.a2a.utils.agent_to_a2a import to_a2a

    agent = build_specialist(
        name,
        settings,
        model if model is not None else providers.build(settings),
        provider if provider is not None else build_web_search_provider(settings),
    )
    return to_a2a(agent, host=host, port=port, protocol=protocol)


def serve(name: str, settings: Settings, host: str, port: int) -> None:
    import uvicorn

    app = create_app(name, settings, host, port)
    logger.info("serving specialist", extra={"data": {"name": name, "host": host, "port": port}})
    uvicorn.run(app, host=host, port=port, log_level=settings.log_level.lower())  # type: ignore[arg-type]
