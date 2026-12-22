"""E06-REQ-62 … REQ-64 (OKR-10): per-threshold cascade rows with wrong-route cost, the risk–coverage curve and the
threshold-router shortfall. Fixture values, hand-computed."""

from __future__ import annotations

import pytest

from substituterank.evaluation.cascade_report import cascade_report, cascade_row, risk_coverage

pytestmark = pytest.mark.unit


def test_cascade_row_and_wrong_route_cost():
    # q1, q2 answered by the student (teacher − student: +0.1, −0.05); q3, q4 routed (teacher better on q3 only)
    student = {"q1": 0.5, "q2": 0.6, "q3": 0.4, "q4": 0.5}
    teacher = {"q1": 0.6, "q2": 0.55, "q3": 0.7, "q4": 0.5}
    routed = {"q1": False, "q2": False, "q3": True, "q4": True}
    row = cascade_row(student, teacher, routed, {"mean_ms": 90.0, "p95_ms": 150.0, "p99_ms": 180.0})
    assert row["wrong_route_cost"] == {"missed_gain": pytest.approx(0.05), "wasted_route_fraction": 0.5}
    assert row["ndcg@10"] == pytest.approx((0.5 + 0.6 + 0.7 + 0.5) / 4) and row["routed_fraction"] == 0.5
    assert (row["mean_ms"], row["p95_ms"], row["p99_ms"], row["n_queries"]) == (90.0, 150.0, 180.0, 4)


def test_risk_coverage_points():
    rows = [{"label": f"r{i}", "routed_fraction": f, "ndcg@10": n} for i, (f, n) in
            enumerate([(0.1, 0.50), (0.3, 0.53), (0.6, 0.55)])]
    assert risk_coverage(rows) == [{"label": "r0", "coverage": 0.9, "ndcg@10": 0.50},
                                   {"label": "r1", "coverage": 0.7, "ndcg@10": 0.53},
                                   {"label": "r2", "coverage": 0.4, "ndcg@10": 0.55}]


def test_shortfall_recorded():
    # Good-target fixture: L 200 ms, retention ≥ 0.95. The best threshold row keeps 0.45 / 0.50 = 0.90.
    cfg = {"cascade": {"latency_budget_ms": 200}, "okr9": {"retention_threshold": 0.95}}
    reference = {"label": "teacher_only", "ndcg@10": 0.50, "p95_ms": 400.0}
    rows = [{"label": "entropy-r10", "signal": "entropy", "threshold": 1.1, "routed_fraction": 0.1, "ndcg@10": 0.45,
             "p95_ms": 150.0}]
    out = cascade_report(rows, reference, cfg)
    assert out["threshold_choice"]["chosen"] == "entropy-r10"
    assert out["threshold_shortfall"] == {"retention": {"value": pytest.approx(0.9), "target": 0.95,
                                                        "verdict": "not_met", "gap": pytest.approx(0.05)}}
    met = cascade_report(rows, reference, {**cfg, "okr9": {"retention_threshold": 0.85}})
    assert met["threshold_shortfall"] is None and met["threshold_verdict"]["beats_teacher_only"] is True
    none = cascade_report(rows, reference, {**cfg, "cascade": {"latency_budget_ms": 100}})
    assert none["threshold_shortfall"] == {"reason": "no_config_meets_L"}
