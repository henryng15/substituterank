"""E06-REQ-66 … REQ-68 (OKR-8, OKR-10): non-dominated points, the chosen configuration and the S5 exit verdict."""

from __future__ import annotations

import pytest

from substituterank.evaluation.cascade_report import pareto, s5_verdict

pytestmark = pytest.mark.unit

POINTS = [{"label": "A", "ndcg@10": 0.50, "p95_ms": 150.0}, {"label": "B", "ndcg@10": 0.55, "p95_ms": 210.0},
          {"label": "C", "ndcg@10": 0.48, "p95_ms": 180.0}]


def test_non_dominated_points():
    flags = {p["label"]: p["non_dominated"] for p in pareto(POINTS, 200.0)}
    assert flags == {"A": True, "B": True, "C": False}   # C: A is better and faster


def test_chosen_within_budget():
    assert [p["label"] for p in pareto(POINTS, 200.0) if p["chosen"]] == ["A"]
    assert not any(p["chosen"] for p in pareto(POINTS, 100.0))


def test_s5_verdict_lists_criteria():
    chosen = {"label": "A", "ndcg@10": 0.45, "p95_ms": 150.0}
    teacher = {"label": "teacher_only", "ndcg@10": 0.50, "p95_ms": 400.0}
    out = s5_verdict(chosen, teacher, 200.0, 0.85)
    assert out["beats_teacher_only"] is True
    c = out["criteria"]
    assert (c["p95_within_L"]["value"], c["p95_within_L"]["target"]) == (150.0, 200.0)
    assert c["p95_below_teacher_only"]["target"] == 400.0
    assert c["retention"]["value"] == pytest.approx(0.90) and c["retention"]["target"] == 0.85
    assert {v["verdict"] for v in c.values()} == {"met"}
    unset = s5_verdict(chosen, teacher, 200.0, None)
    assert unset["criteria"]["retention"]["verdict"] == "threshold_unset"
    assert unset["beats_teacher_only"] == "threshold_unset"
    slow = s5_verdict({**chosen, "p95_ms": 450.0}, teacher, 500.0, 0.85)
    assert slow["beats_teacher_only"] is False and slow["criteria"]["p95_below_teacher_only"]["verdict"] == "not_met"
