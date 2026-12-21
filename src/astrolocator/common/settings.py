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

    # server/ only. Comma-separated exact origins, no wildcards (same convention as
    # MRD and Investment-News-Analysis-AI). Empty means no cross-origin access.
    cors_allowed_origins: str = ""

    # Place search provider (Open-Meteo by default; see geo/geocode.py).
    geocoding_base_url: str = "https://geocoding-api.open-meteo.com/v1"


def get_settings() -> Settings:
    return Settings()
