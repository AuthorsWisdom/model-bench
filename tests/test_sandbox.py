import os
from pathlib import Path

import pytest

from model_bench.sandbox import (
    SandboxError,
    copy_tree,
    reset_workspace,
    run_tests,
    write_file,
)


def test_write_rejects_escape(tmp_path: Path):
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    outside = tmp_path / "outside.txt"
    for relative in ("../outside.txt", "/etc/passwd", "nested/../../outside.txt", "a\\b.txt"):
        with pytest.raises(SandboxError):
            write_file(sandbox, relative, "nope")
    assert not outside.exists()
    assert list(sandbox.rglob("*")) == []


def test_write_stays_inside(tmp_path: Path):
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    write_file(sandbox, "pkg/mod.py", "VALUE = 1\n")
    assert (sandbox / "pkg" / "mod.py").read_text(encoding="utf-8") == "VALUE = 1\n"


def test_symlink_in_starter_is_refused(tmp_path: Path):
    starter = tmp_path / "starter"
    starter.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    (starter / "alias.txt").symlink_to(outside)
    sandbox = tmp_path / "sandbox"
    with pytest.raises(SandboxError, match="symlink"):
        reset_workspace(starter, sandbox)


def test_copy_tree_copies_nested_files(tmp_path: Path):
    source = tmp_path / "source"
    (source / "nested").mkdir(parents=True)
    (source / "nested" / "a.txt").write_text("a", encoding="utf-8")
    dest = tmp_path / "dest"
    copy_tree(source, dest)
    assert (dest / "nested" / "a.txt").read_text(encoding="utf-8") == "a"


def test_run_tests_hides_api_keys_and_uses_sandbox(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-secret-not-a-real-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-secret-not-a-real-key")
    monkeypatch.setenv("OPENAI_API_KEY", "test-secret-not-a-real-key")
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    script = (
        "import os, pathlib\n"
        "print(os.getcwd())\n"
        "print(os.environ.get('XAI_API_KEY'))\n"
        "print(os.environ.get('ANTHROPIC_API_KEY'))\n"
        "print(os.environ.get('OPENAI_API_KEY'))\n"
        "pathlib.Path('marker.txt').write_text('ran', encoding='utf-8')\n"
    )
    output = run_tests(sandbox, ("python", "-c", script), timeout=10)
    assert output.passed
    assert Path(output.stdout.splitlines()[0]).resolve() == sandbox.resolve()
    assert output.stdout.count("test-secret-not-a-real-key") == 0
    assert "None" in output.stdout
    assert (sandbox / "marker.txt").read_text(encoding="utf-8") == "ran"
    # The command itself was not interpreted by a shell.
    refused = run_tests(sandbox, ("python -c", "print(1)"), timeout=10)
    assert not refused.passed


def test_run_tests_timeout(tmp_path: Path):
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    output = run_tests(
        sandbox,
        ("python", "-c", "import time; time.sleep(30)"),
        timeout=0.3,
    )
    assert output.timed_out
    assert not output.passed
    assert output.return_code is None


def test_child_does_not_keep_parent_secrets_in_environ_snapshot(tmp_path: Path, monkeypatch):
    """A second check: the cleaned env is what the child sees, not a copy of os.environ."""

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-marker")
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    output = run_tests(
        sandbox,
        ("python", "-c", "import os; print('OPENAI_API_KEY' in os.environ)"),
        timeout=10,
    )
    assert output.passed
    assert output.stdout.strip() == "False"
    assert "sk-test-marker" not in output.stdout
    assert os.environ["OPENAI_API_KEY"] == "sk-test-marker"
