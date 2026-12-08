"""Guardrail against quietly loosened gates (docs/CODING_STANDARDS.md, section 5).

Scans the lines a change adds and fails on anything that silences a check:
``|| true``, ``continue-on-error``, ``--exit-code 0``, ``noqa``,
``type: ignore``, ``eslint-disable``, ``@ts-ignore``, ``@ts-nocheck``,
``@ts-expect-error``, ``pragma: no cover``, ``nosec`` and ``nosemgrep``. A
line is allowed when it also carries ``reason:`` followed by an explanation,
so every exception is visible and justified in review.

Usage::

    git diff -U0 origin/main...HEAD | python -m ci.guardrails
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from typing import Final, TextIO

PATTERNS: Final = {
    "|| true": re.compile(r"\|\|\s*true\b"),
    "continue-on-error": re.compile(r"continue-on-error\s*:\s*true"),
    "--exit-code 0": re.compile(r"--exit-code[ =]0\b"),
    "noqa": re.compile(r"#\s*noqa\b", re.IGNORECASE),
    "type: ignore": re.compile(r"#\s*type:\s*ignore\b"),
    "eslint-disable": re.compile(r"eslint-disable"),
    "@ts-ignore": re.compile(r"@ts-(ignore|nocheck|expect-error)\b"),
    "pragma: no cover": re.compile(r"pragma:\s*no\s*cover"),
    "nosec": re.compile(r"#\s*nosec\b|nosemgrep"),
}
REASON: Final = re.compile(r"reason:\s*\S{3,}")
# Files that describe the guardrail itself, and prose, may name the patterns.
EXEMPT: Final = re.compile(
    r"(^|/)(guardrails\.py|test_guardrails\.py|guardrails\.test\.\w+)$|\.md$"
)


@dataclass(frozen=True)
class Finding:
    """One added line that silences a check without a reason."""

    path: str
    line: int
    pattern: str
    text: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: '{self.pattern}' without a 'reason:' comment: {self.text}"


def _check_line(path: str, line_no: int, text: str) -> list[Finding]:
    if REASON.search(text):
        return []
    return [
        Finding(path, line_no, name, text.strip())
        for name, pattern in PATTERNS.items()
        if pattern.search(text)
    ]


def scan(diff: str) -> list[Finding]:
    """Return the added lines in a unified diff that break the guardrail."""
    findings: list[Finding] = []
    path = ""
    line_no = 0
    for raw in diff.splitlines():
        hunk = re.match(r"^@@ -\S+ \+(\d+)", raw)
        if raw.startswith("+++ "):
            target = raw[4:].strip()
            path = target.removeprefix("b/")
        elif hunk:
            line_no = int(hunk.group(1))
        elif raw.startswith("+"):
            if not EXEMPT.search(path):
                findings += _check_line(path, line_no, raw[1:])
            line_no += 1
        elif raw.startswith(" "):
            line_no += 1
    return findings


def main(stdin: TextIO = sys.stdin) -> int:
    findings = scan(stdin.read())
    for finding in findings:
        print(finding)
    if findings:
        print(
            "Each silenced check needs 'reason: <why>' on the same line, and a gate "
            "loosened in CI needs Babu's approval in the PR (docs/CODING_STANDARDS.md, section 5)."
        )
        return 1
    print("Guardrails: no silenced checks added.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
