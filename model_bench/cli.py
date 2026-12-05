"""Command line for listing tasks and running them.

With no ``--provider``, ``run`` loads ``model-bench.toml`` and runs every
configured model whose API key is set. Providers with no key are skipped.
``--provider fake`` runs the offline provider and does not need a key.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from model_bench import __version__
from model_bench.config import BenchConfig, ConfigError, ModelSpec, load_config
from model_bench.providers.base import Provider
from model_bench.providers.registry import PROVIDERS, ProviderSkip, build_provider
from model_bench.report import build_document, write_reports
from model_bench.results import TaskResult
from model_bench.runner import run_task
from model_bench.tasks import TaskLoadError, load_tasks

_DEFAULT_CONFIG = Path("model-bench.toml")


@dataclass(frozen=True)
class _Target:
    provider: Provider
    model: str


def main(argv: list[str] | None = None) -> int:
    """Run the CLI. Returns a process status code."""

    parser = argparse.ArgumentParser(
        prog="model-bench",
        description="Run the same coding tasks against model providers and compare pass rates.",
    )
    parser.add_argument("--version", action="version", version=f"model-bench {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    tasks_cmd = commands.add_parser("tasks", help="list tasks in a directory")
    tasks_cmd.add_argument("--tasks-dir", type=Path, default=Path("tasks"), help="directory of task folders")

    run_cmd = commands.add_parser("run", help="run tasks against one model or the config list")
    run_cmd.add_argument("--config", type=Path, default=None, help="TOML model list (default: model-bench.toml when present)")
    run_cmd.add_argument("--tasks-dir", type=Path, default=None, help="override the tasks directory")
    run_cmd.add_argument("--provider", choices=PROVIDERS, help="run one provider instead of the config list")
    run_cmd.add_argument("--model", help="model id, required with --provider")
    run_cmd.add_argument("--task", action="append", dest="task_ids", help="run one task id; repeatable")
    run_cmd.add_argument("--repairs", type=int, default=None, help="extra attempts after a failure")
    run_cmd.add_argument("--timeout", type=float, default=None, help="per-attempt test timeout in seconds")
    run_cmd.add_argument(
        "--output",
        type=Path,
        default=None,
        help="directory for report.md, report.json, and report.html (default: the config output_dir)",
    )

    args = parser.parse_args(argv)
    try:
        if args.command == "tasks":
            return _list_tasks(args.tasks_dir)
        return _run(args)
    except (TaskLoadError, ConfigError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _list_tasks(tasks_dir: Path) -> int:
    tasks = load_tasks(tasks_dir)
    if not tasks:
        print(f"no tasks in {tasks_dir}")
        return 0
    for task in tasks:
        print(f"{task.id}\t{task.title}")
    return 0


def _run(args: argparse.Namespace) -> int:
    config = _load_optional_config(args)
    tasks_dir = args.tasks_dir or (config.tasks_dir if config else Path("tasks"))
    repairs = _repairs(args, config)
    timeout = args.timeout if args.timeout is not None else (config.timeout_seconds if config else None)
    if timeout is not None and timeout <= 0:
        raise ValueError("--timeout must be positive")
    targets = _targets(args, config, tasks_dir)
    tasks = load_tasks(tasks_dir, args.task_ids)
    if not tasks:
        raise TaskLoadError(f"no tasks in {tasks_dir}")

    results: list[TaskResult] = []
    with tempfile.TemporaryDirectory(prefix="model-bench-") as temporary:
        root = Path(temporary)
        for target in targets:
            passed = 0
            pass_at_1 = 0
            for task in tasks:
                sandbox = root / f"{target.provider.name}-{_safe(target.model)}-{task.id}"
                result = run_task(
                    task,
                    target.provider,
                    target.model,
                    repairs=repairs,
                    timeout=timeout,
                    sandbox=sandbox,
                )
                results.append(result)
                passed += int(result.passed)
                pass_at_1 += int(result.pass_at_1)
                mark = "pass" if result.passed else "fail"
                print(
                    f"{result.provider}/{result.model}\t{result.task_id}\t"
                    f"{mark}\tpass@1={'yes' if result.pass_at_1 else 'no'}\t"
                    f"attempts={len(result.attempts)}\t{result.wall_seconds:.2f}s"
                )
            total = len(tasks)
            print(f"{target.provider.name}/{target.model}: {passed}/{total} passed (pass@1 {pass_at_1}/{total})")
    output = args.output or (config.output_dir if config is not None else None)
    if output is not None:
        document = build_document(results, repairs=repairs)
        for path in write_reports(output, document):
            print(f"wrote {path}")
    return 0


def _load_optional_config(args: argparse.Namespace) -> BenchConfig | None:
    path = args.config
    if path is None and args.provider is None and _DEFAULT_CONFIG.is_file():
        path = _DEFAULT_CONFIG
    if path is None:
        if args.provider is None:
            raise ConfigError("pass --provider and --model, or add model-bench.toml")
        return None
    return load_config(path)


def _repairs(args: argparse.Namespace, config: BenchConfig | None) -> int:
    if args.repairs is not None:
        if args.repairs < 0:
            raise ValueError("--repairs must be zero or greater")
        return args.repairs
    if config is not None:
        return config.repairs
    return 0


def _targets(args: argparse.Namespace, config: BenchConfig | None, tasks_dir: Path) -> list[_Target]:
    if args.provider is not None:
        if not args.model:
            raise ValueError("--model is required with --provider")
        spec = _spec_for_explicit(args.provider, args.model, config)
        try:
            provider = build_provider(
                spec.provider,
                tasks_dir=tasks_dir,
                input_usd_per_million=spec.input_usd_per_million,
                output_usd_per_million=spec.output_usd_per_million,
                max_output_tokens=spec.max_output_tokens,
            )
        except ProviderSkip as exc:
            raise ValueError(str(exc)) from None
        return [_Target(provider=provider, model=spec.model)]

    if config is None:
        raise ConfigError("pass --provider and --model, or add model-bench.toml")
    ready: list[_Target] = []
    for spec in config.models:
        try:
            provider = build_provider(
                spec.provider,
                tasks_dir=tasks_dir,
                input_usd_per_million=spec.input_usd_per_million,
                output_usd_per_million=spec.output_usd_per_million,
                max_output_tokens=spec.max_output_tokens,
            )
        except ProviderSkip as exc:
            print(f"skipped {spec.provider}/{spec.model} ({exc.env_var} is not set)", file=sys.stderr)
            continue
        ready.append(_Target(provider=provider, model=spec.model))
    if not ready:
        raise ValueError("no providers could run; set a provider API key or pass --provider fake")
    return ready


def _spec_for_explicit(provider: str, model: str, config: BenchConfig | None) -> ModelSpec:
    """Use rates from the config when the same provider and model are listed."""

    if config is not None:
        for spec in config.models:
            if spec.provider == provider and spec.model == model:
                return spec
    return ModelSpec(provider=provider, model=model)


def _safe(name: str) -> str:
    return "".join(char if char.isalnum() or char in "._-" else "_" for char in name)


if __name__ == "__main__":
    raise SystemExit(main())
