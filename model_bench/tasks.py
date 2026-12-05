"""Load a task directory.

A task is a folder:

    tasks/<id>/
      task.toml      optional metadata and the test command
      prompt.md      instructions shown to the model
      starter/       files copied into the sandbox before the model runs
      tests/         copied in after the model writes, so they cannot be replaced
      solution/      optional files the offline fake provider returns

`solution/` is never copied into the sandbox and never added to the prompt.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

_ID = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
# `python` is resolved to the interpreter running model-bench. See sandbox.run_tests.
DEFAULT_TEST_COMMAND = ("python", "-m", "pytest", "-q", "tests")
DEFAULT_TIMEOUT_SECONDS = 30.0


class TaskLoadError(ValueError):
    """A task folder is missing a required piece or has a bad task.toml."""


@dataclass(frozen=True)
class Task:
    """One coding task on disk."""

    id: str
    title: str
    prompt: str
    root: Path
    starter_dir: Path
    tests_dir: Path
    solution_dir: Path | None
    test_command: tuple[str, ...]
    timeout_seconds: float


def load_tasks(tasks_dir: Path, only: list[str] | None = None) -> list[Task]:
    """Load every task under `tasks_dir`, or just the requested ids, sorted by id."""

    root = Path(tasks_dir)
    if not root.is_dir():
        raise TaskLoadError(f"tasks directory does not exist: {root}")
    wanted = set(only) if only else None
    tasks: list[Task] = []
    for child in sorted(path for path in root.iterdir() if path.is_dir()):
        if child.name.startswith(".") or child.name == "__pycache__":
            continue
        task = load_task(child)
        if wanted is not None and task.id not in wanted:
            continue
        tasks.append(task)
    if wanted is not None:
        found = {task.id for task in tasks}
        missing = [task_id for task_id in only or [] if task_id not in found]
        if missing:
            raise TaskLoadError(f"unknown task id(s): {', '.join(missing)}")
    return tasks


def load_task(folder: Path) -> Task:
    """Load one task folder. The folder name is the id unless task.toml sets one."""

    folder = Path(folder)
    meta_path = folder / "task.toml"
    meta: dict = {}
    if meta_path.is_file():
        with meta_path.open("rb") as handle:
            loaded = tomllib.load(handle)
        if not isinstance(loaded, dict):
            raise TaskLoadError(f"{meta_path} must be a table")
        meta = loaded

    task_id = str(meta.get("id") or folder.name)
    if not _ID.fullmatch(task_id):
        raise TaskLoadError(
            f"{folder}: task id {task_id!r} must match {_ID.pattern}"
        )

    prompt_name = str(meta.get("prompt") or "prompt.md")
    prompt_path = folder / prompt_name
    if not prompt_path.is_file():
        raise TaskLoadError(f"{folder}: missing prompt file {prompt_name}")
    prompt = prompt_path.read_text(encoding="utf-8")

    starter = folder / "starter"
    tests = folder / "tests"
    if not starter.is_dir():
        raise TaskLoadError(f"{folder}: missing starter/ directory")
    if not tests.is_dir():
        raise TaskLoadError(f"{folder}: missing tests/ directory")

    command = _test_command(meta.get("test_command"), folder)
    timeout = _timeout(meta.get("timeout_seconds"), folder)
    title = str(meta.get("title") or task_id)
    solution = folder / "solution"
    return Task(
        id=task_id,
        title=title,
        prompt=prompt.strip(),
        root=folder,
        starter_dir=starter,
        tests_dir=tests,
        solution_dir=solution if solution.is_dir() else None,
        test_command=command,
        timeout_seconds=timeout,
    )


def _test_command(value, folder: Path) -> tuple[str, ...]:
    if value is None:
        return DEFAULT_TEST_COMMAND
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(part, str) and part for part in value)
    ):
        raise TaskLoadError(
            f"{folder}: test_command must be a non-empty list of strings"
        )
    return tuple(value)


def _timeout(value, folder: Path) -> float:
    if value is None:
        return DEFAULT_TIMEOUT_SECONDS
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise TaskLoadError(f"{folder}: timeout_seconds must be a positive number")
    return float(value)
