"""Parse a Responses API body.

xAI and OpenAI both return text on `output[].content[]` items of type
`output_text`. xAI also reports a dollar cost on the usage object.
"""

from __future__ import annotations

from model_bench.providers.base import ProviderError, Usage
from model_bench.providers.http_util import as_int

# Documented on the xAI Responses reference: 10_000_000_000 ticks in one US dollar.
_XAI_TICKS_PER_USD = 10_000_000_000


def output_text(payload: dict) -> str:
    """Concatenate assistant text. Ignores reasoning and tool items."""

    direct = payload.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct
    chunks: list[str] = []
    output = payload.get("output")
    if isinstance(output, list):
        for item in output:
            if not isinstance(item, dict):
                continue
            if item.get("type") not in {None, "message"}:
                continue
            content = item.get("content")
            if isinstance(content, str):
                chunks.append(content)
                continue
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") not in {"output_text", "text"}:
                    continue
                text = block.get("text")
                if isinstance(text, str):
                    chunks.append(text)
    text = "".join(chunks).strip()
    if text:
        return text
    status = payload.get("status")
    error = payload.get("error")
    raise ProviderError(f"response had no output text (status={status}, error={error})")


def usage_from_payload(payload: dict) -> Usage:
    """Read token counts, and an xAI cost when the body includes one."""

    usage = payload.get("usage")
    if not isinstance(usage, dict):
        return Usage()
    cost, source = _api_cost(usage)
    return Usage(
        input_tokens=as_int(usage.get("input_tokens")),
        output_tokens=as_int(usage.get("output_tokens")),
        cost_usd=cost,
        cost_source=source,
    )


def _api_cost(usage: dict) -> tuple[float | None, str | None]:
    ticks = as_int(usage.get("cost_in_usd_ticks"))
    if ticks is not None:
        return ticks / _XAI_TICKS_PER_USD, "api"
    nano = as_int(usage.get("cost_in_nano_usd"))
    if nano is not None:
        return nano / 1_000_000_000, "api"
    return None, None
