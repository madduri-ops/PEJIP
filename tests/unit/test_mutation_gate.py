"""Tests for the mutation score gate."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from ci import mutation_gate as mg

RESULTS = """\
    pejip.scoring.x_a__mutmut_1: killed
    pejip.scoring.x_a__mutmut_2: killed
    pejip.scoring.x_a__mutmut_3: killed
    pejip.scoring.x_a__mutmut_4: survived
    pejip.scoring.x_a__mutmut_5: skipped
    a header line
"""


def test_score_counts_statuses() -> None:
    value, statuses = mg.score(RESULTS)
    assert value == 0.75
    assert statuses["skipped"] == 1
    with pytest.raises(mg.MutationError):
        mg.score("x: skipped\n")


def test_load_baseline(tmp_path: Path) -> None:
    path = tmp_path / "b.json"
    path.write_text('{"score": 1}')
    assert mg.load_baseline(path) == 1.0
    for bad in ('{"score": 2}', '{"score": "x"}', "[]"):
        path.write_text(bad)
        with pytest.raises(mg.MutationError):
            mg.load_baseline(path)


@pytest.mark.parametrize(
    ("baseline", "update", "code", "after"),
    [
        (0.75, False, 0, 0.75),
        (0.5, False, 0, 0.5),
        (0.9, False, 1, 0.9),
        (0.5, True, 0, 0.75),
        (0.9, True, 2, 0.9),
    ],
)
def test_main(tmp_path: Path, baseline: float, update: bool, code: int, after: float) -> None:
    path = tmp_path / "b.json"
    path.write_text(json.dumps({"score": baseline}))
    args = ["--baseline", str(path), *(["--update"] if update else [])]
    assert mg.main(args, io.StringIO(RESULTS)) == code
    assert mg.load_baseline(path) == after


def test_main_reports_bad_input(tmp_path: Path) -> None:
    path = tmp_path / "missing.json"
    path.write_text("{}")
    assert mg.main(["--baseline", str(path)], io.StringIO(RESULTS)) == 2
