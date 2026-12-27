from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    content: str
    published_date: str | None = None


class SearchError(RuntimeError):
    """The provider could not answer (auth, quota, rate limit, network). Not the same as
    "nothing found", which is an empty result list."""


class WebSearchProvider(ABC):
    """Adapter interface for a web search backend.

    Agent tools depend only on this, never on a concrete service. To support another search
    API, implement it in its own module and register it in `web_search.factory`.
    """

    name: str

    @abstractmethod
    async def search(self, query: str, max_results: int) -> list[SearchResult]:
        """Results for one query, best first. Raises `SearchError` on a provider failure."""
