"""Small JSON POST helper shared by the HTTP providers.

Uses the standard library so the harness has no runtime dependencies.
API keys are sent as headers and are never included in ProviderError text.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from model_bench.providers.base import ProviderError


def post_json(
    url: str,
    headers: dict[str, str],
    payload: dict,
    timeout: float,
) -> dict:
    """POST `payload` as JSON and return the decoded object."""

    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise ProviderError(f"HTTP {exc.code} from {url}: {detail}") from None
    except urllib.error.URLError as exc:
        raise ProviderError(f"request to {url} failed: {exc.reason}") from None
    try:
        loaded = json.loads(raw)
    except json.JSONDecodeError:
        raise ProviderError(f"response from {url} was not JSON") from None
    if not isinstance(loaded, dict):
        raise ProviderError(f"response from {url} was not a JSON object")
    return loaded


def as_int(value: object) -> int | None:
    """Return `value` when it is an int. Bool is excluded (it is a subclass of int)."""

    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value
