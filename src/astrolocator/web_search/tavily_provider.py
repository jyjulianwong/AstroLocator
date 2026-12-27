from typing import Any

from astrolocator.web_search.base import SearchError, SearchResult, WebSearchProvider


class TavilySearchProvider(WebSearchProvider):
    """Tavily, through its own async client. `basic` depth is one API credit per query."""

    name = "tavily"

    def __init__(
        self, api_key: str, search_depth: str = "basic", client: Any | None = None
    ) -> None:
        if client is None:
            from tavily import AsyncTavilyClient

            client = AsyncTavilyClient(api_key=api_key)
        self._client = client
        self._search_depth = search_depth

    async def search(self, query: str, max_results: int) -> list[SearchResult]:
        try:
            response = await self._client.search(
                query=query,
                max_results=max_results,
                search_depth=self._search_depth,
                topic="general",
            )
        except Exception as exc:  # the SDK raises its own and httpx's; callers need one type
            raise SearchError(f"{type(exc).__name__}: {exc}") from exc
        return [
            SearchResult(
                title=str(item.get("title") or ""),
                url=str(item.get("url") or ""),
                content=str(item.get("content") or ""),
                published_date=item.get("published_date"),
            )
            for item in response.get("results", [])
            if item.get("url")
        ]
