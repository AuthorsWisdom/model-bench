"""The provider interface every backend implements."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class ProviderError(RuntimeError):
    """A provider failed before producing a usable completion."""


@dataclass(frozen=True)
class Message:
    """One turn. `role` is `system`, `user`, or `assistant`."""

    role: str
    content: str


@dataclass(frozen=True)
class Usage:
    """Token counts and an optional dollar cost reported by the API.

    `cost_usd` is set only when the provider response includes a cost.
    A missing cost stays `None`; callers may estimate one from configured rates.
    """

    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None


@dataclass(frozen=True)
class Completion:
    """Text returned by a model, plus whatever usage the API sent back."""

    text: str
    usage: Usage = field(default_factory=Usage)


class Provider(Protocol):
    """Ask a named model to complete a conversation.

    Implementations must not write files or spawn the model output.
    The runner is the only component that applies a completion.
    """

    name: str

    def complete(
        self,
        *,
        model: str,
        messages: list[Message],
        timeout: float,
    ) -> Completion:
        """Return the model's text. Raise ProviderError on a transport or API failure."""
