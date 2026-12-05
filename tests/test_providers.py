"""HTTP providers are exercised with urllib mocked. Nothing here calls the network."""

import io
import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from model_bench.providers.anthropic import API_VERSION, AnthropicProvider
from model_bench.providers.base import Message, ProviderError
from model_bench.providers.openai import OpenAIProvider
from model_bench.providers.registry import ProviderSkip, build_provider
from model_bench.providers.xai import XAIProvider

KEY = "test-key-not-a-real-secret"
MESSAGES = [
    Message(role="system", content="Reply with JSON only."),
    Message(role="user", content="Task-Id: double\nWrite the function."),
    Message(role="assistant", content='{"files": []}'),
    Message(role="user", content="Task-Id: double\nThe tests failed."),
]


class _Response:
    def __init__(self, payload: dict) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args) -> bool:
        return False


def _capture(monkeypatch, payload: dict):
    seen: dict = {}

    def urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["timeout"] = timeout
        seen["headers"] = {name.lower(): value for name, value in request.header_items()}
        seen["body"] = json.loads(request.data.decode("utf-8"))
        return _Response(payload)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return seen


def test_xai_responses_request_and_api_cost(monkeypatch):
    seen = _capture(
        monkeypatch,
        {
            "status": "completed",
            "output": [
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": '{"files": []}'}],
                }
            ],
            "usage": {
                "input_tokens": 32,
                "output_tokens": 9,
                "cost_in_usd_ticks": 2_500_000_000,
            },
        },
    )
    completion = XAIProvider(KEY, input_usd_per_million=2.0, output_usd_per_million=6.0).complete(
        model="grok-4.7",
        messages=MESSAGES,
        timeout=12,
    )
    assert seen["url"] == "https://api.x.ai/v1/responses"
    assert seen["timeout"] == 12
    assert seen["headers"]["authorization"] == f"Bearer {KEY}"
    body = seen["body"]
    assert body["model"] == "grok-4.7"
    assert body["store"] is False
    assert body["search_parameters"] == {"mode": "off"}
    assert body["instructions"] == "Reply with JSON only."
    assert [turn["role"] for turn in body["input"]] == ["user", "assistant", "user"]
    assert "temperature" not in body
    assert KEY not in json.dumps(body)
    assert completion.text == '{"files": []}'
    assert completion.usage.input_tokens == 32
    assert completion.usage.output_tokens == 9
    # 2_500_000_000 ticks / 10_000_000_000 ticks per dollar. API cost wins over the rate estimate.
    assert completion.usage.cost_usd == pytest.approx(0.25)
    assert completion.usage.cost_source == "api"


def test_xai_estimates_cost_when_the_api_omits_it(monkeypatch):
    _capture(
        monkeypatch,
        {
            "output_text": "hello",
            "usage": {"input_tokens": 1_000, "output_tokens": 500},
        },
    )
    completion = XAIProvider("k", input_usd_per_million=2.0, output_usd_per_million=6.0).complete(
        model="grok-4.6",
        messages=[Message("user", "hi")],
        timeout=5,
    )
    assert completion.text == "hello"
    # 1000 * $2 + 500 * $6 per million tokens.
    assert completion.usage.cost_usd == pytest.approx(0.005)
    assert completion.usage.cost_source == "estimate"


def test_openai_responses_request_passes_the_model_through(monkeypatch):
    seen = _capture(
        monkeypatch,
        {
            "output": [
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": "done"}],
                }
            ],
            "usage": {"input_tokens": 8, "output_tokens": 2},
        },
    )
    completion = OpenAIProvider(KEY, input_usd_per_million=2.0, output_usd_per_million=10.0).complete(
        model="gpt-6.2-sol",
        messages=MESSAGES,
        timeout=9,
    )
    assert seen["url"] == "https://api.openai.com/v1/responses"
    assert seen["headers"]["authorization"] == f"Bearer {KEY}"
    body = seen["body"]
    assert body["model"] == "gpt-6.2-sol"
    assert body["store"] is False
    assert "temperature" not in body
    assert "tools" not in body
    assert [item["role"] for item in body["input"]] == ["developer", "user", "assistant", "user"]
    assert body["input"][0]["content"] == "Reply with JSON only."
    assert KEY not in json.dumps(body)
    assert completion.text == "done"
    assert completion.usage.cost_source == "estimate"
    assert completion.usage.cost_usd == pytest.approx((8 * 2 + 2 * 10) / 1_000_000)


def test_anthropic_messages_request_skips_thinking_blocks(monkeypatch):
    seen = _capture(
        monkeypatch,
        {
            "content": [
                {"type": "thinking", "thinking": "internal"},
                {"type": "text", "text": '{"files": []}'},
            ],
            "usage": {
                "input_tokens": 10,
                "cache_creation_input_tokens": 4,
                "cache_read_input_tokens": 6,
                "output_tokens": 3,
            },
        },
    )
    completion = AnthropicProvider(KEY, input_usd_per_million=2.0, output_usd_per_million=10.0).complete(
        model="claude-sonnet-5-5",
        messages=MESSAGES,
        timeout=7,
    )
    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    assert seen["headers"]["x-api-key"] == KEY
    assert seen["headers"]["anthropic-version"] == API_VERSION
    body = seen["body"]
    assert body["model"] == "claude-sonnet-5-5"
    assert body["max_tokens"] == 16384
    assert body["system"] == "Reply with JSON only."
    assert [turn["role"] for turn in body["messages"]] == ["user", "assistant", "user"]
    assert "temperature" not in body
    assert KEY not in json.dumps(body)
    assert completion.text == '{"files": []}'
    assert "internal" not in completion.text
    assert completion.usage.input_tokens == 20
    assert completion.usage.output_tokens == 3
    assert completion.usage.cost_source == "estimate"


def test_http_error_does_not_include_the_api_key(monkeypatch):
    def urlopen(request, timeout):
        del request, timeout
        raise urllib.error.HTTPError(
            "https://api.x.ai/v1/responses",
            401,
            "Unauthorized",
            {},
            io.BytesIO(b'{"error":"unauthorized"}'),
        )

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(ProviderError) as caught:
        XAIProvider(KEY).complete(model="grok-4.7", messages=[Message("user", "hi")], timeout=5)
    message = str(caught.value)
    assert "HTTP 401" in message
    assert KEY not in message


def test_empty_model_text_is_an_error(monkeypatch):
    _capture(monkeypatch, {"output": [], "status": "incomplete"})
    with pytest.raises(ProviderError, match="no output text"):
        OpenAIProvider(KEY).complete(model="gpt-6.2-sol", messages=[Message("user", "hi")], timeout=5)


def test_registry_skips_a_blank_key(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("OPENAI_API_KEY", "   ")
    with pytest.raises(ProviderSkip) as caught:
        build_provider("openai", tasks_dir=tmp_path)
    assert caught.value.env_var == "OPENAI_API_KEY"
    assert "test-key" not in str(caught.value)


def test_registry_rejects_an_unknown_provider(tmp_path: Path):
    with pytest.raises(ValueError, match="unknown provider"):
        build_provider("cohere", tasks_dir=tmp_path)


def test_fake_provider_needs_no_key(tmp_path: Path):
    provider = build_provider("fake", tasks_dir=tmp_path)
    assert provider.name == "fake"
