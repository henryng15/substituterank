"""E03-REQ-25 … REQ-28: B2 vs B1 on validation P-B with paired-bootstrap CIs, lower bound and policy labelled.

E03-REQ-70, REQ-71: RRF k chosen on validation and the fused pool beside each branch with paired CIs.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.evaluation import run_baselines as rb
from substituterank.evaluation.report import ReportError
from substituterank.retrieval import b2_report as b2r
from tests.b2_fixture import b2_trained  # noqa: F401
from tests.conftest import REPO_ROOT
from tests.s1_fixture import variant

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

QIDS = ["v1", "v2", "v3"]
JUDGED = {q: {f"e{q}": "E", f"i{q}": "I"} for q in QIDS}
SOURCES = {"v1": "behavioral", "v2": "negations", "v3": "other"}
CATEGORIES = {"v1": "cable", "v2": None, "v3": "charger"}
CONTEXT = {"split": "validation", "split_manifest_sha256": "split-hash", "seeds": [13], "hardware": {"cpu": "x"},
           "revisions": {"B2": {"index_type": "flat_ip"}, "B1": {"index_type": "flat_ip"}},
           "command_and_config": {"command": ["fixture"], "config_sha256": "c"},
           "positive_policy": "e_plus_weighted_s", "w_s": 0.5, "multi_positive_form": "one_row_per_positive"}
EVAL_CFG = yaml.safe_load((REPO_ROOT / "configs" / "evaluation.yaml").read_text())
RECALL = ["recall@10", "recall@50", "recall@100", "mrr"]
RANKING = ["ndcg@10", "ndcg@20", "map"]


def _row(root: Path, system: str, ranked: dict[str, list[str]]) -> dict:
    run_id = f"run-{system}"
    lines = [{"query_id": q, "system_id": system, "protocol": "P-B", "degraded": [],
              "ranked": [{"product_id": p, "score": 1.0 / (i + 1), "rank": i + 1} for i, p in enumerate(ps)]}
             for q, ps in ranked.items()]
    (root / run_id / "per_query").mkdir(parents=True, exist_ok=True)
    (root / run_id / "run.json").write_text("{}")
    path = root / run_id / "per_query" / "P-B-validation.jsonl"
    path.write_text("".join(json.dumps(ln) + "\n" for ln in lines))
    return {"system_id": system, "run_id": run_id, "per_query_path": str(path), "lines": lines}


def _reports(root: Path, b2_better: bool) -> dict:
    b1 = {q: [f"d{q}1", f"i{q}", f"d{q}2"] for q in QIDS}  # B1 misses every E product
    b2 = {q: [f"e{q}", f"i{q}", f"d{q}1"] for q in QIDS} if b2_better else b1
    return b2r.compare_lines(_row(root, "B2", b2), _row(root, "B1", b1), JUDGED, context=CONTEXT,
                             eval_cfg=EVAL_CFG, label_sets={"es": ["E", "S"], "e": ["E"]}, experiments_root=root,
                             sources=SOURCES, categories=CATEGORIES)


def _by_metric(report: dict) -> dict:
    return {c["metric"]: c for c in report["comparisons"]}


def test_b2_vs_b1_recall_paired_ci(tmp_path: Path):
    for report in _reports(tmp_path, True).values():
        assert (report["protocol"], report["split"], report["systems"]) == ("P-B", "validation", ["B2", "B1"])
        rows = _by_metric(report)
        for metric in RECALL:
            row = rows[metric]
            assert (row["system_a"], row["system_b"], row["paired"]) == ("B2", "B1", True)
            assert row["n_resamples"] >= 1000 and row["ci95_low"] <= row["delta"] <= row["ci95_high"]
        assert rows["recall@100"]["delta"] == 1.0 and rows["mrr"]["delta"] == 1.0


def test_b2_vs_b1_ranking_paired_ci(tmp_path: Path):
    assert EVAL_CFG["gains"] == {"E": 1.0, "S": 0.1, "C": 0.01, "I": 0.0}
    rows = _by_metric(_reports(tmp_path, True)["P-B/es"])
    for metric in RANKING:
        assert rows[metric]["paired"] is True and rows[metric]["n_resamples"] >= 1000
    assert rows["ndcg@10"]["delta"] == pytest.approx(1.0) and rows["ndcg@20"]["delta"] == pytest.approx(1.0)


def test_no_gain_requires_error_analysis(tmp_path: Path):
    flat = _reports(tmp_path / "a", False)["P-B/es"]
    rec = _by_metric(flat)["recall@100"]
    assert (rec["delta"], rec["ci95_low"], rec["ci95_high"]) == (0.0, 0.0, 0.0)
    analysis = flat["error_analysis"]
    assert set(analysis["by_category"]) == {"cable", "charger", "None"}
    assert set(analysis["by_source_bucket"]) == {"behavioral", "negations", "other"}
    assert analysis["by_source_bucket"]["behavioral"]["n"] == 1
    b2r.check_b2_report(flat)
    with pytest.raises(ReportError, match="error analysis"):
        b2r.check_b2_report({k: v for k, v in flat.items() if k != "error_analysis"})
    better = _reports(tmp_path / "b", True)["P-B/es"]
    assert "error_analysis" not in better
    b2r.check_b2_report(better)


def test_pb_report_marks_lower_bound_and_policy(tmp_path: Path):
    for report in _reports(tmp_path, True).values():
        assert report["recall_is_lower_bound"] is True
        assert report["positive_policy"] == "e_plus_weighted_s" and report["w_s"] == 0.5
    with pytest.raises(ReportError, match="positive_policy"):
        b2r.check_b2_report({**report, "positive_policy": None})


def test_compare_command_on_workspace(b2_trained):
    cfg_path, _ = b2_trained
    root = cfg_path.parent
    rb.benchmark(root / "retrieval.yaml", root / "experiments", systems=["B1"])
    assert b2r.main(["--config", str(cfg_path), "--experiments", str(root / "experiments"),
                     "--tracker", "none"]) == 0
    run = max((root / "experiments").glob("*-eval-b2-vs-b1-validation-s13"))
    record = json.loads((run / "run.json").read_text())
    assert record["outcome"] in {"improved", "flat", "negative"}
    reports = json.loads((run / "metrics.json").read_text())
    assert set(reports) == {"P-B/es", "P-B/e"}
    rep = reports["P-B/es"]
    assert rep["positive_policy"] == "e_plus_weighted_s" and rep["n_queries"] == 2
    assert {c["metric"] for c in rep["comparisons"]} == set(RECALL + RANKING)
    assert all(Path(p).is_file() for p in rep["per_query_paths"].values())


def test_fused_vs_branch_recall(s1_workspace: Path, tmp_path: Path):
    cfg = variant(s1_workspace, tmp_path)
    exp = tmp_path / "experiments"
    assert rb.main(["rrf", "--config", str(cfg), "--experiments", str(exp), "--tracker", "none"]) == 0
    select = json.loads((next(exp.glob("*-eval-rrf-k-validation-s13")) / "run.json").read_text())
    grid = yaml.safe_load(cfg.read_text())["fusion"]["grid"]
    assert select["rrf_k"] in grid and select["dense_index_id"] == "b1-bge-small-flatip"
    assert "recall@100" in select["selection_reason"] and select["splits_read"] == ["validation"]
    rrf_run = json.loads((next(exp.glob("*-eval-rrf-validation-s13")) / "run.json").read_text())
    assert rrf_run["rrf_k"] == select["rrf_k"] and rrf_run["dense_index_id"] == "b1-bge-small-flatip"
    reports = json.loads((next(exp.glob("*-eval-rrf-benchmark-validation-s13")) / "metrics.json").read_text())
    for labels in ("es", "e"):
        rep = reports[f"P-B/{labels}"]
        assert (rep["systems"], rep["split"], rep["recall_is_lower_bound"]) == (["B0", "B1", "RRF"], "validation", True)
        assert set(rep["metrics"]["recall@100"]) == {"B0", "B1", "RRF"}
        assert rep["index_ids"] == ["b0-bm25", "b1-bge-small-flatip"]
        rows = {tuple(c["systems"]): c for c in rep["comparisons"] if c["metric"] == "recall@100"}
        assert set(rows) == {("B1", "B0"), ("RRF", "B0"), ("RRF", "B1")}
        for row in rows.values():
            assert row["paired"] is True and row["ci95_low"] <= row["delta"] <= row["ci95_high"]


def test_experiment_b_vs_a_paired_ci(tmp_path: Path):
    a = {q: [f"d{q}1", f"i{q}", f"d{q}2"] for q in QIDS}   # experiment A misses every E product
    b = {q: [f"e{q}", f"i{q}", f"d{q}1"] for q in QIDS}
    context = {**CONTEXT, "revisions": {"exp-B": {"negatives": "bm25"}, "exp-A": {"negatives": "in_batch"}}}
    reports = b2r.compare_lines(_row(tmp_path, "exp-B", b), _row(tmp_path, "exp-A", a), JUDGED, context=context,
                                eval_cfg=EVAL_CFG, label_sets={"es": ["E", "S"]}, experiments_root=tmp_path,
                                sources=SOURCES, categories=CATEGORIES, names=("exp-B", "exp-A"))
    report = reports["P-B/es"]
    assert report["systems"] == ["exp-B", "exp-A"] and report["recall_is_lower_bound"] is True
    rows = _by_metric(report)
    assert set(rows) == set(RECALL + RANKING)
    for row in rows.values():
        assert (row["system_a"], row["system_b"], row["paired"]) == ("exp-B", "exp-A", True)
        assert row["n_resamples"] >= 1000 and row["ci95_low"] <= row["delta"] <= row["ci95_high"]
    assert rows["recall@100"]["delta"] == 1.0


def test_fused_runs_carry_the_dense_label(s1_workspace: Path, tmp_path: Path):
    cfg = yaml.safe_load(s1_workspace.read_text())
    path = variant(s1_workspace, tmp_path, benchmark={**cfg["benchmark"], "dense_label": "B3"})
    exp = tmp_path / "experiments"
    assert rb.main(["rrf", "--config", str(path), "--experiments", str(exp), "--tracker", "none"]) == 0
    names = sorted(p.name.split("-", 2)[2] for p in exp.iterdir())
    assert names == ["eval-b0-validation-s13", "eval-b3-validation-s13", "eval-rrf-b3-benchmark-validation-s13",
                     "eval-rrf-b3-k-validation-s13", "eval-rrf-b3-validation-s13"]
    reports = json.loads((next(exp.glob("*-eval-rrf-b3-benchmark-validation-s13")) / "metrics.json").read_text())
    rep = reports["P-B/es"]
    assert rep["systems"] == ["B0", "B3", "RRF-B3"] and set(rep["metrics"]["recall@100"]) == {"B0", "B3", "RRF-B3"}
    assert {tuple(c["systems"]) for c in rep["comparisons"]} == {("B3", "B0"), ("RRF-B3", "B0"), ("RRF-B3", "B3")}
