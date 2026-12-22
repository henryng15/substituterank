"""E06-REQ-55 … REQ-57 (OQ-3, INV-2): the threshold selector needs L and picks the best validation nDCG@10 within it."""

from __future__ import annotations

import pytest

from substituterank.evaluation.cascade_report import CascadeRefused, threshold_choice

pytestmark = pytest.mark.unit

ROWS = [{"label": "t1", "signal": "entropy", "threshold": 0.9, "ndcg@10": 0.50, "p95_ms": 150.0},
        {"label": "t2", "signal": "entropy", "threshold": 0.5, "ndcg@10": 0.55, "p95_ms": 210.0},
        {"label": "t3", "signal": "margin", "threshold": 0.1, "ndcg@10": 0.48, "p95_ms": 120.0}]


def budget(ms: float | None) -> dict:
    return {"cascade": {"latency_budget_ms": ms}}


def test_missing_budget_names_oq3():
    for cfg in ({}, {"cascade": {}}, budget(None)):
        with pytest.raises(CascadeRefused, match="OQ-3") as err:
            threshold_choice(ROWS, cfg)
        assert err.value.code == "latency_budget_unset"


def test_best_ndcg_within_budget():
    out = threshold_choice(ROWS, budget(200))
    assert out == {"latency_budget_ms": 200.0, "status": "chosen", "chosen": "t1", "signal": "entropy",
                   "threshold": 0.9}


def test_no_config_meets_budget():
    out = threshold_choice(ROWS, budget(100))
    assert out["status"] == "no_config_meets_L" and out["chosen"] is None and out["threshold"] is None
