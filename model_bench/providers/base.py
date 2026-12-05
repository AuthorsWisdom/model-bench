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
    """Token counts and an optional dollar cost.

    `cost_usd` comes from the API when the response includes a cost
    (`cost_source="api"`). Otherwise, when the API reports token counts and
    the config has per-million rates, the provider fills an estimate
    (`cost_source="estimate"`). Missing usage stays `None`.
    """

    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None
    cost_source: str | None = None


def apply_cost_estimate(
    usage: Usage,
    input_usd_per_million: float | None,
    output_usd_per_million: float | None,
) -> Usage:
    """Fill `cost_usd` from configured rates when the API did not return one."""

    if usage.cost_usd is not None:
        return usage
    if (
        usage.input_tokens is None
        or usage.output_tokens is None
        or input_usd_per_million is None
        or output_usd_per_million is None
    ):
        return usage
    cost = (
        usage.input_tokens * input_usd_per_million
        + usage.output_tokens * output_usd_per_million
    ) / 1_000_000
    return Usage(
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cost_usd=cost,
        cost_source="estimate",
    )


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
