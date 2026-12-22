"""E06-REQ-37, REQ-40 (OKR-9): student ÷ teacher nDCG@10 with a paired-bootstrap 95% CI; unset threshold."""

from __future__ import annotations

import pytest

from substituterank.evaluation.distill_metrics import okr9_thresholds, retention

pytestmark = pytest.mark.unit

STUDENT = {"q1": 0.40, "q2": 0.50, "q3": 0.45, "q4": 0.45}  # mean 0.45
TEACHER = {"q1": 0.50, "q2": 0.55, "q3": 0.45, "q4": 0.50}  # mean 0.50


def test_retention_ratio_with_ci():
    out = retention(STUDENT, TEACHER, n_resamples=1000, seed=0, threshold=0.95)
    assert out["ratio"] == pytest.approx(0.90) and out["ci95_low"] <= 0.90 <= out["ci95_high"]
    assert out["ci95_low"] < out["ci95_high"] and out["n_queries"] == 4 and out["seed"] == 0
    assert out["student_ndcg@10"] == pytest.approx(0.45) and out["teacher_ndcg@10"] == pytest.approx(0.50)
    assert out["verdict"] == "not_met" and out["paired"] is True
    assert retention(STUDENT, TEACHER, n_resamples=1000, seed=0, threshold=0.85)["verdict"] == "met"
    with pytest.raises(ValueError, match="q9"):
        retention({**STUDENT, "q9": 0.1}, TEACHER, n_resamples=10, seed=0, threshold=None)


def test_threshold_unset_verdict():
    retention_t, speedup_t = okr9_thresholds({"okr9": {"speedup_threshold": 5.0}})
    assert retention_t is None and speedup_t == 5.0
    out = retention(STUDENT, TEACHER, n_resamples=200, seed=0, threshold=retention_t)
    assert out["verdict"] == "threshold_unset" and out["ratio"] == pytest.approx(0.90)
    assert okr9_thresholds({}) == (None, None)
