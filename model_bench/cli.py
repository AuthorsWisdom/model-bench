"""Command line for listing tasks and running the fake provider.

Real provider selection and written reports are added by later modules.
This entry point already runs a task suite end to end.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from model_bench import __version__
from model_bench.providers.fake import FakeProvider
from model_bench.runner import run_task
from model_bench.tasks import TaskLoadError, load_tasks


def main(argv: list[str] | None = None) -> int:
    """Run the CLI. Returns a process status code."""

    parser = argparse.ArgumentParser(
        prog="model-bench",
        description="Run the same coding tasks against model providers and compare pass rates.",
    )
    parser.add_argument("--version", action="version", version=f"model-bench {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    tasks_cmd = commands.add_parser("tasks", help="list tasks in a directory")
    _add_tasks_dir(tasks_cmd)

    run_cmd = commands.add_parser("run", help="run tasks with a provider")
    _add_tasks_dir(run_cmd)
    run_cmd.add_argument("--provider", required=True, choices=["fake"], help="provider name")
    run_cmd.add_argument("--model", required=True, help="model name the provider should use")
    run_cmd.add_argument("--task", action="append", dest="task_ids", help="run one task id; repeatable")
    run_cmd.add_argument("--repairs", type=int, default=0, help="extra attempts after a failure (default: 0)")
    run_cmd.add_argument("--timeout", type=float, default=None, help="per-attempt test timeout in seconds")

    args = parser.parse_args(argv)
    try:
        if args.command == "tasks":
            return _list_tasks(args.tasks_dir)
        return _run(args)
    except (TaskLoadError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _add_tasks_dir(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--tasks-dir",
        type=Path,
        default=Path("tasks"),
        help="directory of task folders (default: tasks)",
    )


def _list_tasks(tasks_dir: Path) -> int:
    tasks = load_tasks(tasks_dir)
    if not tasks:
        print(f"no tasks in {tasks_dir}")
        return 0
    for task in tasks:
        print(f"{task.id}\t{task.title}")
    return 0


def _run(args: argparse.Namespace) -> int:
    if args.repairs < 0:
        raise ValueError("--repairs must be zero or greater")
    if args.timeout is not None and args.timeout <= 0:
        raise ValueError("--timeout must be positive")
    tasks = load_tasks(args.tasks_dir, args.task_ids)
    if not tasks:
        raise TaskLoadError(f"no tasks in {args.tasks_dir}")
    provider = FakeProvider(args.tasks_dir)
    passed = 0
    pass_at_1 = 0
    with tempfile.TemporaryDirectory(prefix="model-bench-") as temporary:
        root = Path(temporary)
        for task in tasks:
            sandbox = root / task.id
            result = run_task(
                task,
                provider,
                args.model,
                repairs=args.repairs,
                timeout=args.timeout,
                sandbox=sandbox,
            )
            passed += int(result.passed)
            pass_at_1 += int(result.pass_at_1)
            mark = "pass" if result.passed else "fail"
            print(
                f"{result.provider}/{result.model}\t{result.task_id}\t"
                f"{mark}\tpass@1={'yes' if result.pass_at_1 else 'no'}\t"
                f"attempts={len(result.attempts)}\t{result.wall_seconds:.2f}s"
            )
    total = len(tasks)
    print(f"{passed}/{total} passed (pass@1 {pass_at_1}/{total})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
