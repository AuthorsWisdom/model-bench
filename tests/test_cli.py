from pathlib import Path

from model_bench.cli import main

DATA = Path(__file__).parent / "data" / "tasks"


def test_tasks_command(capsys):
    status = main(["tasks", "--tasks-dir", str(DATA)])
    assert status == 0
    captured = capsys.readouterr()
    assert "double\tDouble an integer" in captured.out


def test_run_fake_provider(capsys):
    status = main(
        [
            "run",
            "--tasks-dir",
            str(DATA),
            "--provider",
            "fake",
            "--model",
            "fake",
        ]
    )
    assert status == 0
    captured = capsys.readouterr()
    assert "fake/fake\tdouble\tpass\tpass@1=yes" in captured.out
    assert "1/1 passed (pass@1 1/1)" in captured.out


def test_run_unknown_task_is_an_error(capsys):
    status = main(
        [
            "run",
            "--tasks-dir",
            str(DATA),
            "--provider",
            "fake",
            "--model",
            "fake",
            "--task",
            "nope",
        ]
    )
    assert status == 2
    captured = capsys.readouterr()
    assert "unknown task" in captured.err
