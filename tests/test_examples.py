"""The shipped tasks pass under the offline fake provider.

These are checks that the examples are well formed. They are not model scores.
"""

from pathlib import Path

from model_bench.providers.fake import FakeProvider
from model_bench.runner import run_task
from model_bench.tasks import load_tasks

ROOT = Path(__file__).parents[1]
TASKS = ROOT / "tasks"
EXAMPLE_REPORT = ROOT / "docs" / "example-report.md"
EXAMPLE_HTML = ROOT / "docs" / "example-report.html"
CI = ROOT / ".github" / "workflows" / "ci.yml"


def test_example_set_includes_the_retro_tasks():
    ids = [task.id for task in load_tasks(TASKS)]
    assert "gb-2bpp-tile" in ids
    assert "palette-quantize" in ids
    assert 6 <= len(ids) <= 10


def test_fake_provider_passes_every_example_task(tmp_path):
    tasks = load_tasks(TASKS)
    provider = FakeProvider(TASKS)
    for task in tasks:
        solution_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in sorted(task.solution_dir.rglob("*"))
            if path.is_file()
        )
        assert solution_text not in task.prompt
        result = run_task(task, provider, "fake", sandbox=tmp_path / task.id)
        assert result.pass_at_1, result.attempts[0].stderr or result.attempts[0].error
        assert result.passed


def test_checked_in_example_report_is_labeled_as_fiction():
    text = EXAMPLE_REPORT.read_text(encoding="utf-8")
    lowered = text.lower()
    assert "example output" in lowered
    assert "not a real benchmark" in lowered
    assert "placeholder" in lowered
    # Real configured model ids must not appear as if they were measured.
    assert "grok-4.7" not in text
    assert "claude-sonnet-5-5" not in text
    assert "gpt-6.2-sol" not in text
    html = EXAMPLE_HTML.read_text(encoding="utf-8").lower()
    assert "not a real benchmark" in html
    assert "fictional" in html


def test_ci_runs_pytest_without_api_keys():
    text = CI.read_text(encoding="utf-8")
    assert "pytest" in text
    for secret in ("XAI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        assert secret not in text
