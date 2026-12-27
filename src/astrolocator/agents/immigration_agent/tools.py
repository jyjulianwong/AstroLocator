"""The Immigration Agent's tools: web search, local to this agent."""

from collections.abc import Awaitable, Callable
from typing import Any

from astrolocator.common.settings import Settings
from astrolocator.web_search.base import WebSearchProvider
from astrolocator.web_search.queries import run_queries


def build_tools(
    settings: Settings, provider: WebSearchProvider
) -> list[Callable[..., Awaitable[dict[str, Any]]]]:
    async def search_web(queries: list[str]) -> dict[str, Any]:
        """Search the web and return titles, URLs, dates and snippets for each query.

        Args:
            queries: One to three focused search queries (more are ignored). Make each
                self-contained: name the place and the topic, and include the current year.
        """
        return await run_queries(
            provider,
            queries,
            max_queries=settings.specialist_max_searches,
            max_results=settings.specialist_search_max_results,
        )

    return [search_web]
