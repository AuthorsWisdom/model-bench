import json
from pathlib import Path

import pytest

from model_bench.cli import main
from model_bench.report import DISCLAIMER, build_document, render_html, render_markdown, write_reports
from model_bench.results import AttemptRecord, TaskResult

DATA = Path(__file__).parent / "data" / "tasks"


def _attempt(**overrides) -> AttemptRecord:
    fields = dict(
        number=1,
        passed=True,
        timed_out=False,
        return_code=0,
        stdout="",
        stderr="",
        error=None,
        input_tokens=None,
        output_tokens=None,
        cost_usd=None,
        cost_source=None,
        wall_seconds=0.2,
    )
    fields.update(overrides)
    return AttemptRecord(**fields)


def _result(task_id: str, *, pass_at_1: bool, passed: bool, attempts: list[AttemptRecord]) -> TaskResult:
    return TaskResult(
        task_id=task_id,
        provider="example",
        model="solver|<script>",
        pass_at_1=pass_at_1,
        passed=passed,
        attempts=attempts,
        wall_seconds=sum(attempt.wall_seconds for attempt in attempts),
    )


def test_summary_counts_pass_at_1_separately_from_repairs():
    results = [
        _result(
            "alpha",
            pass_at_1=False,
            passed=True,
            attempts=[
                _attempt(number=1, passed=False, return_code=1, input_tokens=10, output_tokens=4, cost_usd=0.01, cost_source="estimate"),
                _attempt(number=2, passed=True, input_tokens=12, output_tokens=5, cost_usd=0.02, cost_source="api"),
            ],
        ),
        _result(
            "beta",
            pass_at_1=False,
            passed=False,
            attempts=[_attempt(number=1, passed=False, return_code=1, wall_seconds=1.5)],
        ),
    ]
    document = build_document(results, repairs=1, created_at="2026-12-05T00:00:00+00:00")
    assert document["disclaimer"] == DISCLAIMER
    summary = document["models"][0]
    assert summary["tasks"] == 2
    assert summary["pass_at_1"] == 0
    assert summary["passed"] == 1
    assert summary["pass_at_1_rate"] == 0
    assert summary["pass_rate"] == 0.5
    assert summary["input_tokens"] == 22
    assert summary["output_tokens"] == 9
    assert summary["cost_usd"] == pytest.approx(0.03)
    assert summary["cost_sources"] == ["estimate", "api"]
    assert summary["wall_seconds"] == 1.9

    markdown = render_markdown(document)
    assert "not a published leaderboard" in markdown
    assert "| example | solver\\|<script> | 2 | 0/2 | 1/2 | 0.0% | 50.0% |" in markdown
    assert "alpha" in markdown

    page = render_html(document)
    body = page.split("</style>", 1)[-1]
    assert "not a published leaderboard" in body
    assert "<script" not in body.lower()
    assert "solver|&lt;script&gt;" in body
    assert 'src="http' not in page


def test_html_has_no_script_tags(tmp_path: Path):
    document = build_document([], repairs=0, created_at="2026-12-05T00:00:00+00:00")
    paths = write_reports(tmp_path, document)
    text = paths[2].read_text(encoding="utf-8")
    assert "<script" not in text.lower()
    loaded = json.loads(paths[1].read_text(encoding="utf-8"))
    assert loaded["models"] == []
    assert loaded["disclaimer"] == DISCLAIMER


def test_cli_writes_three_report_files(tmp_path: Path, capsys):
    output = tmp_path / "out"
    status = main(
        [
            "run",
            "--tasks-dir",
            str(DATA),
            "--provider",
            "fake",
            "--model",
            "fake",
            "--output",
            str(output),
        ]
    )
    assert status == 0
    markdown = (output / "report.md").read_text(encoding="utf-8")
    payload = json.loads((output / "report.json").read_text(encoding="utf-8"))
    page = (output / "report.html").read_text(encoding="utf-8")
    for text in (markdown, page, payload["disclaimer"]):
        assert "not a published leaderboard" in text
    assert payload["models"][0]["provider"] == "fake"
    assert payload["models"][0]["pass_rate"] == 1
    assert payload["models"][0]["pass_at_1_rate"] == 1
    captured = capsys.readouterr().out
    assert f"wrote {output / 'report.md'}" in captured
    assert f"wrote {output / 'report.json'}" in captured
    assert f"wrote {output / 'report.html'}" in captured
