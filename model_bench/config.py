"""Load ``model-bench.toml``.

The file lists models and optional short-context rates used only when an API
returns token counts and does not return a cost. It does not store scores.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from model_bench.providers.registry import PROVIDERS


class ConfigError(ValueError):
    """The config file is missing a field or has the wrong shape."""


@dataclass(frozen=True)
class ModelSpec:
    """One configured model. `model` is sent to the provider unchanged."""

    provider: str
    model: str
    input_usd_per_million: float | None = None
    output_usd_per_million: float | None = None
    max_output_tokens: int | None = None


@dataclass(frozen=True)
class BenchConfig:
    """Runner settings plus the model list, in file order."""

    tasks_dir: Path
    repairs: int
    timeout_seconds: float | None
    output_dir: Path
    models: tuple[ModelSpec, ...]


def load_config(path: Path) -> BenchConfig:
    """Read a TOML config. Paths in the file are relative to the current directory."""

    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")
    with path.open("rb") as handle:
        loaded = tomllib.load(handle)
    if not isinstance(loaded, dict):
        raise ConfigError(f"{path} must be a table")
    runner = loaded.get("runner") or {}
    if not isinstance(runner, dict):
        raise ConfigError("[runner] must be a table")
    models = loaded.get("models")
    if not isinstance(models, list) or not models:
        raise ConfigError("config needs at least one [[models]] entry")
    specs = tuple(_model(entry, index) for index, entry in enumerate(models, start=1))
    repairs = _non_negative_int(runner.get("repairs", 0), "runner.repairs")
    timeout = runner.get("timeout_seconds")
    timeout_seconds = None if timeout is None else _positive_number(timeout, "runner.timeout_seconds")
    tasks_dir = Path(str(runner.get("tasks_dir") or "tasks"))
    output_dir = Path(str(runner.get("output_dir") or "results"))
    return BenchConfig(
        tasks_dir=tasks_dir,
        repairs=repairs,
        timeout_seconds=timeout_seconds,
        output_dir=output_dir,
        models=specs,
    )


def _model(entry: object, index: int) -> ModelSpec:
    if not isinstance(entry, dict):
        raise ConfigError(f"[[models]] entry {index} must be a table")
    provider = entry.get("provider")
    model = entry.get("model")
    if not isinstance(provider, str) or provider not in PROVIDERS:
        known = ", ".join(PROVIDERS)
        raise ConfigError(f"[[models]] entry {index} has unknown provider {provider!r}; expected {known}")
    if not isinstance(model, str) or not model.strip():
        raise ConfigError(f"[[models]] entry {index} needs a model id")
    max_tokens = entry.get("max_output_tokens")
    return ModelSpec(
        provider=provider,
        model=model.strip(),
        input_usd_per_million=_optional_rate(entry.get("input_usd_per_million"), index, "input"),
        output_usd_per_million=_optional_rate(entry.get("output_usd_per_million"), index, "output"),
        max_output_tokens=None
        if max_tokens is None
        else _positive_int(max_tokens, f"[[models]] entry {index} max_output_tokens"),
    )


def _optional_rate(value: object, index: int, label: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ConfigError(f"[[models]] entry {index} {label} rate must be a non-negative number")
    return float(value)


def _non_negative_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ConfigError(f"{label} must be an integer >= 0")
    return value


def _positive_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ConfigError(f"{label} must be a positive integer")
    return value


def _positive_number(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ConfigError(f"{label} must be a positive number")
    return float(value)
