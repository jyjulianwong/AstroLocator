from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for every AstroLocator deployable.

    Values are read from `ASTRO_`-prefixed environment variables, falling back to a
    git-ignored `.env` file for local development. Deployed Lambdas get the same
    names as function environment variables from Terraform; secrets are fetched from
    SSM at runtime by the caller, never stored here.
    """

    model_config = SettingsConfigDict(env_prefix="ASTRO_", env_file=".env", extra="ignore")

    aws_region: str = "eu-west-2"
    log_level: str = "INFO"

    # servers/ only. Comma-separated exact origins, no wildcards (same convention as
    # MRD and Investment-News-Analysis-AI). Empty means no cross-origin access.
    cors_allowed_origins: str = ""

    # Place search provider (Open-Meteo by default; see geo/geocode.py).
    geocoding_base_url: str = "https://geocoding-api.open-meteo.com/v1"

    # Assistant (src/astrolocator/agents/). Models are "<provider>/<model id>"; a bare name
    # means Gemini. Keys come from the environment locally and from SSM parameters (named
    # by the *_param settings) in the deployed Lambda.
    agent_model: str = "gemini/gemini-2.5-flash"
    gemini_api_key: str = ""
    openrouter_api_key: str = ""
    ssm_gemini_param: str = ""
    ssm_openrouter_param: str = ""
    # Bounds that keep a turn inside API Gateway's 30 s limit and cap cost per request.
    chat_timeout_seconds: float = 24.0
    chat_max_llm_calls: int = 8
    # Extra attempts after a reply fails the grounding guard, each fed the violations.
    chat_max_grounding_retries: int = 2
    chat_max_output_tokens: int = 1200
    chat_max_message_chars: int = 1000
    chat_max_history_messages: int = 16
    # Specialist agents (src/astrolocator/agents/immigration_agent, careers_agent) and the web
    # search behind them (src/astrolocator/web_search/). The key comes from the environment
    # locally and from the SSM parameter named by `ssm_tavily_param` in the deployed Lambdas.
    web_search_provider: str = "tavily"
    tavily_api_key: str = ""
    ssm_tavily_param: str = ""
    # Cost and latency caps for one specialist call: queries per search_web call, results per
    # query, and the specialist's reply length.
    specialist_max_searches: int = 3
    specialist_search_max_results: int = 5
    specialist_max_output_tokens: int = 1200
    # Where the guide finds its specialists (A2A): comma-separated `name=url`, for example
    # `immigration_agent=http://127.0.0.1:8301,careers_agent=http://127.0.0.1:8302`. A specialist
    # with no entry is not offered to the guide. The guide waits this long for each reply, which
    # must leave it time to write its own answer inside `chat_timeout_seconds`.
    a2a_server_urls: str = ""
    delegation_timeout_seconds: float = 14.0
    # Cloudflare Turnstile secret; empty disables the check (local development).
    turnstile_secret: str = ""

    @property
    def a2a_urls(self) -> dict[str, str]:
        """`a2a_server_urls` as {specialist name: URL}."""
        urls: dict[str, str] = {}
        for entry in self.a2a_server_urls.split(","):
            name, sep, url = entry.strip().partition("=")
            if sep and name.strip() and url.strip():
                urls[name.strip()] = url.strip()
        return urls


def get_settings() -> Settings:
    return Settings()
