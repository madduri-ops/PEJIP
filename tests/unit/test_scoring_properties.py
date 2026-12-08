"""Property-based tests for the scoring formulas (docs/CODING_STANDARDS.md, section 8).

Each test states an invariant that must hold for every input, and Hypothesis
searches for a counterexample: bounds, order independence and monotonicity.
"""

from __future__ import annotations

import random
from typing import get_args

from hypothesis import given
from hypothesis import strategies as st

from pejip import scoring
from pejip.analysis import (
    Category,
    Classification,
    Importance,
    Requirement,
    RequirementMatch,
    Strength,
)
from tests import factories as f

BANDS = ("LOW", "MEDIUM", "HIGH", "IMMEDIATE")
THRESHOLDS = {"IMMEDIATE": 85.0, "HIGH": 72.0, "MEDIUM": 55.0}


@st.composite
def pairs(draw: st.DrawFn) -> list[tuple[Requirement, RequirementMatch]]:
    count = draw(st.integers(min_value=0, max_value=8))
    result = []
    for i in range(count):
        rid = f"R{i}"
        req = Requirement.model_validate(
            f.requirement(
                rid,
                category=draw(st.sampled_from(get_args(Category))),
                classification=draw(st.sampled_from(get_args(Classification))),
                importance=draw(st.sampled_from(get_args(Importance))),
            )
        )
        match = RequirementMatch.model_validate(
            f.match(rid, draw(st.sampled_from(get_args(Strength))))
        )
        result.append((req, match))
    return result


@given(pairs())
def test_weighted_strength_is_a_bounded_mean(
    items: list[tuple[Requirement, RequirementMatch]],
) -> None:
    value, _ = scoring._weighted_strength(items)
    known = [m for _, m in items if m.match_strength in scoring.STRENGTH_VALUE]
    if not known:
        assert value is None
    else:
        assert value is not None
        assert 0.0 <= value <= 1.0


@given(pairs(), st.randoms(use_true_random=False))
def test_weighted_strength_ignores_order(
    items: list[tuple[Requirement, RequirementMatch]], rng: random.Random
) -> None:
    shuffled = list(items)
    rng.shuffle(shuffled)
    before, _ = scoring._weighted_strength(items)
    after, _ = scoring._weighted_strength(shuffled)
    if before is None:
        assert after is None
    else:
        assert after is not None
        assert abs(before - after) < 1e-9


@given(st.integers(min_value=0, max_value=3650), st.integers(min_value=0, max_value=3650))
def test_freshness_never_rises_with_age(a: int, b: int) -> None:
    younger, older = sorted((a, b))
    assert 0.0 < scoring._freshness(older) <= scoring._freshness(younger) <= 1.0


@given(
    st.floats(min_value=0, max_value=100, allow_nan=False),
    st.floats(min_value=0, max_value=100, allow_nan=False),
)
def test_band_never_drops_as_score_rises(a: float, b: float) -> None:
    low, high = sorted((a, b))
    assert BANDS.index(scoring._band(low, THRESHOLDS)) <= BANDS.index(
        scoring._band(high, THRESHOLDS)
    )
