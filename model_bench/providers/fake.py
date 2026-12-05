"""Offline provider that returns the task's checked-in solution files.

The runner puts `Task-Id: <id>` on every user message. This provider reads
`<tasks_dir>/<id>/solution/` and answers with those files as JSON. It never
touches the network. Tasks without a solution directory produce an empty
file list so the attempt fails the tests.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from model_bench.providers.base import Completion, Message, Usage

_TASK_ID = re.compile(r"^Task-Id:\s*(\S+)\s*$", re.MULTILINE)


class FakeProvider:
    """Canned solutions for tests and for trying the harness with no API key."""

    name = "fake"

    def __init__(self, tasks_dir: Path) -> None:
        self.tasks_dir = Path(tasks_dir)

    def complete(
        self,
        *,
        model: str,
        messages: list[Message],
        timeout: float,
    ) -> Completion:
        del model, timeout
        task_id = _latest_task_id(messages)
        files = _solution_files(self.tasks_dir / task_id / "solution")
        payload = {"files": [{"path": path, "content": content} for path, content in files]}
        return Completion(text=json.dumps(payload), usage=Usage())


def _latest_task_id(messages: list[Message]) -> str:
    for message in reversed(messages):
        if message.role != "user":
            continue
        match = _TASK_ID.search(message.content)
        if match:
            return match.group(1)
    raise ValueError("fake provider did not find a Task-Id line in the prompt")


def _solution_files(solution_dir: Path) -> list[tuple[str, str]]:
    if not solution_dir.is_dir():
        return []
    files: list[tuple[str, str]] = []
    for path in sorted(solution_dir.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts:
            continue
        relative = path.relative_to(solution_dir).as_posix()
        files.append((relative, path.read_text(encoding="utf-8")))
    return files
