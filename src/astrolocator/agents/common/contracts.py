"""The contract between the guide and its specialists: everything that crosses that line.

The guide owns the conversation. A specialist is handed one question, does its work with its
own tools, and hands back one typed result. This module is the only place that says what
those are, and it imports no ADK, so it holds for any transport: an in-process call in
tests, an A2A message to a server on this machine, an A2A message to another Lambda.

    request   one message whose text is the question (`task`), self-contained: the
              specialist sees nothing else of the conversation, and never any birth data
    result    one message whose text is a JSON `SpecialistResult`

The result is built by code, not by the model: the specialist's reply is rewritten into a
`SpecialistResult` whose `sources` are only URLs its own search actually returned
(`specialist.finalise_reply`), and `searched` says whether it searched at all.
"""

import re
from dataclasses import dataclass

from pydantic import BaseModel, Field, ValidationError

MAX_TASK_CHARS = 2000


class ContractError(Exception):
    """A request can't be built, or a message doesn't match its contract."""


@dataclass(frozen=True)
class Contract:
    name: str
    description: str  # what the specialist is for: its A2A agent card, and the guide's tool docs


CONTRACTS: dict[str, Contract] = {
    "immigration_agent": Contract(
        "immigration_agent",
        "Expert on travel, visas, border control, entry eligibility, length of stay and the "
        "rules for moving to and living in another country. Searches the web for current "
        "information. Ask it about a specific country, route or situation.",
    ),
    "careers_agent": Contract(
        "careers_agent",
        "Expert on career opportunities in a country, region or city for a given role or "
        "field: demand, employers, pay, and how people get hired there. Searches the web for "
        "current information. Ask it about a specific role and place.",
    ),
}


class SpecialistResult(BaseModel):
    answer: str = Field(description="The specialist's answer in Markdown, without a sources list.")
    sources: list[str] = Field(
        default_factory=list, description="URLs the answer drew on, all returned by its searches."
    )
    searched: bool = Field(
        default=True, description="False if the specialist answered without searching the web."
    )


def encode_request(task: str) -> str:
    task = task.strip()
    if not task:
        raise ContractError("the question is empty")
    return task[:MAX_TASK_CHARS]


def encode_result(result: SpecialistResult) -> str:
    return result.model_dump_json()


def decode_result(message: str) -> SpecialistResult:
    try:
        return SpecialistResult.model_validate_json(message)
    except ValidationError as exc:
        raise ContractError("the specialist's reply was not a result") from exc


_URL = re.compile(r"https?://[^\s<>)\]]+")
_SOURCES_HEADING = re.compile(r"^\W*sources?\W*$", re.IGNORECASE)


def split_sources(reply: str) -> tuple[str, list[str]]:
    """A reply's body, and the URLs of its trailing `Sources` list (empty if there is none)."""
    lines = reply.rstrip().splitlines()
    for i in range(len(lines) - 1, -1, -1):
        if _SOURCES_HEADING.match(lines[i]):
            urls = [u.rstrip(".,;") for u in _URL.findall("\n".join(lines[i + 1 :]))]
            return "\n".join(lines[:i]).rstrip(), list(dict.fromkeys(urls))
    return reply.strip(), []
