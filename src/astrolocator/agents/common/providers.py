"""LLM providers: what a model string means and how to build it for ADK.

`ASTRO_AGENT_MODEL` is `<provider>/<model id>`:

    gemini/gemini-2.5-flash                  Gemini, native in ADK (a bare name works too)
    openrouter/anthropic/claude-sonnet-4.5   OpenRouter, through ADK's LiteLlm

Adding a provider LiteLLM supports is one entry in `PROVIDERS` and a key setting.
"""

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass

from google.adk.models.base_llm import BaseLlm
from google.adk.models.lite_llm import LiteLlm

from astrolocator.common.secrets import resolve_secret
from astrolocator.common.settings import Settings

AdkModel = str | BaseLlm


@dataclass(frozen=True)
class Provider:
    name: str
    key_setting: str  # Settings field holding the key
    ssm_setting: str  # Settings field naming the SSM parameter (deployed)
    build: Callable[[str, str], AdkModel]

    def api_key(self, settings: Settings) -> str:
        return resolve_secret(
            str(getattr(settings, self.key_setting, "") or ""),
            str(getattr(settings, self.ssm_setting, "") or ""),
            settings.aws_region,
        )

    @property
    def env_var(self) -> str:
        return f"ASTRO_{self.key_setting.upper()}"


def _gemini(model_id: str, api_key: str) -> AdkModel:
    # ADK's native Gemini path takes the model name; the key is read from GOOGLE_API_KEY.
    return model_id


def _litellm(prefix: str) -> Callable[[str, str], AdkModel]:
    def build(model_id: str, api_key: str) -> AdkModel:
        import litellm

        litellm.suppress_debug_info = True
        for name in ("LiteLLM", "LiteLLM Router", "LiteLLM Proxy", "litellm"):
            logging.getLogger(name).setLevel(logging.WARNING)
        return LiteLlm(model=f"{prefix}/{model_id}", api_key=api_key or None)

    return build


PROVIDERS: dict[str, Provider] = {
    "gemini": Provider("gemini", "gemini_api_key", "ssm_gemini_param", _gemini),
    "openrouter": Provider(
        "openrouter", "openrouter_api_key", "ssm_openrouter_param", _litellm("openrouter")
    ),
}
DEFAULT_PROVIDER = "gemini"


@dataclass(frozen=True)
class ModelRef:
    provider: Provider
    model_id: str


def parse(model: str) -> ModelRef:
    head, _, rest = model.partition("/")
    if rest and head in PROVIDERS:
        return ModelRef(PROVIDERS[head], rest)
    if rest:
        known = ", ".join(f"{p}/..." for p in PROVIDERS)
        raise ValueError(f"unknown model provider in {model!r}; use one of: {known}")
    return ModelRef(PROVIDERS[DEFAULT_PROVIDER], model)


def build(settings: Settings) -> AdkModel:
    """The ADK model for `settings.agent_model`, with its key exported where the SDK looks."""
    ref = parse(settings.agent_model)
    key = ref.provider.api_key(settings)
    if not key:
        raise MissingKeyError(f"{ref.provider.env_var} (or its SSM parameter) is not set")
    if ref.provider.name == "gemini" and not os.environ.get("GOOGLE_API_KEY"):
        os.environ["GOOGLE_API_KEY"] = key
    return ref.provider.build(ref.model_id, key)


class MissingKeyError(RuntimeError):
    """The configured model's API key isn't available."""
