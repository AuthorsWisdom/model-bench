import json
from pathlib import Path

import pytest

from model_bench.parse import OutputError, apply_unified_diff, files_from_model


def test_raw_json_files():
    text = json.dumps({"files": [{"path": "double.py", "content": "x = 1\n"}]})
    writes = files_from_model(text, Path("."))
    assert [(item.path, item.content) for item in writes] == [("double.py", "x = 1\n")]


def test_fenced_json_and_single_object():
    fenced = 'Here you go:\n```json\n{"files": [{"path": "a.py", "content": "A"}]}\n```\n'
    writes = files_from_model(fenced, Path("."))
    assert writes[0].path == "a.py"
    single = files_from_model('{"path": "b.py", "content": "B"}', Path("."))
    assert single[0].content == "B"


def test_rejects_prose_and_empty():
    with pytest.raises(OutputError):
        files_from_model("I would write the function like this.", Path("."))
    with pytest.raises(OutputError):
        files_from_model("   ", Path("."))


def test_unified_diff_replaces_a_line(tmp_path: Path):
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    (sandbox / "double.py").write_text(
        "def double(n: int) -> int:\n    raise NotImplementedError\n",
        encoding="utf-8",
    )
    diff = """\
diff --git a/double.py b/double.py
--- a/double.py
+++ b/double.py
@@ -1,2 +1,2 @@
 def double(n: int) -> int:
-    raise NotImplementedError
+    return n * 2
"""
    writes = files_from_model(diff, sandbox)
    assert writes[0].path == "double.py"
    assert "return n * 2" in writes[0].content
    assert "NotImplementedError" not in writes[0].content


def test_fenced_diff_and_new_file(tmp_path: Path):
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    diff = """\
```diff
--- /dev/null
+++ b/created.py
@@ -0,0 +1,1 @@
+print("hi")
```
"""
    writes = files_from_model(diff, sandbox)
    assert writes[0].path == "created.py"
    assert writes[0].content == 'print("hi")\n'


def test_diff_context_mismatch(tmp_path: Path):
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    (sandbox / "double.py").write_text("other\n", encoding="utf-8")
    diff = """\
--- a/double.py
+++ b/double.py
@@ -1,1 +1,1 @@
-missing
+return n * 2
"""
    with pytest.raises(OutputError, match="does not match"):
        apply_unified_diff(diff, sandbox)


def test_rejects_too_many_files():
    payload = {"files": [{"path": f"f{i}.py", "content": "x"} for i in range(51)]}
    with pytest.raises(OutputError, match="more than"):
        files_from_model(json.dumps(payload), Path("."))
