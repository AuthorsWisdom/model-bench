"""Split harness messages into a system prompt and chat turns.

Providers disagree about where the system prompt goes (xAI `instructions`,
OpenAI `developer` message, Anthropic `system`), so the split happens once.
"""

from __future__ import annotations

from model_bench.providers.base import Message, ProviderError


def split_messages(messages: list[Message]) -> tuple[str, list[dict[str, str]]]:
    """Return `(system_text, turns)` where each turn is `{role, content}`."""

    system_parts: list[str] = []
    turns: list[dict[str, str]] = []
    for message in messages:
        if message.role == "system":
            system_parts.append(message.content)
            continue
        if message.role not in {"user", "assistant"}:
            raise ProviderError(f"unsupported message role: {message.role}")
        turns.append({"role": message.role, "content": message.content})
    if not turns:
        raise ProviderError("provider request has no user message")
    return "\n\n".join(system_parts), turns
