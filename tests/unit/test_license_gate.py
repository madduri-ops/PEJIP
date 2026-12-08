"""Tests for the dependency license gate."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ci import license_gate as lg


@pytest.mark.parametrize(
    ("expression", "ok"),
    [
        ("MIT", True),
        ("MIT License", True),
        ("Apache Software License", True),
        ("(MIT OR GPL-3.0-only)", True),
        ("MIT AND BSD-3-Clause", True),
        ("MIT AND GPL-2.0-only", False),
        ("Apache-2.0*", True),
        ("BSD License; MIT License", True),
        ("GPL-3.0-only", False),
        ("AGPL-3.0-or-later", False),
        ("LGPL-2.1-only", False),
        ("UNKNOWN", False),
        ("UNLICENSED", False),
        ("", False),
    ],
)
def test_allowed(expression: str, ok: bool) -> None:
    assert lg.allowed(expression) is ok


def test_readers() -> None:
    assert lg.from_pip([{"Name": "a", "Version": "1", "License": "MIT"}]) == {"a@1": "MIT"}
    npm = {"x@1.0.0": {"licenses": ["MIT", "ISC"]}, "y@2": {"licenses": "BSD"}, "z@3": "?"}
    assert lg.from_npm(npm) == {"x@1.0.0": "MIT OR ISC", "y@2": "BSD", "z@3": "UNKNOWN"}
    with pytest.raises(lg.LicenseError):
        lg.from_pip({})
    with pytest.raises(lg.LicenseError):
        lg.from_npm([])


def test_exceptions(tmp_path: Path) -> None:
    path = tmp_path / "ex.json"
    assert lg.load_exceptions(path) == {}
    path.write_text(json.dumps({"@scope/pkg": {"license": "LGPL-3.0", "reason": "dev only"}}))
    exceptions = lg.load_exceptions(path)
    packages = {"@scope/pkg@1.2.3": "LGPL-3.0", "other@1": "GPL-3.0", "ok@1": "MIT"}
    assert lg.violations(packages, exceptions) == ["other@1: GPL-3.0"]
    assert lg.violations({"@scope/pkg@1.2.3": "GPL-3.0"}, exceptions) == [
        "@scope/pkg@1.2.3: GPL-3.0"
    ]
    assert lg.violations({"u@1": ""}, {}) == ["u@1: UNKNOWN"]
    path.write_text(json.dumps({"a": {"license": "X"}}))
    with pytest.raises(lg.LicenseError, match="reason"):
        lg.load_exceptions(path)
    path.write_text("[]")
    with pytest.raises(lg.LicenseError, match="object"):
        lg.load_exceptions(path)


def test_main(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = tmp_path / "good.json"
    good.write_text(json.dumps([{"Name": "a", "Version": "1", "License": "MIT"}]))
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"g@1": {"licenses": "GPL-3.0"}}))
    ex = str(tmp_path / "none.json")
    assert lg.main(["pip", str(good), "--exceptions", ex]) == 0
    assert "all allowed" in capsys.readouterr().out
    assert lg.main(["npm", str(bad), "--exceptions", ex]) == 1
    assert "Not allowed: g@1" in capsys.readouterr().out
    assert lg.main(["npm", str(good), "--exceptions", ex]) == 2
