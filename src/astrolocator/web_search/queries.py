"""Running a model's search queries: the part of a search tool every agent shares.

Each agent's own `search_web` tool (its name, description and arguments are what its model
sees) calls `run_queries` to do the work and return a result the model can read.
"""

import asyncio
from typing import Any

from astrolocator.web_search.base import SearchError, WebSearchProvider

SNIPPET_CHARS = 700


async def run_queries(
    provider: WebSearchProvider,
    queries: list[str],
    *,
    max_queries: int,
    max_results: int,
) -> dict[str, Any]:
    """Search each query concurrently. Never raises: a failed query reports its own error, so
    one bad query doesn't lose the others."""
    cleaned = list(dict.fromkeys(q.strip() for q in queries if q and q.strip()))
    if not cleaned:
        return {"error": "No search queries given."}
    used, skipped = cleaned[:max_queries], cleaned[max_queries:]

    async def one(query: str) -> dict[str, Any]:
        try:
            results = await provider.search(query, max_results)
        except SearchError as exc:
            return {"query": query, "error": f"search failed: {exc}", "results": []}
        return {
            "query": query,
            "results": [
                {
                    "title": r.title,
                    "url": r.url,
                    "published_date": r.published_date,
                    "snippet": r.content[:SNIPPET_CHARS],
                }
                for r in results
            ],
        }

    out: dict[str, Any] = {"searches": list(await asyncio.gather(*(one(q) for q in used)))}
    if skipped:
        out["not_searched"] = skipped
        out["note"] = f"At most {max_queries} queries per call; the rest were not searched."
    return out
