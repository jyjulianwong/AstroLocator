from typing import Any

import pytest

from astrolocator.common.settings import Settings
from astrolocator.web_search.base import SearchError, SearchResult
from astrolocator.web_search.factory import MissingSearchKeyError, build_web_search_provider
from astrolocator.web_search.queries import SNIPPET_CHARS, run_queries
from astrolocator.web_search.tavily_provider import TavilySearchProvider
from tests.agents.fakes import FakeSearchProvider

pytestmark = pytest.mark.anyio

HIT = SearchResult("UK visas", "https://www.gov.uk/visas", "x" * 2000, "2026-01-02")


async def test_queries_are_cleaned_capped_and_run_once_each() -> None:
    provider = FakeSearchProvider({"a": [HIT], "b": [HIT], "c": [HIT]})
    out = await run_queries(provider, [" a ", "a", "", "b", "c", "d"], max_queries=3, max_results=2)
    assert [s["query"] for s in out["searches"]] == ["a", "b", "c"]
    assert out["not_searched"] == ["d"] and "At most 3" in out["note"]
    assert provider.calls == [("a", 2), ("b", 2), ("c", 2)]


async def test_results_carry_url_date_and_a_truncated_snippet() -> None:
    out = await run_queries(FakeSearchProvider({"q": [HIT]}), ["q"], max_queries=3, max_results=5)
    [result] = out["searches"][0]["results"]
    assert result["url"] == "https://www.gov.uk/visas" and result["published_date"] == "2026-01-02"
    assert len(result["snippet"]) == SNIPPET_CHARS


async def test_one_failing_query_does_not_lose_the_others() -> None:
    provider = FakeSearchProvider({"ok": [HIT]})
    provider.fail_for.add("bad")
    out = await run_queries(provider, ["bad", "ok"], max_queries=3, max_results=5)
    bad, ok = out["searches"]
    assert "quota exceeded" in bad["error"] and bad["results"] == []
    assert len(ok["results"]) == 1


async def test_no_usable_query_is_an_error_for_the_model_not_an_exception() -> None:
    out = await run_queries(FakeSearchProvider(), ["  ", ""], max_queries=3, max_results=5)
    assert "error" in out


class FakeTavily:
    def __init__(self, response: dict[str, Any] | Exception) -> None:
        self.response = response
        self.kwargs: dict[str, Any] = {}

    async def search(self, **kwargs: Any) -> dict[str, Any]:
        self.kwargs = kwargs
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


async def test_tavily_maps_results_and_uses_basic_depth() -> None:
    client = FakeTavily(
        {
            "results": [
                {"title": "T", "url": "https://x.test", "content": "C", "published_date": "d"},
                {"title": "no url", "content": "dropped"},
            ]
        }
    )
    provider = TavilySearchProvider(api_key="k", client=client)
    assert await provider.search("q", 4) == [SearchResult("T", "https://x.test", "C", "d")]
    assert client.kwargs == {
        "query": "q",
        "max_results": 4,
        "search_depth": "basic",
        "topic": "general",
    }


async def test_tavily_failures_become_search_errors() -> None:
    provider = TavilySearchProvider(api_key="k", client=FakeTavily(RuntimeError("boom")))
    with pytest.raises(SearchError, match="boom"):
        await provider.search("q", 3)


def test_factory_needs_a_key_and_a_known_provider() -> None:
    with pytest.raises(MissingSearchKeyError):
        build_web_search_provider(Settings(tavily_api_key=""))
    with pytest.raises(ValueError, match="unknown web search provider"):
        build_web_search_provider(Settings(web_search_provider="bing", tavily_api_key="k"))
    assert build_web_search_provider(Settings(tavily_api_key="k")).name == "tavily"
