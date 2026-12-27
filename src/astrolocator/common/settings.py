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
    chat_max_output_tokens: int = 1200
    chat_max_message_chars: int = 1000
    chat_max_history_messages: int = 16
    # Cloudflare Turnstile secret; empty disables the check (local development).
    turnstile_secret: str = ""


def get_settings() -> Settings:
    return Settings()
