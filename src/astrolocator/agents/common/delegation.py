"""Delegation: the guide's side of the contract.

The guide's model sees one tool per specialist, `immigration_agent(task)` and
`careers_agent(task)`: a question in, a short sourced answer out. Behind each, code does:

    1. encode_request    question      -> one message         (contracts.py)
    2. transport.call    message       -> reply message       (here: how it travels)
    3. decode_result     reply message -> typed result        (contracts.py)
    4. on_result         result        -> the guide's evidence (a callback from the guide)

Only step 2 is about *where* a specialist runs. `Transport` is that seam. `AdkTransport` runs
each specialist as an ADK agent through `AgentTool`'s nested runner: tests hand it local
`LlmAgent`s, and `build_transport` hands it a `RemoteA2aAgent` per specialist, which talks to
the specialist's A2A server (`servers/specialists/a2a.py`) at its `ASTRO_A2A_SERVER_URLS` entry.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from google.adk.agents.base_agent import BaseAgent
from google.adk.tools.agent_tool import AgentTool
from google.adk.tools.tool_context import ToolContext

from astrolocator.agents.common import contracts
from astrolocator.agents.common.contracts import Contract, ContractError, SpecialistResult
from astrolocator.common.settings import Settings
from astrolocator.lambda_httpx import LAMBDA_SCHEME, LambdaTransport, https_url, mounts

logger = logging.getLogger(__name__)


class Transport(Protocol):
    """Carries one request message to a specialist and brings its reply message back."""

    @property
    def names(self) -> list[str]:
        """The specialists this transport can reach."""
        ...

    async def call(self, name: str, request: str, tool_context: ToolContext) -> str: ...


class AdkTransport:
    """Runs `agents[name]` with the request as its message, and returns its final message."""

    def __init__(self, agents: dict[str, BaseAgent]) -> None:
        self.agents = agents

    @property
    def names(self) -> list[str]:
        return list(self.agents)

    async def call(self, name: str, request: str, tool_context: ToolContext) -> str:
        reply = await AgentTool(self.agents[name]).run_async(
            args={"request": request}, tool_context=tool_context
        )
        return reply if isinstance(reply, str) else str(reply)


def remote_agent(contract: Contract, url: str, settings: Settings | None = None) -> BaseAgent:
    """The specialist as an A2A server's agent at `url`: `http(s)://host:port` for a server,
    `lambda://function-name` for a Lambda function, invoked directly with `lambda:Invoke`
    through `lambda_httpx`. ADK fetches a card only from an https URL (or http on loopback), so the
    Lambda is addressed as `https://function-name.lambda`, which the transport recognises (and the
    function's card says the same: `servers/specialists/main.py`)."""
    import httpx
    from a2a.client import ClientConfig, ClientFactory
    from a2a.utils.constants import AGENT_CARD_WELL_KNOWN_PATH
    from google.adk.a2a import agent as a2a_agent

    settings = settings or Settings()
    client: httpx.AsyncClient | None = None
    factory: Any = None
    if url.startswith(f"{LAMBDA_SCHEME}://"):
        # A call takes as long as the specialist's whole answer, since Lambda replies once.
        client = httpx.AsyncClient(
            mounts=mounts(LambdaTransport(region=settings.aws_region)),
            timeout=httpx.Timeout(settings.delegation_timeout_seconds + 5),
        )
        # One JSON reply (`message/send`), not an event stream: a Lambda can't stream to the
        # guide, and a stream buffered whole leaves SSE tasks behind in a warm container.
        factory = ClientFactory(ClientConfig(httpx_client=client, streaming=False))

    remote: Any = a2a_agent.RemoteA2aAgent  # loaded lazily: needs the a2a extra
    agent: BaseAgent = remote(
        name=contract.name,
        description=contract.description,
        agent_card=f"{https_url(url).rstrip('/')}{AGENT_CARD_WELL_KNOWN_PATH}",
        httpx_client=client,
        a2a_client_factory=factory,
    )
    return agent


def build_transport(settings: Settings) -> AdkTransport | None:
    """A transport to every specialist in `ASTRO_A2A_SERVER_URLS`; None if there are none."""
    urls = settings.a2a_urls
    if unknown := set(urls) - set(contracts.CONTRACTS):
        raise ValueError(
            f"ASTRO_A2A_SERVER_URLS names {sorted(unknown)}; "
            f"specialists are {sorted(contracts.CONTRACTS)}"
        )
    if not urls:
        return None
    return AdkTransport(
        {name: remote_agent(contracts.CONTRACTS[name], url, settings) for name, url in urls.items()}
    )


OnCall = Callable[[str], None]
OnResult = Callable[[str, SpecialistResult], dict[str, Any]]
DelegateTool = Callable[..., Awaitable[dict[str, Any]]]


def delegate_tool(
    contract: Contract,
    transport: Transport,
    settings: Settings,
    on_call: OnCall,
    on_result: OnResult,
) -> DelegateTool:
    """The guide's tool for one specialist. It never raises: a slow, down or confused specialist
    is an `error` the guide's model can explain, not a failed turn."""

    async def delegate(task: str, tool_context: ToolContext) -> dict[str, Any]:
        on_call(contract.name)
        try:
            request = contracts.encode_request(task)
            reply = await asyncio.wait_for(
                transport.call(contract.name, request, tool_context),
                timeout=settings.delegation_timeout_seconds,
            )
            result = contracts.decode_result(reply)
        except ContractError as exc:
            return {"error": str(exc)}
        except TimeoutError:
            logger.warning("specialist timed out", extra={"data": {"name": contract.name}})
            return {"error": f"{contract.name} did not answer in time."}
        except Exception:
            logger.exception("specialist failed", extra={"data": {"name": contract.name}})
            return {"error": f"{contract.name} is unavailable right now."}
        payload: dict[str, Any] = {
            "answer": result.answer,
            "sources": result.sources,
            **on_result(contract.name, result),
        }
        if not result.searched:
            payload["warning"] = (
                "This answer was not based on a web search, so it may be out of date. Say so."
            )
        return payload

    delegate.__name__ = contract.name
    delegate.__doc__ = f"""{contract.description}

    Args:
        task: The question, in a sentence or two. The specialist sees nothing else of the
            conversation, so make it self-contained: name the country or city, the role, and
            the person's nationality if they said it. Never include birth details.
    """
    return delegate


def delegation_tools(
    settings: Settings, transport: Transport, on_call: OnCall, on_result: OnResult
) -> list[DelegateTool]:
    return [
        delegate_tool(contracts.CONTRACTS[name], transport, settings, on_call, on_result)
        for name in transport.names
    ]
