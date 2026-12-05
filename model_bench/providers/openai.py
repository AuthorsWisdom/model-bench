"""OpenAI through the Responses API.

Checked against the docs on 2026-12-05:

* Endpoint: ``POST https://api.openai.com/v1/responses``
  https://developers.openai.com/api/docs/api-reference/responses/create
* Auth: ``Authorization: Bearer $OPENAI_API_KEY``
* Responses is the documented default for new projects. Chat Completions
  remains supported; this client uses Responses.
* Standing instructions go in a ``developer`` message, which is what the
  GPT-6.2 guide recommends so the prefix can be cached:
  https://developers.openai.com/api/docs/guides/latest-model
* A configured default in ``model-bench.toml`` is ``gpt-6.2-sol``
  (everyday coding, from the model selection guide). The client sends the
  configured id unchanged.

``store`` is false. Temperature is omitted because current reasoning models
reject it. No tools are sent, so the run cannot call web search.
"""

from __future__ import annotations

from model_bench.providers.base import Completion, Message, apply_cost_estimate
from model_bench.providers.http_util import post_json
from model_bench.providers.messages import split_messages
from model_bench.providers.responses_api import output_text, usage_from_payload

API_URL = "https://api.openai.com/v1/responses"
DEFAULT_MAX_OUTPUT_TOKENS = 16384


class OpenAIProvider:
    """OpenAI via ``POST /v1/responses``."""

    name = "openai"

    def __init__(
        self,
        api_key: str,
        *,
        input_usd_per_million: float | None = None,
        output_usd_per_million: float | None = None,
        max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
    ) -> None:
        if not api_key:
            raise ValueError("OpenAI provider requires an API key")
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
        input_items: list[dict[str, str]] = []
        if system:
            input_items.append({"role": "developer", "content": system})
        input_items.extend(turns)
        payload = {
            "model": model,
            "input": input_items,
            "store": False,
            "max_output_tokens": self._max_output_tokens,
        }
        body = post_json(
            API_URL,
            {"Authorization": f"Bearer {self._api_key}"},
            payload,
            timeout,
        )
        usage = apply_cost_estimate(usage_from_payload(body), self._input_rate, self._output_rate)
        return Completion(text=output_text(body), usage=usage)
