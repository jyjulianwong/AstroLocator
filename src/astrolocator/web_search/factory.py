from astrolocator.common.secrets import resolve_secret
from astrolocator.common.settings import Settings
from astrolocator.web_search.base import WebSearchProvider
from astrolocator.web_search.tavily_provider import TavilySearchProvider


class MissingSearchKeyError(RuntimeError):
    """The search provider's API key isn't available."""


def build_web_search_provider(settings: Settings) -> WebSearchProvider:
    """The provider named by `settings.web_search_provider`, with its key resolved."""
    if settings.web_search_provider != "tavily":
        raise ValueError(
            f"unknown web search provider {settings.web_search_provider!r}; supported: tavily"
        )
    key = resolve_secret(settings.tavily_api_key, settings.ssm_tavily_param, settings.aws_region)
    if not key:
        raise MissingSearchKeyError("ASTRO_TAVILY_API_KEY (or its SSM parameter) is not set")
    return TavilySearchProvider(api_key=key)
