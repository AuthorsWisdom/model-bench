"""Anthropic Claude through the Messages API.

Checked against the docs on 2026-12-05:

* Endpoint: ``POST https://api.anthropic.com/v1/messages``
  https://platform.claude.com/docs/en/api/http/messages
* Headers: ``x-api-key: $ANTHROPIC_API_KEY`` and
  ``anthropic-version: 2026-10-21``
  https://platform.claude.com/docs/en/api/getting-started
* A configured default in ``model-bench.toml`` is ``claude-sonnet-5-5``
  (active model id on the models overview). The client sends the configured
  id unchanged.

Temperature is omitted. The 2026-10-21 API rejects sampling parameters.
``max_tokens`` is required by the API. Thinking blocks are not treated as
the completion; only ``text`` blocks are returned to the runner.
Input tokens include cache creation and cache read, matching Anthropic's
description of total input.
"""

from __future__ import annotations

from model_bench.providers.base import Completion, Message, ProviderError, Usage, apply_cost_estimate
from model_bench.providers.http_util import as_int, post_json
from model_bench.providers.messages import split_messages

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2026-10-21"
DEFAULT_MAX_OUTPUT_TOKENS = 16384


class AnthropicProvider:
    """Claude via ``POST /v1/messages``."""

    name = "anthropic"

    def __init__(
        self,
        api_key: str,
        *,
        input_usd_per_million: float | None = None,
        output_usd_per_million: float | None = None,
        max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
    ) -> None:
        if not api_key:
            raise ValueError("Anthropic provider requires an API key")
        self._api_key = api_key
        self._input_rate = input_usd_per_million
        self._output_rate = output_usd_per_million
        self._max_output_tokens = max_output_tokens

    def complete(
        self,
        *,
        model: str,
        messages: list[Message],
        timeout: float,
    ) -> Completion:
        system, turns = split_messages(messages)
        payload: dict = {
            "model": model,
            "max_tokens": self._max_output_tokens,
            "messages": turns,
        }
        if system:
            payload["system"] = system
        body = post_json(
            API_URL,
            {
                "x-api-key": self._api_key,
                "anthropic-version": API_VERSION,
            },
            payload,
            timeout,
        )
        usage = apply_cost_estimate(self._usage(body), self._input_rate, self._output_rate)
        return Completion(text=self._text(body), usage=usage)

    @staticmethod
    def _text(payload: dict) -> str:
        content = payload.get("content")
        chunks: list[str] = []
        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict) or block.get("type") != "text":
                    continue
                text = block.get("text")
                if isinstance(text, str):
                    chunks.append(text)
        text = "".join(chunks).strip()
        if text:
            return text
        raise ProviderError(
            f"Anthropic response had no text block (stop_reason={payload.get('stop_reason')})"
        )

    @staticmethod
    def _usage(payload: dict) -> Usage:
        usage = payload.get("usage")
        if not isinstance(usage, dict):
            return Usage()
        base = as_int(usage.get("input_tokens"))
        if base is None:
            input_tokens = None
        else:
            created = as_int(usage.get("cache_creation_input_tokens")) or 0
            read = as_int(usage.get("cache_read_input_tokens")) or 0
            input_tokens = base + created + read
        return Usage(
            input_tokens=input_tokens,
            output_tokens=as_int(usage.get("output_tokens")),
        )
