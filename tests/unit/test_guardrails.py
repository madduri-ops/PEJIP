"""Tests for the silenced-check guardrail."""

from __future__ import annotations

import io

import pytest

from ci import guardrails

DIFF = """\
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -10,0 +11,4 @@ jobs:
+        run: npm audit || true
+        continue-on-error: true  # reason: upstream outage tracked in issue 12
 context line
+        run: zap --exit-code 0
--- a/src/app.py
+++ b/src/app.py
@@ -1 +1,2 @@
-old = 1
+x = eval(s)  # noqa: S307
+y = f()  # type: ignore[no-untyped-call]
--- a/src/ui.jsx
+++ b/src/ui.jsx
@@ -5,0 +6,3 @@
+// eslint-disable-next-line no-console
+// @ts-ignore
+/* istanbul */ z(); // pragma: no cover  # nosec
--- a/docs/policy.md
+++ b/docs/policy.md
@@ -1,0 +2 @@
+Never write `|| true` in CI.
--- a/deleted.txt
+++ /dev/null
"""


def test_scan_reports_each_pattern_with_line_numbers() -> None:
    found = guardrails.scan(DIFF)
    summary = [(f.path, f.line, f.pattern) for f in found]
    assert summary == [
        (".github/workflows/ci.yml", 11, "|| true"),
        (".github/workflows/ci.yml", 14, "--exit-code 0"),
        ("src/app.py", 1, "noqa"),
        ("src/app.py", 2, "type: ignore"),
        ("src/ui.jsx", 6, "eslint-disable"),
        ("src/ui.jsx", 7, "@ts-ignore"),
        ("src/ui.jsx", 8, "pragma: no cover"),
        ("src/ui.jsx", 8, "nosec"),
    ]
    assert "without a 'reason:' comment" in str(found[0])


def test_main_passes_clean_diff(capsys: pytest.CaptureFixture[str]) -> None:
    assert guardrails.main(io.StringIO("+++ b/a.py\n@@ -0,0 +1 @@\n+x = 1\n")) == 0
    assert "no silenced checks" in capsys.readouterr().out


def test_main_fails_on_findings(capsys: pytest.CaptureFixture[str]) -> None:
    assert guardrails.main(io.StringIO(DIFF)) == 1
    assert "needs 'reason: <why>'" in capsys.readouterr().out
