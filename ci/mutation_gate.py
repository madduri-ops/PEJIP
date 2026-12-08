"""Mutation score gate (docs/CODING_STANDARDS.md, section 7).

Reads ``mutmut results --all true`` on stdin, computes the share of mutants the
tests killed, and fails when it is below the committed baseline in
``.mutation-baseline.json``. The baseline only goes up: ``--update`` raises it
to the current score and refuses to lower it.

Usage::

    mutmut results --all true | python -m ci.mutation_gate
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import TextIO

# Mutants that were not tested (timeouts, no tests) count as not killed.
KILLED = frozenset({"killed"})
IGNORED = frozenset({"skipped", "not checked"})


class MutationError(Exception):
    """The results are empty or the baseline is malformed."""


def score(results: str) -> tuple[float, Counter[str]]:
    """Return the killed share and the count of each status."""
    statuses: Counter[str] = Counter()
    for line in results.splitlines():
        if ": " in line:
            statuses[line.rsplit(": ", 1)[1].strip()] += 1
    counted = sum(n for status, n in statuses.items() if status not in IGNORED)
    if not counted:
        msg = "no mutation results to score"
        raise MutationError(msg)
    killed = sum(n for status, n in statuses.items() if status in KILLED)
    return round(killed / counted, 4), statuses


def load_baseline(path: Path) -> float:
    """Read the committed minimum score."""
    data = json.loads(path.read_text(encoding="utf-8"))
    value = data.get("score") if isinstance(data, dict) else None
    if not isinstance(value, float | int) or not 0 <= value <= 1:
        msg = f"{path}: expected {{'score': <0..1>}}"
        raise MutationError(msg)
    return float(value)


def main(argv: list[str] | None = None, stdin: TextIO = sys.stdin) -> int:
    parser = argparse.ArgumentParser(description="Mutation score gate")
    parser.add_argument("--baseline", default=".mutation-baseline.json")
    parser.add_argument("--update", action="store_true")
    args = parser.parse_args(argv)
    path = Path(args.baseline)
    try:
        current, statuses = score(stdin.read())
        baseline = load_baseline(path)
    except MutationError as error:
        print(f"error: {error}")
        return 2
    print(f"Mutation score {current:.2%} (baseline {baseline:.2%}): {dict(statuses)}")
    if args.update:
        if current < baseline:
            print("refusing to lower the baseline")
            return 2
        path.write_text(json.dumps({"score": current}, indent=2) + "\n", encoding="utf-8")
        return 0
    if current < baseline:
        print("Mutation score dropped below the baseline: add tests that kill the survivors.")
        return 1
    if current > baseline:
        print("Score improved: raise the baseline with --update in a PR.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
