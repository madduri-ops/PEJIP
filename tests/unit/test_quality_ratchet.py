"""Tests for the shrink-only quality ratchet."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ci import quality_ratchet as qr


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_clean_code_has_no_offenders(tmp_path: Path) -> None:
    _write(tmp_path / "a.py", "def f(x):\n    return x\n")
    assert qr.python_metrics([tmp_path], tmp_path) == {}


def test_reports_each_limit(tmp_path: Path) -> None:
    branches = "".join(f"    if x == {i}:\n        return {i}\n" for i in range(11))
    nested = (
        "def deep(x):\n"
        + "".join("    " * (i + 1) + f"if x > {i}:\n" for i in range(5))
        + "    " * 6
        + "return x\n"
    )
    long_body = "".join(f"    y{i} = {i}\n" for i in range(61))
    source = (
        f"def branchy(x):\n{branches}    return x\n\n"
        "def many(a, b, c, d, e, f):\n    return a\n\n"
        f"{nested}\n"
        f"def long():\n{long_body}\n"
        "class K:\n    def method(self, a, b, c, d, e):\n        return a\n" + "\n" * 450
    )
    file = _write(tmp_path / "pkg" / "m.py", source)
    found = qr.python_metrics([file], tmp_path)
    assert found["pkg/m.py::branchy::complexity"] == 12
    assert found["pkg/m.py::many::params"] == 6
    assert found["pkg/m.py::deep::nesting"] == 5
    assert found["pkg/m.py::long::function-lines"] == 62
    assert found["pkg/m.py::file-lines"] > 500
    assert "pkg/m.py::K.method::params" not in found


def test_counts_mccabe_decisions_and_skips_nested_functions(tmp_path: Path) -> None:
    loops = "".join(f"    for a{i} in args:\n        assert a{i} and x\n" for i in range(10))
    source = (
        f"def f(*args, **kwargs):\n{loops}    return [y for y in args if y]\n\n"
        "def outer():\n"
        "    def inner(a, b, c, d, e, f):\n        return a\n"
        "    return inner\n"
    )
    found = qr.python_metrics([_write(tmp_path / "b.py", source)], tmp_path)
    assert found == {"b.py::f::complexity": 11, "b.py::outer.inner::params": 6}


def test_eslint_counts_rules_per_file(tmp_path: Path) -> None:
    report = [
        {
            "filePath": str(tmp_path / "src" / "a.js"),
            "messages": [
                {"ruleId": "complexity"},
                {"ruleId": "complexity"},
                {"ruleId": "no-unused-vars"},
                {"ruleId": None},
            ],
        },
        {"filePath": "src/b.js", "messages": [{"ruleId": "max-lines"}]},
    ]
    assert qr.eslint_metrics(report, tmp_path) == {
        "src/a.js::complexity": 2,
        "src/b.js::file-lines": 1,
    }


def test_eslint_rejects_bad_messages(tmp_path: Path) -> None:
    with pytest.raises(qr.RatchetError):
        qr.eslint_metrics([{"filePath": "a.js", "messages": "nope"}], tmp_path)
    with pytest.raises(qr.RatchetError, match="list of files"):
        qr.eslint_metrics({}, tmp_path)


def test_tsc_counts_errors_per_file() -> None:
    output = (
        "src/a.js(1,2): error TS2345: bad\n"
        "src/a.js(3,4): error TS7006: worse\n"
        "  continuation line\n"
        "src/b.jsx(9,1): error TS2322: x\n"
    )
    assert qr.tsc_metrics(output) == {"src/a.js::type-errors": 2, "src/b.jsx::type-errors": 1}


def test_compare_flags_worse_and_improved() -> None:
    result = qr.compare({"a": 3, "new": 1}, {"a": 2, "gone": 4})
    assert result.worse == ["a: 3 (baseline 2)", "new: 1 (baseline none)"]
    assert result.improved == ["gone: 0 (baseline 4)"]
    assert not result.ok
    assert qr.compare({"a": 1}, {"a": 1}).ok


def test_baseline_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "base.json"
    assert qr.load_baseline(path) == {}
    qr.write_baseline(path, {"a": 1}, {"a": 2})
    assert qr.load_baseline(path) == {"a": 1}
    with pytest.raises(qr.RatchetError, match="refusing"):
        qr.write_baseline(path, {"a": 5}, {"a": 1})
    path.write_text('{"a": "x"}', encoding="utf-8")
    with pytest.raises(qr.RatchetError, match="expected"):
        qr.load_baseline(path)


def test_main_python_gate(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src = _write(tmp_path / "m.py", "def f(a, b, c, d, e, f):\n    return a\n")
    base = tmp_path / "base.json"
    args = ["python", str(src), "--root", str(tmp_path), "--baseline", str(base)]
    assert qr.main(args) == 1
    assert "WORSE" in capsys.readouterr().out
    base.write_text(json.dumps({"m.py::f::params": 6, "old::params": 7}), encoding="utf-8")
    assert qr.main(args) == 1
    assert "Improved" in capsys.readouterr().out
    assert qr.main([*args, "--update"]) == 0
    assert qr.main(args) == 0
    assert "no change" in capsys.readouterr().out
    base.write_text("{}", encoding="utf-8")
    assert qr.main([*args, "--update"]) == 2


def test_main_eslint_and_tsc(tmp_path: Path) -> None:
    report = _write(tmp_path / "r.json", json.dumps([{"filePath": "a.js", "messages": []}]))
    tsc = _write(tmp_path / "t.txt", "")
    base = str(tmp_path / "none.json")
    assert qr.main(["eslint", str(report), "--baseline", base]) == 0
    assert qr.main(["tsc", str(tsc), "--baseline", base]) == 0


def test_elif_chain_is_not_nesting(tmp_path: Path) -> None:
    arms = "".join(f"    elif x == {i}:\n        return {i}\n" for i in range(5))
    source = f"def f(x):\n    if x:\n        return 0\n{arms}    return x\n"
    assert qr.python_metrics([_write(tmp_path / "e.py", source)], tmp_path) == {}


def test_init_creates_baseline_once(tmp_path: Path) -> None:
    src = _write(tmp_path / "m.py", "def f(a, b, c, d, e, f):\n    return a\n")
    base = tmp_path / "base.json"
    args = ["python", str(src), "--root", str(tmp_path), "--baseline", str(base), "--init"]
    assert qr.main(args) == 0
    assert qr.load_baseline(base) == {"m.py::f::params": 6}
    assert qr.main(args) == 2
