"""E04-REQ-33, 34, 43, 45 … 47: the real B4 validation report (`teacher_report report`) and its CT-12 files.

Real-run rows: `gate`, `needs_data`, `slow`; each skips until its runs exist. The `check_*` helpers are shared
with tests/integration/test_teacher_report.py, which runs them on the fixture workspace."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.common.config import load_config
from substituterank.data_processing.split import read_split_manifest
from substituterank.evaluation.eval_data import data_dirs
from substituterank.evaluation.protocols import per_query_path, read_per_query
from tests.conftest import REPO_ROOT

pytestmark = [pytest.mark.gate, pytest.mark.needs_data, pytest.mark.slow]

CFG = REPO_ROOT / "configs" / "b4_eval.yaml"
METRICS = ["ndcg@10", "ndcg@20", "map"]


def _cmp(report: dict, a: str, b: str, metric: str) -> dict | None:
    return next((c for c in report["comparisons"] if c["systems"] == [a, b] and c["metric"] == metric), None)


def _paired(c: dict, min_resamples: int) -> None:
    assert c is not None and c["paired"] is True and c["n_resamples"] >= min_resamples
    assert c["ci95_low"] <= c["delta"] <= c["ci95_high"] and c["decision"] in ("keep", "drop")


def check_ranking_objective(out: dict, min_resamples: int = 1000) -> None:
    pa = next(v for k, v in out.items() if k.startswith("P-A/"))
    rank = [s for s in pa["systems"] if s.startswith("B4-rank-l")]
    assert rank and pa["split"] == "validation"
    for s in rank:
        _paired(_cmp(pa, s, "B4-esci", "ndcg@10"), min_resamples)


def check_imbalance_table(out: dict) -> None:
    table = {r["imbalance"]: r for r in out["P-C"]["imbalance_table"]}
    assert "ce" in table and len(table) >= 2
    for r in table.values():
        assert 0 <= r["macro_f1"] <= 1 and 0 <= r["micro_f1"] <= 1 and set(r["per_class_f1"]) == {"E", "S", "C", "I"}


def check_b4_vs_baselines(out: dict, min_resamples: int = 1000) -> None:
    for protocol in ("P-A", "P-B"):
        reports = [v for k, v in out.items() if k.startswith(f"{protocol}/")]
        assert reports
        for rep in reports:
            assert all(c["protocol"] == protocol for c in rep["comparisons"])   # AD-16
            for s in ("B0", "B1", "RRF"):
                for m in METRICS:
                    _paired(_cmp(rep, "B4", s, m), min_resamples)


def check_pc_block(out: dict) -> None:
    pc = out["P-C"]
    m = {k: v["B4"] for k, v in pc["metrics"].items() if isinstance(v, dict) and "B4" in v}
    assert {"macro_f1", "micro_f1", "task3_macro_f1", "task3_micro_f1"} <= set(m)
    assert all({"precision", "recall"} <= set(v) for v in m["per_class"].values())
    conf = m["confusion_matrix"]
    assert len(conf) == 4 and all(len(r) == 4 for r in conf) and sum(map(sum, conf)) == m["n_pairs"]
    (ref,) = pc["references"]
    assert ref["comparable"] is False and ref["split"] == "test_official"
    assert ref["task2_esci"] == {"macro_f1": 0.23, "micro_f1": 0.62}
    assert ref["task3_substitute"] == {"macro_f1": 0.44, "micro_f1": 0.76}
    assert not any("amazon" in s.lower() for s in pc["systems"])


def check_per_query(path: Path, n_queries: int) -> None:
    lines = read_per_query(path)
    assert len(lines) == n_queries
    for ln in lines:
        assert ln["system_id"] == "B4"
        for it in ln["ranked"]:
            assert len(it["esci_probs"]) == 4 and abs(sum(it["esci_probs"]) - 1) < 1e-5   # 6-decimal rounding


def check_input_ablation(out: dict, full_run: Path, title_run: Path, min_resamples: int = 1000) -> None:
    pa = next(v for k, v in out.items() if k.startswith("P-A/"))
    _paired(_cmp(pa, "B4-esci", "B4-esci-title", "ndcg@10"), min_resamples)
    _paired(_cmp(out["P-C"], "B4-esci", "B4-esci-title", "macro_f1"), min_resamples)
    full, title = (json.loads((r / "MANIFEST.json").read_text()) for r in (full_run, title_run))
    assert full["serialization_version"] != title["serialization_version"]
    assert json.loads((full_run / "run.json").read_text())["seed"] == json.loads((title_run / "run.json").read_text())["seed"]


# --- real runs ------------------------------------------------------------------------------------------------

def _latest(name: str) -> Path | None:
    runs = sorted((REPO_ROOT / "experiments").glob(f"*-{name}-s*"))
    return runs[-1] if runs else None


@pytest.fixture(scope="module")
def out() -> dict:
    run = _latest("eval-b4-validation-report")
    if run is None:
        pytest.skip("no b4-validation-report run yet (teacher_report report)")
    return json.loads((run / "metrics.json").read_text())


def _need(out: dict, *sections: str) -> None:
    missing = [p for p in out["pending"] if any(p.startswith(s) for s in sections)]
    if missing:
        pytest.skip(f"report sections pending: {missing}")


def _plan_run(name: str) -> Path:
    cfg = load_config(CFG)
    plan = Path(cfg["runs"]["pilot_plan"])
    row = next(r for r in json.loads((plan / "run.json").read_text())["runs"] if r["name"] == name)
    return plan.parent / row["run_id"]


def test_ranking_objective_comparison_present(out):
    _need(out, "pilot plan")
    check_ranking_objective(out)


def test_imbalance_table_complete(out):
    _need(out, "pilot plan")
    check_imbalance_table(out)


def test_b4_compared_with_b0_b1_and_fused(out):
    _need(out, "B4", "B0", "B1", "RRF")
    check_b4_vs_baselines(out)


def test_b4_p_c_block_complete(out):
    _need(out, "B4 full")
    check_pc_block(out)


def test_b4_per_query_outputs_complete():
    cfg = load_config(CFG)
    if not (cfg["runs"].get("B4") and cfg["runs"].get("B4_pool")):
        pytest.skip("runs.B4 and runs.B4_pool not set in configs/b4_eval.yaml")
    n = read_split_manifest(data_dirs(cfg)[1])["splits"]["validation"]["n_queries"]
    check_per_query(per_query_path(Path(cfg["runs"]["B4"]), "P-A", "validation"), n)
    check_per_query(per_query_path(Path(cfg["runs"]["B4_pool"]), "P-B", "validation"), n)


def test_title_only_vs_full_text_ablation(out):
    _need(out, "pilot plan")
    check_input_ablation(out, _plan_run("esci-ce"), _plan_run("esci-title"))
