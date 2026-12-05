"""Write one run as Markdown, JSON, and a single static HTML file.

Every format starts with the same disclaimer: a report describes that run
only. It is not a leaderboard.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from model_bench import __version__
from model_bench.results import AttemptRecord, TaskResult

DISCLAIMER = (
    "This report is the output of one local run. "
    "It is not a published leaderboard and it does not describe models beyond the rows below."
)


@dataclass(frozen=True)
class ModelSummary:
    """Pass rate and usage for one provider/model pair."""

    provider: str
    model: str
    tasks: int
    pass_at_1: int
    passed: int
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: float | None
    cost_sources: tuple[str, ...]
    wall_seconds: float

    @property
    def pass_at_1_rate(self) -> float | None:
        if self.tasks == 0:
            return None
        return self.pass_at_1 / self.tasks

    @property
    def pass_rate(self) -> float | None:
        if self.tasks == 0:
            return None
        return self.passed / self.tasks


def build_document(
    results: list[TaskResult],
    *,
    repairs: int,
    created_at: str | None = None,
) -> dict:
    """Return a JSON-ready document. Model order follows the first time each pair appears."""

    stamp = created_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    summaries = summarize(results)
    return {
        "model_bench": __version__,
        "disclaimer": DISCLAIMER,
        "created_at": stamp,
        "repairs": repairs,
        "models": [_summary_dict(summary) for summary in summaries],
        "results": [_result_dict(result) for result in results],
    }


def summarize(results: list[TaskResult]) -> list[ModelSummary]:
    """Collapse task rows into one summary per provider and model."""

    grouped: dict[tuple[str, str], list[TaskResult]] = {}
    for result in results:
        grouped.setdefault((result.provider, result.model), []).append(result)
    summaries: list[ModelSummary] = []
    for (provider, model), rows in grouped.items():
        sources = []
        for row in rows:
            for attempt in row.attempts:
                if attempt.cost_source and attempt.cost_source not in sources:
                    sources.append(attempt.cost_source)
        summaries.append(
            ModelSummary(
                provider=provider,
                model=model,
                tasks=len(rows),
                pass_at_1=sum(1 for row in rows if row.pass_at_1),
                passed=sum(1 for row in rows if row.passed),
                input_tokens=_sum_attr(rows, "input_tokens"),
                output_tokens=_sum_attr(rows, "output_tokens"),
                cost_usd=_sum_attr(rows, "cost_usd"),
                cost_sources=tuple(sources),
                wall_seconds=sum(row.wall_seconds for row in rows),
            )
        )
    return summaries


def render_markdown(document: dict) -> str:
    """A Markdown table of model summaries, then one row per task."""

    lines = [
        "# model-bench report",
        "",
        f"> {document['disclaimer']}",
        "",
        f"- Generated: {document['created_at']}",
        f"- model-bench: {document['model_bench']}",
        f"- Repair attempts allowed after the first try: {document['repairs']}",
        "",
        "## Models",
        "",
        "| Provider | Model | Tasks | Pass@1 | Passed after repairs | Pass@1 rate | Pass rate | Input tokens | Output tokens | Cost (USD) | Cost source | Wall time |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |",
    ]
    for row in document["models"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    _cell(row["provider"]),
                    _cell(row["model"]),
                    str(row["tasks"]),
                    f"{row['pass_at_1']}/{row['tasks']}",
                    f"{row['passed']}/{row['tasks']}",
                    _percent(row["pass_at_1_rate"]),
                    _percent(row["pass_rate"]),
                    _count(row["input_tokens"]),
                    _count(row["output_tokens"]),
                    _money(row["cost_usd"]),
                    _cell(", ".join(row["cost_sources"]) or "—"),
                    _seconds(row["wall_seconds"]),
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "## Tasks",
            "",
            "| Provider | Model | Task | Pass@1 | Passed after repairs | Attempts | Input tokens | Output tokens | Cost (USD) | Wall time |",
            "| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in document["results"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    _cell(row["provider"]),
                    _cell(row["model"]),
                    _cell(row["task_id"]),
                    "yes" if row["pass_at_1"] else "no",
                    "yes" if row["passed"] else "no",
                    str(len(row["attempts"])),
                    _count(row["input_tokens"]),
                    _count(row["output_tokens"]),
                    _money(row["cost_usd"]),
                    _seconds(row["wall_seconds"]),
                ]
            )
            + " |"
        )
    lines.append("")
    return "\n".join(lines)


def render_html(document: dict) -> str:
    """A single HTML file with no external assets and no scripts."""

    model_rows = "\n".join(_html_model_row(row) for row in document["models"])
    task_rows = "\n".join(_html_task_row(row) for row in document["results"])
    if not model_rows:
        model_rows = '<tr><td colspan="12">No models ran.</td></tr>'
    if not task_rows:
        task_rows = '<tr><td colspan="10">No tasks ran.</td></tr>'
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>model-bench report</title>
<style>
  :root {{ color-scheme: light; }}
  body {{
    margin: 2rem auto;
    max-width: 72rem;
    padding: 0 1rem;
    color: #1c1915;
    background: #f7f4ee;
    font: 16px/1.45 Georgia, "Iowan Old Style", Palatino, serif;
  }}
  h1 {{ font-weight: 600; letter-spacing: -0.02em; margin-bottom: 0.2rem; }}
  .note {{
    background: #fff6d8;
    border: 1px solid #e6d48a;
    padding: 0.75rem 1rem;
    margin: 1rem 0 1.5rem;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    background: #fff;
    margin: 0 0 2rem;
    font-variant-numeric: tabular-nums;
  }}
  th, td {{
    text-align: left;
    padding: 0.45rem 0.6rem;
    border-bottom: 1px solid #e4dfd6;
    vertical-align: top;
  }}
  th {{ font-size: 0.85rem; letter-spacing: 0.02em; }}
  .num {{ text-align: right; }}
  .pass {{ color: #1f6b3a; font-weight: 600; }}
  .fail {{ color: #8c2f2f; font-weight: 600; }}
  .meta {{ color: #5c564c; }}
</style>
</head>
<body>
<h1>model-bench</h1>
<p class="meta">Generated {html.escape(str(document["created_at"]))} · model-bench {html.escape(str(document["model_bench"]))} · repairs allowed: {int(document["repairs"])}</p>
<p class="note">{html.escape(document["disclaimer"])}</p>
<h2>Models</h2>
<table>
<thead>
<tr>
<th>Provider</th><th>Model</th><th class="num">Tasks</th>
<th class="num">Pass@1</th><th class="num">Passed after repairs</th>
<th class="num">Pass@1 rate</th><th class="num">Pass rate</th>
<th class="num">Input tokens</th><th class="num">Output tokens</th>
<th class="num">Cost (USD)</th><th>Cost source</th><th class="num">Wall time</th>
</tr>
</thead>
<tbody>
{model_rows}
</tbody>
</table>
<h2>Tasks</h2>
<table>
<thead>
<tr>
<th>Provider</th><th>Model</th><th>Task</th>
<th>Pass@1</th><th>Passed after repairs</th>
<th class="num">Attempts</th>
<th class="num">Input tokens</th><th class="num">Output tokens</th>
<th class="num">Cost (USD)</th><th class="num">Wall time</th>
</tr>
</thead>
<tbody>
{task_rows}
</tbody>
</table>
</body>
</html>
"""


def write_reports(directory: Path, document: dict) -> tuple[Path, Path, Path]:
    """Write report.md, report.json, and report.html. Returns those paths."""

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    markdown_path = directory / "report.md"
    json_path = directory / "report.json"
    html_path = directory / "report.html"
    markdown_path.write_text(render_markdown(document), encoding="utf-8")
    json_path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    html_path.write_text(render_html(document), encoding="utf-8")
    return markdown_path, json_path, html_path


def _summary_dict(summary: ModelSummary) -> dict:
    return {
        "provider": summary.provider,
        "model": summary.model,
        "tasks": summary.tasks,
        "pass_at_1": summary.pass_at_1,
        "passed": summary.passed,
        "pass_at_1_rate": summary.pass_at_1_rate,
        "pass_rate": summary.pass_rate,
        "input_tokens": summary.input_tokens,
        "output_tokens": summary.output_tokens,
        "cost_usd": summary.cost_usd,
        "cost_sources": list(summary.cost_sources),
        "wall_seconds": summary.wall_seconds,
    }


def _result_dict(result: TaskResult) -> dict:
    return {
        "task_id": result.task_id,
        "provider": result.provider,
        "model": result.model,
        "pass_at_1": result.pass_at_1,
        "passed": result.passed,
        "wall_seconds": result.wall_seconds,
        "input_tokens": result.input_tokens(),
        "output_tokens": result.output_tokens(),
        "cost_usd": result.cost_usd(),
        "attempts": [_attempt_dict(attempt) for attempt in result.attempts],
    }


def _attempt_dict(attempt: AttemptRecord) -> dict:
    return {
        "number": attempt.number,
        "passed": attempt.passed,
        "timed_out": attempt.timed_out,
        "return_code": attempt.return_code,
        "error": attempt.error,
        "input_tokens": attempt.input_tokens,
        "output_tokens": attempt.output_tokens,
        "cost_usd": attempt.cost_usd,
        "cost_source": attempt.cost_source,
        "wall_seconds": attempt.wall_seconds,
        "stdout": attempt.stdout,
        "stderr": attempt.stderr,
    }


def _sum_attr(rows: list[TaskResult], name: str) -> int | float | None:
    values = []
    for row in rows:
        value = getattr(row, name)()
        if value is not None:
            values.append(value)
    if not values:
        return None
    return sum(values)


def _html_model_row(row: dict) -> str:
    sources = ", ".join(row["cost_sources"]) or "—"
    return (
        "<tr>"
        f"<td>{html.escape(str(row['provider']))}</td>"
        f"<td>{html.escape(str(row['model']))}</td>"
        f"<td class=\"num\">{row['tasks']}</td>"
        f"<td class=\"num\">{row['pass_at_1']}/{row['tasks']}</td>"
        f"<td class=\"num\">{row['passed']}/{row['tasks']}</td>"
        f"<td class=\"num\">{html.escape(_percent(row['pass_at_1_rate']))}</td>"
        f"<td class=\"num\">{html.escape(_percent(row['pass_rate']))}</td>"
        f"<td class=\"num\">{html.escape(_count(row['input_tokens']))}</td>"
        f"<td class=\"num\">{html.escape(_count(row['output_tokens']))}</td>"
        f"<td class=\"num\">{html.escape(_money(row['cost_usd']))}</td>"
        f"<td>{html.escape(sources)}</td>"
        f"<td class=\"num\">{html.escape(_seconds(row['wall_seconds']))}</td>"
        "</tr>"
    )


def _html_task_row(row: dict) -> str:
    return (
        "<tr>"
        f"<td>{html.escape(str(row['provider']))}</td>"
        f"<td>{html.escape(str(row['model']))}</td>"
        f"<td>{html.escape(str(row['task_id']))}</td>"
        f"<td class=\"{_flag_class(row['pass_at_1'])}\">{'yes' if row['pass_at_1'] else 'no'}</td>"
        f"<td class=\"{_flag_class(row['passed'])}\">{'yes' if row['passed'] else 'no'}</td>"
        f"<td class=\"num\">{len(row['attempts'])}</td>"
        f"<td class=\"num\">{html.escape(_count(row['input_tokens']))}</td>"
        f"<td class=\"num\">{html.escape(_count(row['output_tokens']))}</td>"
        f"<td class=\"num\">{html.escape(_money(row['cost_usd']))}</td>"
        f"<td class=\"num\">{html.escape(_seconds(row['wall_seconds']))}</td>"
        "</tr>"
    )


def _flag_class(passed: bool) -> str:
    return "pass" if passed else "fail"


def _cell(value: object) -> str:
    text = str(value).replace("|", "\\|").replace("\n", " ")
    return text or "—"


def _percent(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.1f}%"


def _count(value: int | None) -> str:
    if value is None:
        return "—"
    return f"{value:,}"


def _money(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.6f}"


def _seconds(value: float) -> str:
    return f"{value:.2f}s"
