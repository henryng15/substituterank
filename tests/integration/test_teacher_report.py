"""E04 story 2 on the fixture workspace: the teacher plan runner, the B4 pool (= the SearchPipeline B4 order), the
validation P-A / P-B / P-C report and the freeze record. Tiny random-init models: values are not measurements."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

from substituterank.evaluation import run_baselines as rb
from substituterank.evaluation import teacher_report as trp
from substituterank.evaluation.eval_data import load_eval_data
from substituterank.evaluation.protocols import per_query_path, read_per_query
from substituterank.inference.pipeline import SearchPipeline
from substituterank.training import teacher_runs
from substituterank.training.teacher_selection import SelectionError, check_selection_reason
from tests.conftest import REPO_ROOT
from tests.gates.test_teacher_reports import (
    check_b4_vs_baselines,
    check_imbalance_table,
    check_input_ablation,
    check_pc_block,
    check_per_query,
    check_ranking_objective,
)
from tests.gates.test_teacher_runs import check_freeze_record
from tests.s1_fixture import make_workspace
from tests.teacher_fixture import teacher_config

pytestmark = [pytest.mark.integration, pytest.mark.fixture]
RESAMPLES = 200   # the fixture evaluation.yaml


def _runs(names_sets: list[tuple[str, dict]]) -> list[dict]:
    return [{"name": n, "set": s} for n, s in names_sets]


PILOTS = _runs([
    ("rank-smoke", {"heads": ["esci", "rank"], "model": {"artifact_id": "t-smoke"},
                    "train": {"rung": "smoke", "max_steps": 2}, "selection": {"enabled": False}}),
    ("esci-ce", {"heads": ["esci"], "model": {"artifact_id": "t-ce"}}),
    ("esci-inverse_frequency", {"heads": ["esci"], "model": {"artifact_id": "t-inv"},
                                "loss": {"imbalance": "inverse_frequency"}}),
    ("esci-title", {"heads": ["esci"], "model": {"artifact_id": "t-title"}, "serialization": {"fields": ["title"]}}),
    ("rank-l1.0", {"heads": ["esci", "rank"], "model": {"artifact_id": "t-rank"}})])


@pytest.fixture(scope="module")
def ws(tmp_path_factory: pytest.TempPathFactory) -> dict:
    root = tmp_path_factory.mktemp("b4")
    retrieval = make_workspace(root / "ws")
    exp = root / "experiments"
    rb.benchmark(retrieval, exp, systems=["B0", "B1", "RRF"])
    rcfg = yaml.safe_load(retrieval.read_text())
    tpath = teacher_config(root / "t", epochs=1)
    tcfg = yaml.safe_load(tpath.read_text())
    tcfg.update(data_config=rcfg["data_config"], evaluation_config=rcfg["evaluation_config"])
    tpath.write_text(yaml.safe_dump(tcfg))
    plan = root / "plan.yaml"
    plan.write_text(yaml.safe_dump({"name": "fixture-pilots", "base_config": str(tpath), "seeds": [13],
                                    "drop_checkpoints": True, "runs": PILOTS}))
    plan_dir = teacher_runs.run_plan(plan, exp, device="cpu")
    rows = {r["name"]: r for r in json.loads((plan_dir / "run.json").read_text())["runs"]}
    rank_run = exp / rows["rank-l1.0"]["run_id"]
    base = {s: rb.latest_run(exp, f"eval-{s.lower()}-validation-s13") for s in ("B0", "B1", "RRF")}
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "b4_eval.yaml").read_text())
    cfg.update(data_config=rcfg["data_config"], evaluation_config=rcfg["evaluation_config"])
    cfg["compute"].update(device="cpu", precision="fp32")
    cfg["teacher"]["artifact_dir"] = json.loads((rank_run / "run.json").read_text())["model_dir"]
    cfg["pool"]["rrf_run"] = str(base["RRF"])
    cfg["runs"].update(pilot_plan=str(plan_dir), B4=str(rank_run), **{s: str(p) for s, p in base.items()})
    path = root / "b4_eval.yaml"
    path.write_text(yaml.safe_dump(cfg))
    pool_run = trp.pool(path, exp)
    cfg["runs"]["B4_pool"] = str(pool_run)
    path.write_text(yaml.safe_dump(cfg))
    report_run = trp.report(path, exp)
    return {"root": root, "exp": exp, "retrieval": retrieval, "plan_dir": plan_dir, "rows": rows, "cfg": cfg,
            "cfg_path": path, "pool_run": pool_run, "rank_run": rank_run,
            "out": json.loads((report_run / "metrics.json").read_text())}


def test_plan_keeps_every_run_on_one_seed_set(ws):
    rows = ws["rows"]
    assert list(rows) == [r["name"] for r in PILOTS] and {r["seed"] for r in rows.values()} == {13}
    assert all(r["outcome"] != "failed" for r in rows.values())
    for name, r in rows.items():
        run = ws["exp"] / r["run_id"]
        rec = json.loads((run / "run.json").read_text())
        assert rec["plan"]["run"] == name and r["run_id"].endswith(f"-{re.sub(r'[^a-z0-9-]+', '-', name)}-s13")
        assert not (run / "checkpoints").exists()                     # drop_checkpoints
        if name != "rank-smoke":
            assert (run / "MANIFEST.json").is_file() and rec["validation_pc"]["n_pairs"] > 0
            assert per_query_path(run, "P-C", "validation").is_file()


def test_plan_rules_checked_before_any_run(tmp_path: Path, ws):
    base = str(ws["root"] / "t" / "reranker.yaml")
    bad = [({"runs": _runs([("esci-ce", {}), ("focal", {"loss": {"imbalance": "focal"}})])}, "focal"),
           ({"runs": _runs([("full", {"train": {"rung": "full"}})])}, "choice"),
           ({"runs": _runs([("s", {"seed": 42})])}, "seed set"),
           ({"seeds": []}, "seeds")]
    for over, match in bad:
        plan = {"name": "bad", "base_config": base, "seeds": [13], "runs": _runs([("esci-ce", {})]), **over}
        (tmp_path / "plan.yaml").write_text(yaml.safe_dump(plan))
        with pytest.raises(SelectionError, match=match):
            teacher_runs.run_plan(tmp_path / "plan.yaml", tmp_path / "exp")
    assert not (tmp_path / "exp").exists()


def test_pool_is_the_pipeline_b4_order(ws):
    pool = json.loads((ws["pool_run"] / "run.json").read_text())
    k = pool["rerank_k"]
    assert k in (10, 20, 50, 100) and set(pool["validation_metrics"]) == {f"rerank_k={x}" for x in (10, 20, 50, 100)}
    check_selection_reason(pool["selection_reason"])
    rcfg = yaml.safe_load(ws["retrieval"].read_text())
    rcfg["rerank"].update(teacher_dir=ws["cfg"]["teacher"]["artifact_dir"], rerank_k=k, batch_size=4)
    path = ws["root"] / "retrieval-b4.yaml"
    path.write_text(yaml.safe_dump(rcfg))
    pipeline = SearchPipeline.from_config(path)
    data = load_eval_data(rcfg, "validation", Path(yaml.safe_load(Path(rcfg["evaluation_config"]).read_text())
                                                   ["frozen_ledger"]))
    want = rb.run_protocol(pipeline, "B4", "P-B", data, 100, [p for _, p in pipeline.bm25.keys])
    got = {ln["query_id"]: [it["product_id"] for it in ln["ranked"]]
           for ln in read_per_query(per_query_path(ws["pool_run"], "P-B", "validation"))}
    assert {ln["query_id"]: [it["product_id"] for it in ln["ranked"]] for ln in want} == got
    check_per_query(per_query_path(ws["pool_run"], "P-B", "validation"), len(data.query_ids))
    check_per_query(per_query_path(ws["rank_run"], "P-A", "validation"), len(data.query_ids))


def test_report_holds_every_comparison(ws):
    out, rows = ws["out"], ws["rows"]
    assert out["pending"] == []
    check_ranking_objective(out, RESAMPLES)
    check_imbalance_table(out)
    check_b4_vs_baselines(out, RESAMPLES)
    check_pc_block(out)
    check_input_ablation(out, ws["exp"] / rows["esci-ce"]["run_id"], ws["exp"] / rows["esci-title"]["run_id"],
                         RESAMPLES)
    assert set(out["selections"]) == {"imbalance", "lambda_2", "heads", "serialization_fields"}
    assert any("single-seed" in x for x in out["limitations"])
    assert [r["system_id"] for r in out["rows"]][0] == "rank-smoke" and out["rows"][-1]["system_id"] == "B4"
    for key in ("P-A/es", "P-B/es"):
        short = trp_cmp(out[key])
        assert (short["ci95_low"] <= 0) == ("error_analysis" in out[key])


def trp_cmp(report: dict) -> dict:
    return next(c for c in report["comparisons"] if c["systems"] == ["B4", "RRF"] and c["metric"] == "ndcg@10")


def test_freeze_record_for_e05_e06(ws):
    with pytest.raises(PermissionError, match="approved-by"):
        trp.freeze(ws["cfg_path"], ws["exp"], approved_by=None)
    run = trp.freeze(ws["cfg_path"], ws["exp"], approved_by="fixture-owner")
    record = json.loads((run / "run.json").read_text())
    assert record["frozen_by"] == "fixture-owner" and record["rerank_k"] in (10, 20, 50, 100)
    check_freeze_record(record, Path(ws["cfg"]["teacher"]["artifact_dir"]).parent, ws["cfg"])
