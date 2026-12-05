import json
import os
from pathlib import Path

import pytest

from model_bench.cli import main
from model_bench.config import ConfigError, load_config
from model_bench.providers.base import Completion, Usage
from model_bench.providers.xai import XAIProvider

ROOT = Path(__file__).parents[1]
DATA = Path(__file__).parent / "data" / "tasks"
SAMPLE = ROOT / "model-bench.toml"


def test_sample_config_lists_grok_first():
    config = load_config(SAMPLE)
    assert config.tasks_dir == Path("tasks")
    assert config.repairs == 1
    assert config.timeout_seconds == 60
    assert [spec.provider for spec in config.models] == ["xai", "anthropic", "openai"]
    grok = config.models[0]
    assert grok.model == "grok-4.7"
    assert grok.input_usd_per_million == 2.0
    assert grok.output_usd_per_million == 6.0
    assert config.models[1].model == "claude-sonnet-5-5"
    assert config.models[2].model == "gpt-6.2-sol"


def test_config_rejects_a_bad_provider(tmp_path: Path):
    path = tmp_path / "bench.toml"
    path.write_text('[[models]]\nprovider = "nope"\nmodel = "x"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="unknown provider"):
        load_config(path)


def test_run_skips_providers_with_no_key_and_does_not_call_out(monkeypatch, capsys):
    for name in ("XAI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)

    def explode(*args, **kwargs):
        raise AssertionError("network was called")

    monkeypatch.setattr("urllib.request.urlopen", explode)
    status = main(["run", "--config", str(SAMPLE)])
    assert status == 2
    err = capsys.readouterr().err
    assert "XAI_API_KEY is not set" in err
    assert "ANTHROPIC_API_KEY is not set" in err
    assert "OPENAI_API_KEY is not set" in err
    assert "no providers could run" in err


def test_run_uses_only_providers_that_have_keys(monkeypatch, capsys, tmp_path: Path):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-a-real-secret")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    seen: list[str] = []

    def complete(self, *, model, messages, timeout):
        del self, messages, timeout
        seen.append(model)
        source = (DATA / "double" / "solution" / "double.py").read_text(encoding="utf-8")
        return Completion(
            text=json.dumps({"files": [{"path": "double.py", "content": source}]}),
            usage=Usage(input_tokens=4, output_tokens=6),
        )

    monkeypatch.setattr(XAIProvider, "complete", complete)

    def explode(*args, **kwargs):
        raise AssertionError("network was called")

    monkeypatch.setattr("urllib.request.urlopen", explode)
    output = tmp_path / "reports"
    status = main(
        [
            "run",
            "--config",
            str(SAMPLE),
            "--tasks-dir",
            str(DATA),
            "--repairs",
            "0",
            "--output",
            str(output),
        ]
    )
    assert status == 0
    assert seen == ["grok-4.7"]
    captured = capsys.readouterr()
    assert "xai/grok-4.7\tdouble\tpass" in captured.out
    assert "ANTHROPIC_API_KEY is not set" in captured.err
    assert "OPENAI_API_KEY is not set" in captured.err
    assert os.environ["XAI_API_KEY"] == "test-key-not-a-real-secret"


def test_explicit_provider_without_a_key_fails(monkeypatch, capsys):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    status = main(
        ["run", "--provider", "openai", "--model", "gpt-6.2-sol", "--tasks-dir", str(DATA)]
    )
    assert status == 2
    assert "OPENAI_API_KEY is not set" in capsys.readouterr().err
