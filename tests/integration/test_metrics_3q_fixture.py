"""E02-REQ-27 (OKR-4): every hand-computed value in metrics_3q/EXPECTED.md matches to six decimals."""

from __future__ import annotations

import json
import re

import pytest

from substituterank.evaluation.bootstrap import paired_bootstrap
from substituterank.evaluation.calibration import calibration
from substituterank.evaluation.classification import classification_metrics, task3_metrics
from substituterank.evaluation.constraint_metrics import constraint_metrics
from substituterank.evaluation.protocols import load_challenge_gold, pd_results
from tests import metrics_3q as fx

pytestmark = pytest.mark.fixture
VARIANTS = {"reversed_E": ("reversed", {"relevant_labels": ["E"]}),
            "reversed_sub": ("reversed", {"substitute_gains": {"E": 1.0, "S": 0.5, "C": 0.01, "I": 0.0}}),
            "reversed_cut2": ("reversed", {"mrr_cutoff": 2})}
CUTS = {"ndcg_cutoffs": [2, 10, 20], "recall_cutoffs": [1, 2, 10, 50, 100], "substitute_k": 2}


def expected() -> dict[str, float]:
    rows = re.findall(r"^\| ([\w@.]+) \| (-?\d+\.\d{6}) \|", (fx.FIXTURE / "EXPECTED.md").read_text(), re.M)
    return {key: float(value) for key, value in rows}


def computed(**base) -> dict[str, float]:
    out: dict[str, float] = {}
    runs = {r: (r, {}) for r in ("perfect", "reversed", "ties", "dups", "empty")} | VARIANTS
    for name, (run, cfg) in runs.items():
        result = fx.evaluate(run, **{**CUTS, **base, **cfg})
        for metric, value in result["metrics"].items():
            if isinstance(value, float):
                out[f"{name}.{metric}.mean"] = value
        for q, metrics in result["per_query"].items():
            out |= {f"{name}.{m}.{q}": v for m, v in metrics.items() if v is not None}
    for prefix, m in (("classification", classification_metrics(fx.GOLD, fx.PRED)),
                      ("task3", task3_metrics(fx.GOLD, fx.PRED))):
        out |= {f"{prefix}.f1.{c}": v["f1"] for c, v in m["per_class"].items()}
        out |= {f"{prefix}.macro_f1": m["macro_f1"], f"{prefix}.micro_f1": m["micro_f1"]}
    items, _ = load_challenge_gold(fx.PD_TINY / "FREEZE.json")
    pd_m = constraint_metrics(pd_results(items, json.loads((fx.PD_TINY / "system.json").read_text())), 3)
    out |= {f"pd.{k}": pd_m[k] for k in ("violation_rate", "false_eligibility_rate", "unknown_detection_rate")}
    out["calibration.ece"] = calibration(fx.CONFIDENCES, fx.CORRECT, 10)["ece"]
    ndcg = {r: {q: m["ndcg@10"] for q, m in fx.evaluate(r)["per_query"].items()} for r in ("perfect", "reversed")}
    out["bootstrap.delta_perfect_reversed"] = paired_bootstrap(ndcg["perfect"], ndcg["reversed"],
                                                               n_resamples=10, seed=7)["delta"]
    return out


def mismatches(values: dict[str, float]) -> list[str]:
    return [f"{k}: expected {v:.6f}, got {values.get(k)}" for k, v in expected().items()
            if k not in values or round(values[k], 6) != v]


def test_all_expected_values():
    assert len(expected()) >= 45
    assert mismatches(computed()) == []
    wrong_gain = {"E": 1.0, "S": 0.1, "C": 0.2, "I": 0.0}  # one changed gain must fail the run
    assert mismatches(computed(gains=wrong_gain))
