"""Shrink-only quality ratchet (docs/CODING_STANDARDS.md, sections 1 and 2).

Measures code against the size and complexity limits, or counts lint and type
errors per file, and compares the result with a committed baseline. The gate
fails when a new offender appears or an existing one gets worse. When an
offender improves or disappears, the gate fails too until the baseline is
lowered with ``--update``, so the baseline only ever shrinks.

Usage::

    python -m ci.quality_ratchet python src ci tests
    python -m ci.quality_ratchet eslint eslint-report.json --baseline .complexity-baseline.json
    python -m ci.quality_ratchet tsc tsc-output.txt --baseline .typecheck-baseline.json
    (add --update to lower the baseline; it refuses to raise any value.
     --init writes the first baseline and refuses if one already exists.)
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Final

LIMITS: Final = {
    "complexity": 10,
    "function-lines": 60,
    "file-lines": 500,
    "params": 5,
    "nesting": 4,
}
ESLINT_RULES: Final = {
    "complexity": "complexity",
    "max-lines-per-function": "function-lines",
    "max-lines": "file-lines",
    "max-params": "params",
    "max-depth": "nesting",
}
# Decision points as McCabe counts them (the same as Ruff's C901), so the
# numbers match what a Python developer's editor shows.
_BRANCHES: Final = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.ExceptHandler,
    ast.match_case,
)
_NESTING: Final = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.With,
    ast.AsyncWith,
    ast.Try,
    ast.Match,
)
_FUNCS: Final = (ast.FunctionDef, ast.AsyncFunctionDef)
_TSC_LINE: Final = re.compile(r"^(?P<path>[^(\s][^(]*)\(\d+,\d+\): error TS\d+:")

Metrics = dict[str, int]


class RatchetError(Exception):
    """The baseline file is malformed or an update would raise a value."""


@dataclass(frozen=True)
class Result:
    """Outcome of comparing current metrics with the baseline."""

    worse: list[str]
    improved: list[str]

    @property
    def ok(self) -> bool:
        return not self.worse and not self.improved


def _complexity(func: ast.AST) -> int:
    score = 1
    for node in ast.walk(func):
        if node is not func and isinstance(node, _FUNCS):
            continue
        if isinstance(node, _BRANCHES):
            score += 1
    return score


def _is_elif(parent: ast.AST, child: ast.AST) -> bool:
    return isinstance(parent, ast.If) and isinstance(child, ast.If) and parent.orelse == [child]


def _depth(node: ast.AST, level: int = 0) -> int:
    deepest = level
    for child in ast.iter_child_nodes(node):
        if isinstance(child, _FUNCS):
            continue
        if _is_elif(node, child):
            nested = level
        elif isinstance(child, _NESTING):
            nested = level + 1
        else:
            nested = level
        deepest = max(deepest, _depth(child, nested))
    return deepest


def _params(func: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    args = func.args
    names = [*args.posonlyargs, *args.args, *args.kwonlyargs]
    count = len([a for a in names if a.arg not in {"self", "cls"}])
    return count + (args.vararg is not None) + (args.kwarg is not None)


def _function_metrics(func: ast.FunctionDef | ast.AsyncFunctionDef, qualname: str) -> Metrics:
    measured = {
        "complexity": _complexity(func),
        "function-lines": (func.end_lineno or func.lineno) - func.lineno + 1,
        "params": _params(func),
        "nesting": _depth(func),
    }
    return {
        f"{qualname}::{metric}": value
        for metric, value in measured.items()
        if value > LIMITS[metric]
    }


def _walk(node: ast.AST, prefix: str) -> Metrics:
    found: Metrics = {}
    for child in ast.iter_child_nodes(node):
        if isinstance(child, _FUNCS):
            name = f"{prefix}{child.name}"
            found |= _function_metrics(child, name)
            found |= _walk(child, f"{name}.")
        elif isinstance(child, ast.ClassDef):
            found |= _walk(child, f"{prefix}{child.name}.")
        else:
            found |= _walk(child, prefix)
    return found


def python_metrics(paths: list[Path], root: Path) -> Metrics:
    """Return every Python limit breach under ``paths`` as ``key -> value``."""
    found: Metrics = {}
    files = sorted(f for p in paths for f in ([p] if p.is_file() else p.rglob("*.py")))
    for file in files:
        rel = file.resolve().relative_to(root.resolve()).as_posix()
        source = file.read_text(encoding="utf-8")
        lines = len(source.splitlines())
        if lines > LIMITS["file-lines"]:
            found[f"{rel}::file-lines"] = lines
        found |= {f"{rel}::{k}": v for k, v in _walk(ast.parse(source), "").items()}
    return found


def eslint_metrics(report: object, root: Path) -> Metrics:
    """Count limit breaches per file and rule in an ESLint JSON report."""
    if not isinstance(report, list):
        msg = "an ESLint JSON report is a list of files"
        raise RatchetError(msg)
    counts: Counter[str] = Counter()
    for entry in report:
        path = Path(str(entry["filePath"]))
        rel = path.relative_to(root.resolve()).as_posix() if path.is_absolute() else path.as_posix()
        messages = entry.get("messages", [])
        if not isinstance(messages, list):
            msg = f"{rel}: 'messages' is not a list"
            raise RatchetError(msg)
        for message in messages:
            metric = ESLINT_RULES.get(str(message.get("ruleId")))
            if metric:
                counts[f"{rel}::{metric}"] += 1
    return dict(counts)


def tsc_metrics(output: str) -> Metrics:
    """Count type errors per file in ``tsc --noEmit --pretty false`` output."""
    counts: Counter[str] = Counter()
    for line in output.splitlines():
        match = _TSC_LINE.match(line.strip())
        if match:
            counts[f"{match['path']}::type-errors"] += 1
    return dict(counts)


def compare(current: Metrics, baseline: Metrics) -> Result:
    """Compare metrics with the baseline; any difference needs attention."""
    worse = [
        f"{key}: {value} (baseline {baseline.get(key, 'none')})"
        for key, value in sorted(current.items())
        if value > baseline.get(key, 0)
    ]
    improved = [
        f"{key}: {current.get(key, 0)} (baseline {value})"
        for key, value in sorted(baseline.items())
        if current.get(key, 0) < value
    ]
    return Result(worse=worse, improved=improved)


def load_baseline(path: Path) -> Metrics:
    """Read a baseline file; a missing file is an empty baseline."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(
        isinstance(k, str) and isinstance(v, int) for k, v in data.items()
    ):
        msg = f"{path}: expected an object of name -> integer"
        raise RatchetError(msg)
    return data


def write_baseline(path: Path, current: Metrics, baseline: Metrics) -> None:
    """Lower the baseline to ``current``; refuse to raise or add anything."""
    result = compare(current, baseline)
    if result.worse:
        msg = "refusing to raise the baseline:\n  " + "\n  ".join(result.worse)
        raise RatchetError(msg)
    path.write_text(json.dumps(dict(sorted(current.items())), indent=2) + "\n", encoding="utf-8")


def _measure(args: argparse.Namespace) -> Metrics:
    root = Path(args.root)
    if args.kind == "python":
        return python_metrics([Path(p) for p in args.inputs], root)
    text = Path(args.inputs[0]).read_text(encoding="utf-8")
    if args.kind == "eslint":
        return eslint_metrics(json.loads(text), root)
    return tsc_metrics(text)


def _init(path: Path, current: Metrics) -> int:
    if path.exists():
        print(f"error: {path} exists; use --update to lower it")
        return 2
    path.write_text(json.dumps(dict(sorted(current.items())), indent=2) + "\n", encoding="utf-8")
    print(f"{path}: created with {len(current)} entries")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Shrink-only quality ratchet")
    parser.add_argument("kind", choices=["python", "eslint", "tsc"])
    parser.add_argument("inputs", nargs="+")
    parser.add_argument("--baseline", default=".complexity-baseline.json")
    parser.add_argument("--root", default=".")
    parser.add_argument("--update", action="store_true")
    parser.add_argument("--init", action="store_true")
    args = parser.parse_args(argv)
    baseline_path = Path(args.baseline)
    try:
        current = _measure(args)
        if args.init:
            return _init(baseline_path, current)
        baseline = load_baseline(baseline_path)
        if args.update:
            write_baseline(baseline_path, current, baseline)
            print(f"{baseline_path}: {len(current)} entries")
            return 0
    except RatchetError as error:
        print(f"error: {error}")
        return 2
    result = compare(current, baseline)
    for line in result.worse:
        print(f"WORSE than baseline: {line}")
    for line in result.improved:
        print(f"Improved, lower the baseline with --update: {line}")
    if result.ok:
        print(f"{baseline_path}: no change ({len(current)} known offenders)")
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
