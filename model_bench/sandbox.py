"""Copy a task into a temp directory and run its test command there.

Model output is only ever written under the sandbox root. The test process
uses that directory as its working directory, and its environment does not
carry provider API keys.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

# Names that must not leak into the test process.
_SECRET_ENV = (
    "XAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
)
_KEPT_ENV = {"PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "TEMP", "TMP"}


class SandboxError(ValueError):
    """A path would leave the sandbox, or a task file is not safe to copy."""


@dataclass(frozen=True)
class TestOutput:
    """What the test command printed, and whether it finished in time."""

    return_code: int | None
    stdout: str
    stderr: str
    timed_out: bool

    @property
    def passed(self) -> bool:
        return self.return_code == 0 and not self.timed_out


def reset_workspace(starter_dir: Path, sandbox: Path) -> None:
    """Replace the sandbox with a fresh copy of the starter files."""

    sandbox = Path(sandbox)
    if sandbox.exists():
        shutil.rmtree(sandbox)
    sandbox.mkdir(parents=True)
    copy_tree(starter_dir, sandbox)


def overlay_tests(tests_dir: Path, sandbox: Path) -> None:
    """Copy tests into the sandbox after model writes so they win on conflict."""

    destination = Path(sandbox) / "tests"
    if destination.exists():
        shutil.rmtree(destination)
    copy_tree(tests_dir, destination)


def copy_tree(source: Path, destination: Path) -> None:
    """Copy files. Symlinks are refused so a task cannot point outside itself."""

    source = Path(source)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if "__pycache__" in relative.parts or path.suffix == ".pyc":
            continue
        if path.is_symlink():
            raise SandboxError(f"refusing to copy symlink: {relative.as_posix()}")
        target = destination / relative
        if path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        if path.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)


def write_file(sandbox: Path, relative: str, content: str) -> None:
    """Write `content` to a relative path that must stay inside `sandbox`."""

    target = resolve_inside(sandbox, relative)
    parent = target.parent
    # Walk existing ancestors so a symlink directory cannot redirect the write.
    cursor = Path(sandbox).resolve()
    for part in target.resolve().relative_to(cursor).parts[:-1]:
        cursor = cursor / part
        if cursor.is_symlink():
            raise SandboxError(f"refusing to follow symlink while writing {relative}")
    parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        raise SandboxError(f"refusing to write through symlink: {relative}")
    target.write_text(content, encoding="utf-8")


def resolve_inside(sandbox: Path, relative: str) -> Path:
    """Return the absolute path for `relative`, or raise if it escapes."""

    if not isinstance(relative, str) or not relative or relative.startswith(("/", "\\")):
        raise SandboxError(f"path must be relative: {relative!r}")
    if "\\" in relative or "\x00" in relative:
        raise SandboxError(f"path contains a forbidden character: {relative!r}")
    parts = Path(relative).parts
    if not parts or any(part in {"", ".", ".."} for part in parts):
        raise SandboxError(f"path escapes the sandbox: {relative!r}")
    root = Path(sandbox).resolve()
    candidate = root.joinpath(*parts)
    # resolve() collapses ".." that a crafted path might still contain.
    resolved = candidate.resolve()
    if resolved != root and root not in resolved.parents:
        raise SandboxError(f"path escapes the sandbox: {relative!r}")
    return candidate


def run_tests(
    sandbox: Path,
    command: tuple[str, ...],
    timeout: float,
) -> TestOutput:
    """Run `command` with cwd set to the sandbox. Never uses a shell."""

    if not command or any(not isinstance(part, str) or not part for part in command):
        raise SandboxError("test command must be a non-empty list of strings")
    env = _sandbox_env()
    argv = _resolve_command(command)
    try:
        process = subprocess.Popen(
            argv,
            cwd=str(sandbox),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
            text=True,
        )
    except FileNotFoundError as exc:
        return TestOutput(return_code=127, stdout="", stderr=str(exc), timed_out=False)
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_group(process)
        stdout, stderr = process.communicate()
        return TestOutput(
            return_code=None,
            stdout=stdout or "",
            stderr=stderr or "",
            timed_out=True,
        )
    return TestOutput(
        return_code=process.returncode,
        stdout=stdout or "",
        stderr=stderr or "",
        timed_out=False,
    )


def _resolve_command(command: tuple[str, ...]) -> list[str]:
    """Run `python` and `python3` with the interpreter that launched the harness.

    Task files say `python` so they read the same on every machine. Debian
    images often have only `python3` on PATH, and a virtualenv's pytest is
    importable from this interpreter.
    """

    argv = list(command)
    if argv[0] in {"python", "python3"}:
        argv[0] = sys.executable
    return argv


def _kill_group(process: subprocess.Popen) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        return
    except PermissionError:
        process.kill()


def _sandbox_env() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key in _KEPT_ENV}
    for secret in _SECRET_ENV:
        env.pop(secret, None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    return env
