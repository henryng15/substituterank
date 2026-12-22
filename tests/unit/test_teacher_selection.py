"""E04-REQ-35 … REQ-44, REQ-48: B4 selection rules on hand-made fixture values (not measurements, D-002)."""

from __future__ import annotations

from pathlib import Path

import pytest
import torch
import yaml

from substituterank.evaluation.report import ReportError
from substituterank.training import train_reranker as tr
from substituterank.training.teacher_selection import (
    SelectionError,
    check_focal_plan,
    check_one_seed_set,
    check_rerank_grid,
    check_shortfall,
    choose_imbalance,
    choose_rerank_k,
    result_rows,
    seed_limitations,
)
from tests.teacher_fixture import teacher_config, training_rows

pytestmark = pytest.mark.unit


def _ci(low: float, high: float) -> dict:
    return {"ci95_low": low, "ci95_high": high, "delta": (low + high) / 2}


def test_plain_ce_kept_when_ci_crosses_zero():
    out = choose_imbalance({"validation": {"inverse_frequency": _ci(-0.010, 0.030)}})
    assert out["imbalance"] == "ce"
    assert "[-0.0100, 0.0300]" in out["selection_reason"] and "validation" in out["selection_reason"]


def test_option_chosen_when_ci_above_zero():
    out = choose_imbalance({"validation": {"inverse_frequency": _ci(0.005, 0.040),
                                           "balanced_sampling": _ci(-0.002, 0.020)}})
    assert out["imbalance"] == "inverse_frequency"
    assert "[0.0050, 0.0400]" in out["selection_reason"]


def test_focal_refused_before_weighting_and_sampling():
    with pytest.raises(SelectionError) as err:
        check_focal_plan(["ce", "focal"], {"ce": {"macro_f1": 0.5}})
    assert "class weighting" in str(err.value) and "balanced_sampling" in str(err.value)


def test_focal_allowed_after_weighting_and_sampling():
    results = {"ce": {"macro_f1": 0.5}, "sqrt_inverse_frequency": {"macro_f1": 0.52},
               "balanced_sampling": {"macro_f1": 0.51}}
    check_focal_plan(["ce", "focal"], results)
    check_focal_plan(["ce", "inverse_frequency", "balanced_sampling", "focal"], {})  # planned before focal


def test_selection_refuses_non_validation_metrics():
    with pytest.raises(SelectionError, match="test_official"):
        choose_rerank_k({"test_official": {10: 0.7, 20: 0.8}})
    with pytest.raises(SelectionError, match="test_official"):
        choose_imbalance({"validation": {}, "test_official": {"inverse_frequency": _ci(0.1, 0.2)}})


def test_early_stop_on_configured_metric(tmp_path: Path):
    """Curve 0.30, 0.35, 0.34, 0.33 with patience 2 on macro_f1: stop after the fourth pass, keep the 0.35 step."""
    cfg = tr.check_config(yaml.safe_load(teacher_config(tmp_path, epochs=4, batch_size=2).read_text()))
    cfg["selection"].update(metric="macro_f1", patience=2)
    cfg["checkpoint"]["every_steps"] = 2
    curve = iter([0.30, 0.35, 0.34, 0.33, 0.99, 0.99])
    result = tr.fit(Path(cfg["model"]["model_dir"]), training_rows(), cfg, tmp_path / "run",
                    device=torch.device("cpu"), manifest={"artifact_id": "teacher-tiny"},
                    validate=lambda _m: {"macro_f1": next(curve), "ndcg@10": 0.5})
    assert [e["macro_f1"] for e in result.evals] == [0.30, 0.35, 0.34, 0.33]
    assert result.early_stopped_at == result.evals[-1]["step"] == result.steps
    assert tr.best_eval(result.evals, "macro_f1")["step"] == result.evals[1]["step"]
    assert not tr.should_stop(result.evals[:3], "macro_f1", 2) and not tr.should_stop(result.evals, "macro_f1", None)


def test_rerank_k_picked_by_validation_ndcg():
    out = choose_rerank_k({"validation": {10: 0.70, 20: 0.72, 50: 0.74, 100: 0.73}})
    assert out["rerank_k"] == 50
    assert out["validation_metrics"] == {"rerank_k=10": 0.70, "rerank_k=20": 0.72, "rerank_k=50": 0.74,
                                         "rerank_k=100": 0.73}
    assert "validation" in out["selection_reason"] and "ndcg@10" in out["selection_reason"]


def test_rerank_k_outside_sweep_rejected():
    with pytest.raises(SelectionError, match="10, 20, 50, 100"):
        check_rerank_grid([10, 30, 50])


def test_compared_configs_need_one_seed_set():
    with pytest.raises(SelectionError, match="seed set"):
        check_one_seed_set({"B4-esci": [13, 42, 7], "B4": [13, 42]})
    assert check_one_seed_set({"B4-esci": [13, 42, 7], "B4": [7, 13, 42]}) == [7, 13, 42]


def test_single_seed_limitation_stated():
    (statement,) = seed_limitations([13])
    assert "single-seed" in statement and "[13]" in statement
    assert seed_limitations([13, 42, 7]) == []


def test_shortfall_requires_error_analysis():
    entry = {"systems": ["B4", "RRF"], "metric": "ndcg@10", "paired_ci": {"ci95_low": -0.004, "ci95_high": 0.01}}
    report = {"comparisons": [entry]}
    with pytest.raises(ReportError, match="error analysis"):
        check_shortfall(report)
    check_shortfall({**report, "error_analysis": {"by_category": {"cable": {}}, "by_source_bucket": {"other": {}}}})
    check_shortfall({"comparisons": [{**entry, "paired_ci": {"ci95_low": 0.002, "ci95_high": 0.01}}]})


def test_negative_result_kept_in_report():
    runs = [{"system_id": "B4-esci", "run_id": "r1", "run_record": "experiments/r1/run.json", "outcome": "improved"},
            {"system_id": "B4-rank-l1.0", "run_id": "r2", "run_record": "experiments/r2/run.json",
             "outcome": "negative"}]
    rows = result_rows(runs)
    assert [(r["system_id"], r["outcome"], r["run_record"]) for r in rows] == [
        ("B4-esci", "improved", "experiments/r1/run.json"), ("B4-rank-l1.0", "negative", "experiments/r2/run.json")]
