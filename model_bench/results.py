"""Records produced by a run. Formatting lives elsewhere."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class AttemptRecord:
    """One prompt-and-test cycle inside a single task."""

    number: int
    passed: bool
    timed_out: bool
    return_code: int | None
    stdout: str
    stderr: str
    error: str | None
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: float | None
    cost_source: str | None
    wall_seconds: float


@dataclass
class TaskResult:
    """One model against one task, including any repair attempts."""

    task_id: str
    provider: str
    model: str
    pass_at_1: bool
    passed: bool
    attempts: list[AttemptRecord] = field(default_factory=list)
    wall_seconds: float = 0.0

    def input_tokens(self) -> int | None:
        return _sum_optional(attempt.input_tokens for attempt in self.attempts)

    def output_tokens(self) -> int | None:
        return _sum_optional(attempt.output_tokens for attempt in self.attempts)

    def cost_usd(self) -> float | None:
        return _sum_optional(attempt.cost_usd for attempt in self.attempts)


def _sum_optional(values) -> int | float | None:
    present = [value for value in values if value is not None]
    if not present:
        return None
    return sum(present)
