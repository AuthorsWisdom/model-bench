"""Run one model against one task inside a throwaway sandbox.

Each attempt starts from the starter files. The model's files are written
under the sandbox, the task's tests are copied on top, and the test command
runs with that directory as its working directory. A failed attempt can be
sent back to the model up to ``repairs`` times. Model text is never executed
on its own and never written outside the sandbox.
"""

from __future__ import annotations

import time
from pathlib import Path

from model_bench.parse import OutputError, files_from_model
from model_bench.providers.base import Completion, Message, Provider, ProviderError
from model_bench.results import AttemptRecord, TaskResult
from model_bench.sandbox import (
    SandboxError,
    overlay_tests,
    reset_workspace,
    run_tests,
    write_file,
)
from model_bench.tasks import Task

_SYSTEM = """You are completing a coding task in a sandbox.
Reply with only a JSON object, no markdown, in this exact shape:
{"files":[{"path":"relative/path.py","content":"the full file contents"}]}
Paths are relative to the project root. Send the full contents of every file you change.
Do not include a tests directory.
A unified diff is also accepted, but the JSON file set is preferred.
"""

_FEEDBACK_LIMIT = 8_000


def run_task(
    task: Task,
    provider: Provider,
    model: str,
    *,
    repairs: int = 0,
    timeout: float | None = None,
    sandbox: Path,
) -> TaskResult:
    """Run `task` with `provider`/`model`. `sandbox` is created and replaced here."""

    if repairs < 0:
        raise ValueError("repairs must be zero or greater")
    limit = task.timeout_seconds if timeout is None else timeout
    if limit <= 0:
        raise ValueError("timeout must be positive")

    starter_listing = _starter_listing(task.starter_dir)
    messages: list[Message] = [
        Message(role="system", content=_SYSTEM),
        Message(role="user", content=_initial_user(task, starter_listing)),
    ]
    attempts: list[AttemptRecord] = []
    started = time.perf_counter()
    for number in range(1, repairs + 2):
        attempt, completion_text = _one_attempt(
            task=task,
            provider=provider,
            model=model,
            messages=messages,
            sandbox=sandbox,
            timeout=limit,
            number=number,
        )
        attempts.append(attempt)
        if attempt.passed or number == repairs + 1:
            break
        messages.append(Message(role="assistant", content=completion_text or "(empty response)"))
        messages.append(Message(role="user", content=_repair_user(task, attempt)))

    return TaskResult(
        task_id=task.id,
        provider=provider.name,
        model=model,
        pass_at_1=attempts[0].passed,
        passed=attempts[-1].passed,
        attempts=attempts,
        wall_seconds=time.perf_counter() - started,
    )


def _one_attempt(
    *,
    task: Task,
    provider: Provider,
    model: str,
    messages: list[Message],
    sandbox: Path,
    timeout: float,
    number: int,
) -> tuple[AttemptRecord, str]:
    started = time.perf_counter()
    completion: Completion | None = None
    try:
        reset_workspace(task.starter_dir, sandbox)
        completion = provider.complete(model=model, messages=messages, timeout=timeout)
        writes = files_from_model(completion.text, sandbox)
        for item in writes:
            write_file(sandbox, item.path, item.content)
        overlay_tests(task.tests_dir, sandbox)
        output = run_tests(sandbox, task.test_command, timeout)
    except ProviderError as exc:
        return (
            _failed_attempt(number, started, error=_clip(str(exc)), completion=completion),
            "",
        )
    except (OutputError, SandboxError) as exc:
        return (
            _failed_attempt(number, started, error=_clip(str(exc)), completion=completion),
            completion.text if completion else "",
        )

    return (
        AttemptRecord(
            number=number,
            passed=output.passed,
            timed_out=output.timed_out,
            return_code=output.return_code,
            stdout=_clip(output.stdout),
            stderr=_clip(output.stderr),
            error=None,
            input_tokens=_usage_attr(completion, "input_tokens"),
            output_tokens=_usage_attr(completion, "output_tokens"),
            cost_usd=_usage_attr(completion, "cost_usd"),
            cost_source=_usage_attr(completion, "cost_source"),
            wall_seconds=time.perf_counter() - started,
        ),
        completion.text,
    )


def _failed_attempt(
    number: int,
    started: float,
    *,
    error: str,
    completion: Completion | None,
) -> AttemptRecord:
    return AttemptRecord(
        number=number,
        passed=False,
        timed_out=False,
        return_code=None,
        stdout="",
        stderr="",
        error=error,
        input_tokens=_usage_attr(completion, "input_tokens"),
        output_tokens=_usage_attr(completion, "output_tokens"),
        cost_usd=_usage_attr(completion, "cost_usd"),
        cost_source=_usage_attr(completion, "cost_source"),
        wall_seconds=time.perf_counter() - started,
    )


def _usage_attr(completion: Completion | None, name: str):
    if completion is None:
        return None
    return getattr(completion.usage, name)


def _initial_user(task: Task, listing: str) -> str:
    return (
        f"Task-Id: {task.id}\n"
        f"Title: {task.title}\n\n"
        f"{task.prompt}\n\n"
        "Starter files:\n"
        f"{listing}"
    )


def _repair_user(task: Task, attempt: AttemptRecord) -> str:
    if attempt.error:
        detail = f"The previous response could not be applied.\n{attempt.error}\n"
    elif attempt.timed_out:
        detail = "The tests timed out.\n"
    else:
        detail = (
            "The tests failed.\n"
            f"return code: {attempt.return_code}\n"
            f"stdout:\n{attempt.stdout}\n"
            f"stderr:\n{attempt.stderr}\n"
        )
    return (
        f"Task-Id: {task.id}\n"
        f"{detail}\n"
        "The sandbox was reset to the starter files. "
        "Send a corrected JSON file set for the whole solution."
    )


def _starter_listing(starter_dir: Path) -> str:
    chunks: list[str] = []
    files = [
        path
        for path in sorted(starter_dir.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts and not path.is_symlink()
    ]
    if not files:
        return "(none)"
    for path in files:
        relative = path.relative_to(starter_dir).as_posix()
        content = path.read_text(encoding="utf-8")
        chunks.append(f"### {relative}\n```\n{content.rstrip()}\n```")
    return "\n\n".join(chunks)


def _clip(text: str) -> str:
    if len(text) <= _FEEDBACK_LIMIT:
        return text
    omitted = len(text) - _FEEDBACK_LIMIT
    return text[:_FEEDBACK_LIMIT] + f"\n...[truncated {omitted} characters]"
