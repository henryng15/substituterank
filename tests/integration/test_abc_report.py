"""E03-REQ-58 … REQ-64, REQ-80: the A/B/C table on validation P-B with paired 95% CIs for B−A, C−A and C−B,
the S2 exit gate against B1, owner decision fields, pending held-out columns and every row kept."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.evaluation.guard import FrozenSplitError
from substituterank.evaluation.report import ReportError
from substituterank.retrieval import abc_report as abc
from tests.conftest import REPO_ROOT

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

QIDS = ["v1", "v2", "v3"]
JUDGED = {q: {f"e{q}": "E", f"i{q}": "I"} for q in QIDS}
SOURCES = {"v1": "behavioral", "v2": "negations", "v3": "other"}
CATEGORIES = {"v1": "cable", "v2": None, "v3": "charger"}
CONTEXT = {"split": "validation", "split_manifest_sha256": "split-hash", "hardware": {"cpu": "x"},
           "revisions": {s: {"run": s} for s in ("exp-A", "exp-B", "exp-C", "B1")},
           "command_and_config": {"command": ["fixture"], "config_sha256": "c"},
           "positive_policy": "e_plus_weighted_s", "w_s": 0.5, "multi_positive_form": "one_row_per_positive"}
EVAL_CFG = {**yaml.safe_load((REPO_ROOT / "configs" / "evaluation.yaml").read_text()), "n_resamples": 1000}
MISS = {q: [f"d{q}1", f"i{q}", f"d{q}2"] for q in QIDS}   # misses every E product
HIT = {q: [f"e{q}", f"i{q}", f"d{q}1"] for q in QIDS}     # E product at rank 1
MID = {q: [f"d{q}1", f"e{q}", f"i{q}"] for q in QIDS}     # E product at rank 2
SEEDS = [13, 17, 19]


def _row(root: Path, system: str, ranked: dict[str, list[str]] | None, seeds: list[int] = SEEDS) -> dict:
    run_id = f"run-{system}"
    (root / run_id / "per_query").mkdir(parents=True, exist_ok=True)
    (root / run_id / "run.json").write_text("{}")
    path = root / run_id / "per_query" / "P-B-validation.jsonl"
    if ranked is None:  # a failed training run: no per-query file
        return {"system_id": system, "run_id": run_id, "per_query_path": None, "lines": None, "seeds": seeds}
    lines = [{"query_id": q, "system_id": system, "protocol": "P-B", "degraded": [],
              "ranked": [{"product_id": p, "score": 1.0 / (i + 1), "rank": i + 1} for i, p in enumerate(ps)]}
             for q, ps in ranked.items()]
    path.write_text("".join(json.dumps(ln) + "\n" for ln in lines))
    return {"system_id": system, "run_id": run_id, "per_query_path": str(path), "lines": lines, "seeds": seeds}


def _build(root: Path, a=MID, b=HIT, c=HIT, b1=MISS, c_seeds=SEEDS, rows: dict | None = None) -> dict:
    rows = rows or {"exp-A": _row(root, "exp-A", a), "exp-B": _row(root, "exp-B", b),
                    "exp-C": _row(root, "exp-C", c, c_seeds), "B1": _row(root, "B1", b1)}
    return abc.build_abc(rows, JUDGED, context=CONTEXT, eval_cfg=EVAL_CFG, label_sets={"es": ["E", "S"]},
                         experiments_root=root, sources=SOURCES, categories=CATEGORIES)["P-B/es"]


def _comparisons(report: dict) -> dict:
    return {(c["system_a"], c["system_b"], c["metric"]): c for c in report["comparisons"]}


@pytest.mark.parametrize("metrics", [["recall@10", "recall@50", "recall@100", "mrr"]])
def test_abc_recall_table_paired_ci(tmp_path: Path, metrics: list[str]):
    report = _build(tmp_path)
    assert [r["system_id"] for r in report["rows"]] == ["exp-A", "exp-B", "exp-C"]
    assert report["protocol"] == "P-B" and report["split"] == "validation" and report["n_queries"] == 3
    comps = _comparisons(report)
    for pair in abc.PAIRS:
        for metric in metrics:
            c = comps[(*pair, metric)]
            assert c["paired"] is True and c["n_resamples"] >= 1000 and c["ci95_low"] <= c["delta"] <= c["ci95_high"]
    assert comps[("exp-C", "exp-A", "mrr")]["delta"] == pytest.approx(0.5)  # rank 1 vs rank 2
    assert comps[("exp-C", "exp-B", "recall@100")]["delta"] == 0.0
    assert report["rows"][2]["metrics"]["recall@100"] == 1.0


def test_abc_ranking_table_paired_ci(tmp_path: Path):
    comps = _comparisons(_build(tmp_path))
    for pair in abc.PAIRS:
        for metric in ("ndcg@10", "ndcg@20"):
            c = comps[(*pair, metric)]
            assert c["paired"] is True and c["n_resamples"] >= 1000 and c["ci95_low"] <= c["delta"] <= c["ci95_high"]
    assert comps[("exp-C", "exp-A", "ndcg@10")]["delta"] > 0


def test_s2_exit_requires_gain_or_error_analysis(tmp_path: Path):
    flat = _build(tmp_path / "a", a=MISS, b=MISS, c=MISS)  # (a) B2 and B3 equal B1
    assert flat["s2_gate"]["passed"] is False
    assert set(flat["error_analysis"]["exp-C vs B1"]) == {"by_category", "by_source_bucket"}
    with pytest.raises(ReportError, match="error analysis"):
        abc.check_abc_report({k: v for k, v in flat.items() if k != "error_analysis"})
    gain = _build(tmp_path / "b", a=MISS, c=HIT)  # (b) B3 beats B1 on all 3 queries
    assert gain["s2_gate"]["passed"] is True and "error_analysis" not in gain
    abc.check_abc_report(gain)


def test_comparison_fields_present(tmp_path: Path):
    report = _build(tmp_path)
    for c in report["comparisons"]:
        assert {"win_examples", "loss_examples", "limitations", "decision"} <= set(c)
        assert c["decision"] is None and c["limitations"]
    assert _comparisons(report)[("exp-C", "exp-A", "mrr")]["win_examples"][0]["query_id"] in QIDS


def test_held_out_columns_pending(tmp_path: Path):
    report = _build(tmp_path)
    assert set(report["held_out"]) == {"P-A/test_official", "P-E/test_unseen_product", "P-D/challenge"}
    assert all(v == {"status": "pending"} for v in report["held_out"].values())
    with pytest.raises(FrozenSplitError, match="AD-7"):
        abc.fill_held_out(report, "P-E/test_unseen_product", {"run_id": "not-frozen"})
    opened = {"run_id": "s6", "frozen_openings": [{"split": "test_unseen_product", "config_sha256": "h"}]}
    filled = abc.fill_held_out(report, "P-E/test_unseen_product", opened)
    assert filled["held_out"]["P-E/test_unseen_product"] == {"status": "filled", "run_id": "s6"}
    assert report["held_out"]["P-E/test_unseen_product"] == {"status": "pending"}


def test_negative_rows_kept(tmp_path: Path):
    report = _build(tmp_path, a=HIT, b=MISS, c=HIT)  # experiment B loses to A on every query
    rows = {r["system_id"]: r for r in report["rows"]}
    assert rows["exp-B"]["outcome"] == "negative" and rows["exp-C"]["outcome"] == "flat"
    assert rows["exp-A"]["outcome"] == "improved"  # A vs B1
    with pytest.raises(ReportError, match="exp-B"):
        _build(tmp_path, rows={s: _row(tmp_path, s, HIT) for s in ("exp-A", "exp-C", "B1")})
    failed = _build(tmp_path / "f", rows={"exp-A": _row(tmp_path / "f", "exp-A", MID),
                                         "exp-B": _row(tmp_path / "f", "exp-B", HIT),
                                         "exp-C": _row(tmp_path / "f", "exp-C", None),
                                         "B1": _row(tmp_path / "f", "B1", MISS)})
    rows = {r["system_id"]: r for r in failed["rows"]}
    assert rows["exp-C"]["outcome"] == "failed" and rows["exp-C"]["metrics"] is None
    assert not [c for c in failed["comparisons"] if "exp-C" in (c["system_a"], c["system_b"])]


def test_single_seed_limitation_stated(tmp_path: Path):
    rows = {r["system_id"]: r for r in _build(tmp_path, c_seeds=[13])["rows"]}
    assert any("single seed" in lim for lim in rows["exp-C"]["limitations"])
    assert not any("single seed" in lim for lim in rows["exp-A"]["limitations"])


def test_rounds_run_resolves_pulled_back_train_run(tmp_path: Path):
    pod = tmp_path / "job" / "pod" / "experiments"
    (pod / "rounds").mkdir(parents=True)
    (pod / "train-r3").mkdir()
    (pod / "rounds" / "run.json").write_text(json.dumps({"selected_train_run": "experiments/train-r3"}))
    (pod / "train-r3" / "run.json").write_text(json.dumps({"run_id": "train-r3"}))
    run, record = abc._train_run(pod / "rounds")
    assert run == (pod / "train-r3").resolve() and record["run_id"] == "train-r3"
