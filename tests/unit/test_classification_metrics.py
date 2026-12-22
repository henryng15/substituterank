"""E02-REQ-18 … REQ-20: ESCI and Task 3 classification metrics."""

from __future__ import annotations

import warnings

import pytest

from substituterank.evaluation.classification import classification_metrics, task3_metrics
from tests.metrics_3q import GOLD, PRED

pytestmark = pytest.mark.unit
approx = lambda v: pytest.approx(v, abs=5e-7)  # noqa: E731


@pytest.mark.fixture
def test_esci_macro_micro_f1():
    m = classification_metrics(GOLD, PRED)
    assert {k: v["f1"] for k, v in m["per_class"].items()} == \
        {"E": approx(0.8), "S": approx(0.666667), "C": approx(0.0), "I": approx(0.666667)}
    assert m["macro_f1"] == approx(0.533333)
    assert m["micro_f1"] == approx(0.666667)
    assert m["confusion_matrix"][0] == [2, 1, 0, 0]
    assert m["per_class"]["E"]["precision"] == approx(1.0) and m["per_class"]["E"]["recall"] == approx(2 / 3)


@pytest.mark.fixture
def test_task3_s_vs_not_s():
    m = task3_metrics(GOLD, PRED)
    assert m["per_class"]["S"]["f1"] == approx(0.666667)
    assert m["per_class"]["not_S"]["f1"] == approx(0.888889)
    assert m["macro_f1"] == approx(0.777778)
    assert m["micro_f1"] == approx(0.833333)


def test_zero_division_is_zero():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        m = classification_metrics(GOLD, PRED)
    assert m["per_class"]["C"]["precision"] == 0.0
    assert classification_metrics(["E"], ["S"])["per_class"]["C"] == {"precision": 0.0, "recall": 0.0, "f1": 0.0}
