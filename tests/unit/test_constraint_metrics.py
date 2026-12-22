"""E02-REQ-21 … REQ-25: P-D constraint metrics on `pd_tiny` and exact-match span F1."""

from __future__ import annotations

import json

import pytest

from substituterank.evaluation.constraint_metrics import CONSTRAINT_TYPES, constraint_metrics, span_f1_by_side
from substituterank.evaluation.protocols import load_challenge_gold, pd_results
from tests.metrics_3q import PD_TINY

pytestmark = pytest.mark.unit
approx = lambda v: pytest.approx(v, abs=5e-7)  # noqa: E731


def _pd(k: int = 3) -> dict:
    items, _ = load_challenge_gold(PD_TINY / "FREEZE.json")
    system = json.loads((PD_TINY / "system.json").read_text())
    return constraint_metrics(pd_results(items, system), k)


@pytest.mark.fixture
def test_violation_rate():
    m = _pd()
    assert (m["n_results"], m["n_violated"]) == (6, 2)
    assert m["violation_rate"] == approx(0.333333)


@pytest.mark.fixture
def test_false_eligibility_rate():
    m = _pd()
    assert (m["n_eligible"], m["n_false_eligible"]) == (5, 1)
    assert m["false_eligibility_rate"] == approx(0.2)


@pytest.mark.fixture
def test_unknown_detection_rate():
    m = _pd()
    assert (m["n_gold_unknown"], m["n_detected_unknown"]) == (2, 1)
    assert m["unknown_detection_rate"] == approx(0.5)


@pytest.mark.fixture
def test_per_type_breakdown():
    m = _pd()
    assert list(m["per_type"]) == CONSTRAINT_TYPES
    assert m["per_type"]["negation"]["n_violated"] == 1 and m["per_type"]["numeric"]["n_violated"] == 1
    for count in ("n_results", "n_violated", "n_eligible", "n_false_eligible", "n_gold_unknown",
                  "n_detected_unknown"):
        assert sum(row[count] for row in m["per_type"].values()) == m[count]


def test_span_f1_exact_match():
    gold = {("power_w", 10, 14), ("length_m", 15, 17)}
    pred = {("power_w", 10, 14), ("length_m", 14, 17)}
    out = span_f1_by_side({"query": (gold, pred), "product": (gold, set())})
    assert out["query"]["power_w"]["f1"] == approx(1.0)
    assert out["query"]["length_m"]["f1"] == approx(0.0)
    assert out["product"]["power_w"]["f1"] == approx(0.0)  # scored separately from the query side
