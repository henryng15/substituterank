"""E04-REQ-59, 60, 63 … 66: the real B5 report (`teacher_report b5`) and the B5 freeze record.

Real-run rows: `gate`, `needs_data`, `slow`; each skips until its runs exist. The `check_*` helpers are shared
with tests/integration/test_b5_report.py, which runs them on the fixture workspace."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.common.config import load_config
from substituterank.evaluation.teacher_report import HEAD2_FIELDS
from substituterank.training.teacher_selection import check_selection_reason
from tests.conftest import REPO_ROOT
from tests.gates.test_teacher_reports import _cmp, _paired
from tests.gates.test_teacher_runs import check_freeze_record

pytestmark = [pytest.mark.gate, pytest.mark.needs_data, pytest.mark.slow]

CFG = REPO_ROOT / "configs" / "b5_eval.yaml"
ROLES = ["ESCI alone", "ranking alone", "constraint alone", "B4: ESCI + ranking", "B5: ESCI + ranking + constraint"]


def _pa(out: dict) -> dict:
    return next(v for k, v in out.items() if k.startswith("P-A/"))


def _b4(out: dict) -> str:
    return next(r["system_id"] for r in out["ablation_table"] if r["role"] == ROLES[3])


def check_lambda_table(out: dict) -> None:
    lam, sel = out["lambda_sensitivity"], out["selections"]["lambdas"]
    searched = [r for r in lam["rows"] if r["searched"]]
    assert searched and len(searched) == len(sel["grid"]) and sel["metric"] == lam["metric"]
    for r in lam["rows"]:
        assert r["ndcg@10"] is not None and r["macro_f1"] is not None and r["lambda_2"] > 0
        assert (r["lambda_1"] > 0) == r["searched"]
    assert {(r["lambda_1"], r["lambda_2"]) for r in searched} == {(g["lambda_1"], g["lambda_2"]) for g in sel["grid"]}
    check_selection_reason(sel["selection_reason"])


def check_ablation_table(out: dict, min_resamples: int = 1000) -> None:
    table = {r["role"]: r for r in out["ablation_table"]}
    assert list(table) == ROLES
    assert len({r["candidate_sha256"] for r in table.values() if r["role"] != "constraint alone"}) == 1
    assert len({r["seed"] for r in table.values()}) == 1
    pa = _pa(out)
    for role in ("ESCI alone", "ranking alone", "B4: ESCI + ranking"):
        _paired(_cmp(pa, "B5", table[role]["system_id"], "ndcg@10"), min_resamples)
    (head2,) = out["head2_quality"]["comparisons"]
    assert head2["systems"] == ["B5", "constraint-alone"] and head2["paired"] is True
    assert head2["n_resamples"] >= min_resamples and head2["ci95_low"] <= head2["delta"] <= head2["ci95_high"]


def check_head2_counter_metrics(out: dict) -> None:
    rows = out["head2_quality"]["rows"]
    assert {r["system_id"] for r in rows} == {"B5", "constraint-alone"}
    for r in rows:
        assert set(HEAD2_FIELDS) <= set(r) and r["gold_source"] == out["head2_quality"]["challenge_freeze_sha256"]
    b5 = next(r for r in rows if r["system_id"] == "B5")
    assert b5["ndcg@10"] is not None and b5["suitable@10"] is not None


SUITABLE = ("suitable@10", "substitute_precision@10", "substitute_recall@10")


def check_suitable(out: dict, min_resamples: int = 1000, metrics: tuple[str, ...] = SUITABLE) -> None:
    pa = _pa(out)
    for metric in metrics:
        _paired(_cmp(pa, "B5", _b4(out), metric), min_resamples)


def check_b5_freeze(record: dict, models_dir: Path, cfg: dict) -> None:
    assert record["heads"] == ["esci", "rank", "constraint"] and record["selection_reason"]
    check_freeze_record(record, models_dir, cfg)   # manifest SHA-256, validation reason, AD-9 load check


# --- real runs ------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def out() -> dict:
    runs = sorted((REPO_ROOT / "experiments").glob("*-eval-b5-validation-report-s*"))
    if not runs:
        pytest.skip("no b5-validation-report run yet (teacher_report b5)")
    return json.loads((runs[-1] / "metrics.json").read_text())


def _need(out: dict, *sections: str) -> None:
    missing = [p for p in out["pending"] if any(p.startswith(s) for s in sections)]
    if missing:
        pytest.skip(f"report sections pending: {missing}")


def test_lambda_sensitivity_table_complete(out):
    check_lambda_table(out)


def test_single_vs_multi_task_ablation(out):
    _need(out, "B4", "rank-alone", "constraint-alone", "Head 2 quality")
    check_ablation_table(out)


def test_evaluator_alone_vs_evaluator_plus_head2(out):
    _need(out, "P-D evaluator")
    table = out["P-D/head2_ablation"]
    assert table["challenge_freeze_sha256"]
    for t in ("numeric", "categorical", "negation", "compatibility", "compound", "unit", "missing"):
        row = table["per_type"][t]
        for system in ("evaluator", "evaluator+head2"):
            assert {"false_eligibility_rate", "violation_rate"} <= set(row[system])
        assert row["paired_ci"]["paired"] is True


def test_head2_counter_metrics_present(out):
    _need(out, "Head 2 quality", "Suitable@10")
    check_head2_counter_metrics(out)


def test_b5_vs_b4_suitable_at_10(out):
    _need(out, "Suitable@10", "B4")
    check_suitable(out)


def test_b5_freeze_record_complete():
    frozen = sorted((REPO_ROOT / "experiments").glob("*-reranker-b5-freeze-*/run.json"))
    if not frozen:
        pytest.skip("B5 not frozen yet (teacher_report freeze --system B5)")
    check_b5_freeze(json.loads(frozen[-1].read_text()), REPO_ROOT / "models", load_config(CFG))
