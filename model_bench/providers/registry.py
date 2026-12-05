"""Build a provider from a name, or skip it when its API key is unset.

Keys are read only from the environment:

* ``XAI_API_KEY``
* ``ANTHROPIC_API_KEY``
* ``OPENAI_API_KEY``

The fake provider does not use a key. A missing or blank key skips that
provider. This module never prints the key.
"""

from __future__ import annotations

import os
from pathlib import Path

from model_bench.providers.anthropic import AnthropicProvider
from model_bench.providers.base import Provider
from model_bench.providers.fake import FakeProvider
from model_bench.providers.openai import OpenAIProvider
from model_bench.providers.xai import XAIProvider

ENV_VARS = {
    "xai": "XAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
}

PROVIDERS = ("xai", "anthropic", "openai", "fake")


class ProviderSkip(Exception):
    """The provider was named, and its API key is not set."""

    def __init__(self, provider: str, env_var: str) -> None:
        self.provider = provider
        self.env_var = env_var
        super().__init__(f"{provider} skipped: {env_var} is not set")


def build_provider(
    name: str,
    *,
    tasks_dir: Path,
    input_usd_per_million: float | None = None,
    output_usd_per_million: float | None = None,
    max_output_tokens: int | None = None,
) -> Provider:
    """Return a provider, or raise ProviderSkip / ValueError.

    ProviderSkip means "this one cannot run". ValueError means the name
    itself is not a provider this harness knows.
    """

    if name == "fake":
        return FakeProvider(tasks_dir)
    env_var = ENV_VARS.get(name)
    if env_var is None:
        known = ", ".join(PROVIDERS)
        raise ValueError(f"unknown provider {name!r}; expected one of: {known}")
    api_key = os.environ.get(env_var, "").strip()
    if not api_key:
        raise ProviderSkip(name, env_var)
    limits = {}
    if max_output_tokens is not None:
        limits["max_output_tokens"] = max_output_tokens
    rates = {
        "input_usd_per_million": input_usd_per_million,
        "output_usd_per_million": output_usd_per_million,
        **limits,
    }
    if name == "xai":
        return XAIProvider(api_key, **rates)
    if name == "anthropic":
        return AnthropicProvider(api_key, **rates)
    return OpenAIProvider(api_key, **rates)
