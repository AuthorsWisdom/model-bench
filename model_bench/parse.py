"""Turn model text into a list of files to write.

Two shapes are accepted:

* a JSON object ``{"files": [{"path": "...", "content": "..."}]}``, either raw
  or inside a markdown fence
* a unified diff (``diff --git`` or ``--- a/path`` / ``+++ b/path``)

Anything else is an error the runner can hand back on a repair attempt.
This module does not write files and does not start a process.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

MAX_FILES = 50
MAX_FILE_CHARS = 200_000

_FENCE = re.compile(r"```(?:json|diff)?[^\n]*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


class OutputError(ValueError):
    """The model text was not a file set or a diff this harness can apply."""


@dataclass(frozen=True)
class FileWrite:
    """A full file the runner should place in the sandbox."""

    path: str
    content: str


def files_from_model(text: str, sandbox: Path) -> list[FileWrite]:
    """Parse `text` into sandbox-relative file writes.

    Diffs are applied against the files currently in `sandbox` (the starter
    tree). The caller writes the result and then overlays tests.
    """

    if not text or not text.strip():
        raise OutputError("model returned an empty response")
    parsed = _json_files(text)
    if parsed is None:
        parsed = _fenced_files(text, sandbox)
    if parsed is not None:
        return _validate(parsed)
    if _looks_like_diff(text):
        return _validate(apply_unified_diff(text, sandbox))
    raise OutputError(
        "response was not a JSON file set or a unified diff. "
        'Reply with {"files": [{"path": "...", "content": "..."}]} only.'
    )


def _json_files(text: str) -> list[FileWrite] | None:
    try:
        loaded = json.loads(text.strip())
    except json.JSONDecodeError:
        return None
    return _coerce_files(loaded)


def _fenced_files(text: str, sandbox: Path) -> list[FileWrite] | None:
    for match in _FENCE.finditer(text):
        body = match.group(1).strip()
        parsed = _json_files(body)
        if parsed is not None:
            return parsed
        if _looks_like_diff(body):
            return apply_unified_diff(body, sandbox)
    return None


def _coerce_files(loaded: object) -> list[FileWrite] | None:
    if isinstance(loaded, dict) and "path" in loaded and "content" in loaded:
        loaded = {"files": [loaded]}
    if not isinstance(loaded, dict) or "files" not in loaded:
        return None
    entries = loaded["files"]
    if not isinstance(entries, list):
        raise OutputError('"files" must be a list')
    writes: list[FileWrite] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise OutputError("each file entry must be an object")
        path = entry.get("path")
        content = entry.get("content")
        if not isinstance(path, str) or not isinstance(content, str):
            raise OutputError("each file needs string path and content")
        writes.append(FileWrite(path=path, content=content))
    return writes


def _validate(writes: list[FileWrite]) -> list[FileWrite]:
    if len(writes) > MAX_FILES:
        raise OutputError(f"refusing more than {MAX_FILES} files")
    seen: set[str] = set()
    for item in writes:
        if item.path in seen:
            raise OutputError(f"duplicate path in response: {item.path}")
        seen.add(item.path)
        if len(item.content) > MAX_FILE_CHARS:
            raise OutputError(f"file is too large: {item.path}")
    return writes


def _looks_like_diff(text: str) -> bool:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("diff --git ") or stripped.startswith("--- "):
            return True
    return False


def apply_unified_diff(text: str, sandbox: Path) -> list[FileWrite]:
    """Apply a unified diff to files in `sandbox` and return the new contents.

    Supports ``diff --git`` headers, ``--- a/path`` / ``+++ b/path``, new files
    (``--- /dev/null``), and standard hunks. Context lines must match.
    """

    patches = _split_patches(text.splitlines())
    if not patches:
        raise OutputError("diff did not contain a file header")
    writes: list[FileWrite] = []
    for old_path, new_path, hunks in patches:
        target = new_path if new_path != "/dev/null" else old_path
        if target in {"", "/dev/null"}:
            raise OutputError("diff is missing a target path")
        original = _read_current(sandbox, old_path)
        updated = _apply_hunks(original, hunks, target)
        writes.append(FileWrite(path=target, content=updated))
    return writes


def _split_patches(
    lines: list[str],
) -> list[tuple[str, str, list[list[str]]]]:
    patches: list[tuple[str, str, list[list[str]]]] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("diff --git "):
            index += 1
            continue
        if not line.startswith("--- "):
            index += 1
            continue
        old_path = _diff_path(line[4:])
        index += 1
        if index >= len(lines) or not lines[index].startswith("+++ "):
            raise OutputError("diff header is missing +++")
        new_path = _diff_path(lines[index][4:])
        index += 1
        hunks: list[list[str]] = []
        while index < len(lines) and lines[index].startswith("@@"):
            hunk = [lines[index]]
            index += 1
            while index < len(lines) and not lines[index].startswith(
                ("@@", "diff --git ", "--- ")
            ):
                hunk.append(lines[index])
                index += 1
            hunks.append(hunk)
        if not hunks:
            raise OutputError(f"diff for {new_path} has no hunks")
        patches.append((old_path, new_path, hunks))
    return patches


def _diff_path(raw: str) -> str:
    token = raw.strip().split("\t", 1)[0]
    if token == "/dev/null":
        return "/dev/null"
    if token.startswith(("a/", "b/")):
        token = token[2:]
    if token.startswith('"') and token.endswith('"'):
        token = token[1:-1]
    return token


def _read_current(sandbox: Path, old_path: str) -> list[str]:
    if old_path == "/dev/null":
        return []
    file_path = Path(sandbox) / old_path
    if not file_path.is_file():
        raise OutputError(f"diff refers to a file that is not in the sandbox: {old_path}")
    return file_path.read_text(encoding="utf-8").splitlines()


def _apply_hunks(original: list[str], hunks: list[list[str]], target: str) -> str:
    cursor = 0
    output: list[str] = []
    source = list(original)
    for hunk in hunks:
        match = _HUNK.match(hunk[0])
        if not match:
            raise OutputError(f"bad hunk header: {hunk[0]}")
        old_start = int(match.group(1))
        old_count = int(match.group(2) if match.group(2) is not None else "1")
        new_count = int(match.group(4) if match.group(4) is not None else "1")
        old_index = 0 if old_start == 0 else old_start - 1
        if old_index < cursor:
            raise OutputError(f"hunks overlap in {target}")
        output.extend(source[cursor:old_index])
        cursor = old_index
        consumed_old = 0
        consumed_new = 0
        for raw in hunk[1:]:
            if raw.startswith("\\"):
                continue
            if raw == "":
                raise OutputError(f"hunk line is missing a prefix in {target}")
            prefix, rest = raw[0], raw[1:]
            if prefix == " ":
                _expect_line(source, cursor, rest, target)
                output.append(source[cursor])
                cursor += 1
                consumed_old += 1
                consumed_new += 1
            elif prefix == "-":
                _expect_line(source, cursor, rest, target)
                cursor += 1
                consumed_old += 1
            elif prefix == "+":
                output.append(rest)
                consumed_new += 1
            else:
                raise OutputError(f"unexpected hunk line in {target}: {raw}")
        if consumed_old != old_count or consumed_new != new_count:
            raise OutputError(
                f"hunk length does not match its header in {target}: "
                f"expected -{old_count} +{new_count}, got -{consumed_old} +{consumed_new}"
            )
    output.extend(source[cursor:])
    if not output:
        return ""
    return "\n".join(output) + "\n"


def _expect_line(source: list[str], index: int, expected: str, target: str) -> None:
    if index >= len(source) or source[index] != expected:
        actual = source[index] if index < len(source) else "<eof>"
        raise OutputError(
            f"diff context does not match {target}: expected {expected!r}, found {actual!r}"
        )
