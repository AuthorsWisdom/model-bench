from pathlib import Path

import pytest

from model_bench.tasks import TaskLoadError, load_task, load_tasks

DATA = Path(__file__).parent / "data" / "tasks"


def test_load_double_task():
    task = load_task(DATA / "double")
    assert task.id == "double"
    assert task.title == "Double an integer"
    assert "times two" in task.prompt
    assert task.test_command == ("python", "-m", "pytest", "-q", "tests")
    assert task.timeout_seconds == 20
    assert task.solution_dir is not None
    assert (task.starter_dir / "double.py").is_file()


def test_load_tasks_filters_ids():
    tasks = load_tasks(DATA, ["double"])
    assert [task.id for task in tasks] == ["double"]


def test_unknown_task_id():
    with pytest.raises(TaskLoadError, match="unknown task"):
        load_tasks(DATA, ["missing"])


def test_rejects_bad_id_and_command(tmp_path: Path):
    folder = tmp_path / "Bad Id"
    folder.mkdir()
    (folder / "prompt.md").write_text("do the thing\n", encoding="utf-8")
    (folder / "starter").mkdir()
    (folder / "tests").mkdir()
    (folder / "task.toml").write_text(
        'id = "Bad Id"\ntest_command = "pytest"\n',
        encoding="utf-8",
    )
    with pytest.raises(TaskLoadError, match="task id"):
        load_task(folder)

    (folder / "task.toml").write_text(
        'id = "ok-task"\ntest_command = "pytest"\n',
        encoding="utf-8",
    )
    with pytest.raises(TaskLoadError, match="test_command"):
        load_task(folder)


def test_missing_prompt(tmp_path: Path):
    folder = tmp_path / "bare"
    (folder / "starter").mkdir(parents=True)
    (folder / "tests").mkdir()
    with pytest.raises(TaskLoadError, match="prompt"):
        load_task(folder)
