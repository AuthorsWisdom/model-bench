"""xAI Grok through the Responses API.

Checked against the docs on 2026-12-05:

* Endpoint: ``POST https://api.x.ai/v1/responses``
  https://docs.x.ai/developers/rest-api-reference/inference/responses
* Auth: ``Authorization: Bearer $XAI_API_KEY``
* Flagship model id for code: ``grok-4.7``
  https://docs.x.ai/developers/models

Chat Completions is documented as legacy. This client uses Responses.
``store`` is false so prompts are not kept for later retrieval.
``search_parameters.mode`` is ``off`` so a coding task does not call live search.
Temperature is omitted; sampling stays at the model's default.
The model id is whatever the config names. It is not rewritten.
"""

from __future__ import annotations

from model_bench.providers.base import Completion, Message, apply_cost_estimate
from model_bench.providers.http_util import post_json
from model_bench.providers.messages import split_messages
from model_bench.providers.responses_api import output_text, usage_from_payload

API_URL = "https://api.x.ai/v1/responses"
DEFAULT_MAX_OUTPUT_TOKENS = 16384


class XAIProvider:
    """Grok via ``POST /v1/responses``."""

    name = "xai"

    def __init__(
        self,
        api_key: str,
        *,
        input_usd_per_million: float | None = None,
        output_usd_per_million: float | None = None,
        max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
    ) -> None:
        if not api_key:
            raise ValueError("xAI provider requires an API key")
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
            "input": turns,
            "store": False,
            "max_output_tokens": self._max_output_tokens,
            "search_parameters": {"mode": "off"},
        }
        if system:
            payload["instructions"] = system
        body = post_json(
            API_URL,
            {"Authorization": f"Bearer {self._api_key}"},
            payload,
            timeout,
        )
        usage = apply_cost_estimate(usage_from_payload(body), self._input_rate, self._output_rate)
        return Completion(text=output_text(body), usage=usage)
