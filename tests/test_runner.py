import json
from pathlib import Path

import pytest

from model_bench.providers.base import Completion, Message, ProviderError, Usage
from model_bench.providers.fake import FakeProvider
from model_bench.runner import run_task
from model_bench.tasks import load_task

DATA = Path(__file__).parent / "data" / "tasks"
DOUBLE = load_task(DATA / "double")


class ScriptedProvider:
    """Returns a fixed sequence of completions and records the prompts it saw."""

    name = "scripted"

    def __init__(self, texts: list[str]) -> None:
        self.texts = list(texts)
        self.messages: list[list[Message]] = []

    def complete(self, *, model: str, messages: list[Message], timeout: float) -> Completion:
        del model, timeout
        self.messages.append(list(messages))
        text = self.texts.pop(0)
        return Completion(text=text, usage=Usage(input_tokens=10, output_tokens=4, cost_usd=0.01))


class BoomProvider:
    name = "boom"

    def complete(self, *, model: str, messages: list[Message], timeout: float) -> Completion:
        del model, messages, timeout
        raise ProviderError("connection refused")


def test_fake_provider_passes_double(tmp_path: Path):
    provider = FakeProvider(DATA)
    result = run_task(DOUBLE, provider, "fake", sandbox=tmp_path / "box")
    assert result.pass_at_1 is True
    assert result.passed is True
    assert len(result.attempts) == 1
    assert result.attempts[0].return_code == 0
    assert not (tmp_path / "box" / "solution").exists()
    assert "NotImplementedError" in (DATA / "double" / "starter" / "double.py").read_text(
        encoding="utf-8"
    )


def test_prompt_does_not_include_solution(tmp_path: Path):
    folder = tmp_path / "tasks" / "marked"
    _write_marked_task(folder)
    task = load_task(folder)
    provider = ScriptedProvider(
        [
            json.dumps(
                {
                    "files": [
                        {
                            "path": "mod.py",
                            "content": (
                                "SENTINEL_SOLUTION_ONLY = True\n\n"
                                "def value() -> int:\n"
                                "    return 1\n"
                            ),
                        }
                    ]
                }
            )
        ]
    )
    # The canned text happens to be the solution, but the prompt must not contain it beforehand.
    result = run_task(task, provider, "scripted", sandbox=tmp_path / "box")
    assert result.passed
    prompt = "\n".join(message.content for message in provider.messages[0])
    assert "Task-Id: marked" in prompt
    assert "SENTINEL_SOLUTION_ONLY" not in prompt
    assert "NotImplementedError" in prompt


def test_repair_recovers_and_pass_at_1_stays_false(tmp_path: Path):
    wrong = json.dumps({"files": [{"path": "double.py", "content": "def double(n: int) -> int:\n    return n\n"}]})
    right = json.dumps(
        {"files": [{"path": "double.py", "content": "def double(n: int) -> int:\n    return n * 2\n"}]}
    )
    provider = ScriptedProvider([wrong, right])
    result = run_task(DOUBLE, provider, "scripted", repairs=1, sandbox=tmp_path / "box")
    assert result.pass_at_1 is False
    assert result.passed is True
    assert len(result.attempts) == 2
    assert len(provider.messages) == 2
    feedback = provider.messages[1][-1].content
    assert "Task-Id: double" in feedback
    assert "tests failed" in feedback.lower() or "The tests failed" in feedback
    assert result.input_tokens() == 20
    assert result.output_tokens() == 8
    assert result.cost_usd() == pytest.approx(0.02)


def test_without_repairs_a_wrong_answer_fails(tmp_path: Path):
    wrong = json.dumps({"files": [{"path": "double.py", "content": "def double(n: int) -> int:\n    return n\n"}]})
    provider = ScriptedProvider([wrong, "should not be called"])
    result = run_task(DOUBLE, provider, "scripted", repairs=0, sandbox=tmp_path / "box")
    assert result.pass_at_1 is False
    assert result.passed is False
    assert len(result.attempts) == 1
    assert provider.texts == ["should not be called"]


def test_diff_answer_is_applied_inside_sandbox(tmp_path: Path):
    diff = """\
--- a/double.py
+++ b/double.py
@@ -1,2 +1,2 @@
 def double(n: int) -> int:
-    raise NotImplementedError
+    return n * 2
"""
    provider = ScriptedProvider([diff])
    result = run_task(DOUBLE, provider, "scripted", sandbox=tmp_path / "box")
    assert result.passed is True
    assert "NotImplementedError" in (DATA / "double" / "starter" / "double.py").read_text(
        encoding="utf-8"
    )


def test_model_text_is_not_executed(tmp_path: Path):
    marker = tmp_path / "should-not-exist"
    payload = f"import os; os.system('touch {marker}')"
    provider = ScriptedProvider([payload])
    result = run_task(DOUBLE, provider, "scripted", sandbox=tmp_path / "box")
    assert result.passed is False
    assert result.attempts[0].error
    assert not marker.exists()
    written = (tmp_path / "box" / "double.py").read_text(encoding="utf-8")
    assert "NotImplementedError" in written
    assert "os.system" not in written


def test_provider_error_is_a_failed_attempt(tmp_path: Path):
    result = run_task(DOUBLE, BoomProvider(), "none", repairs=0, sandbox=tmp_path / "box")
    assert result.passed is False
    assert "connection refused" in (result.attempts[0].error or "")


def test_timeout_fails_the_attempt(tmp_path: Path):
    folder = tmp_path / "tasks" / "sleepy"
    (folder / "starter").mkdir(parents=True)
    (folder / "starter" / "mod.py").write_text("x = 1\n", encoding="utf-8")
    (folder / "tests").mkdir()
    (folder / "tests" / "test_sleep.py").write_text("def test_sleep():\n    assert True\n", encoding="utf-8")
    (folder / "prompt.md").write_text("Leave the file alone.\n", encoding="utf-8")
    (folder / "task.toml").write_text(
        'id = "sleepy"\n'
        'timeout_seconds = 5\n'
        'test_command = ["python", "-c", "import time; time.sleep(30)"]\n',
        encoding="utf-8",
    )
    task = load_task(folder)
    provider = ScriptedProvider([json.dumps({"files": []})])
    result = run_task(task, provider, "scripted", timeout=0.3, sandbox=tmp_path / "box")
    assert result.passed is False
    assert result.attempts[0].timed_out is True


def _write_marked_task(folder: Path) -> None:
    (folder / "starter").mkdir(parents=True)
    (folder / "starter" / "mod.py").write_text(
        "def value() -> int:\n    raise NotImplementedError\n",
        encoding="utf-8",
    )
    (folder / "solution").mkdir()
    (folder / "solution" / "mod.py").write_text(
        "SENTINEL_SOLUTION_ONLY = True\n\ndef value() -> int:\n    return 1\n",
        encoding="utf-8",
    )
    (folder / "tests").mkdir()
    (folder / "tests" / "test_mod.py").write_text(
        "from mod import value\n\ndef test_value():\n    assert value() == 1\n",
        encoding="utf-8",
    )
    (folder / "prompt.md").write_text("Implement value() so it returns 1.\n", encoding="utf-8")
    (folder / "task.toml").write_text(
        'id = "marked"\ntest_command = ["python", "-m", "pytest", "-q", "tests"]\n',
        encoding="utf-8",
    )
