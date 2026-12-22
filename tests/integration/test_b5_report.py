"""E04 story 3 on the fixture workspace: the B5 plan (two λ₁ points, rank-alone, constraint-alone) beside a story 2
pilot plan, the `b5` report and the B5 freeze, checked with the real-run gate helpers. Tiny random-init models and
hand-made weak labels, challenge items and constraint states: values are not measurements (D-002)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.data_processing.split import read_split_manifest
from substituterank.evaluation import teacher_report as trp
from substituterank.evaluation.eval_data import data_dirs
from substituterank.evaluation.protocols import per_query_path, read_per_query, write_per_query
from substituterank.training import teacher_runs
from substituterank.training.teacher_selection import SelectionError
from tests.conftest import REPO_ROOT
from tests.gates.test_head2_reports import (
    check_ablation_table,
    check_b5_freeze,
    check_head2_counter_metrics,
    check_lambda_table,
    check_suitable,
)
from tests.head2_fixture import item, write_freeze, write_producer
from tests.teacher_fixture import teacher_config

pytestmark = [pytest.mark.integration, pytest.mark.fixture]
RESAMPLES = 200   # the fixture evaluation.yaml
HEADS3 = ["esci", "rank", "constraint"]


@pytest.fixture(scope="module")
def ws(tmp_path_factory: pytest.TempPathFactory) -> dict:
    root = tmp_path_factory.mktemp("b5")
    exp = root / "experiments"
    tpath = teacher_config(root / "t", epochs=1)
    tcfg = yaml.safe_load(tpath.read_text())
    freeze = write_freeze(root / "challenge", [
        item("ch-a", "usb-c cable at least 100w", "numeric", {"P001": ["satisfied"], "P002": ["violated"]}),
        item("ch-b", "slim phone case without ring", "negation", {"P004": ["satisfied"], "P005": ["violated"]}),
        item("ch-c", "ipad cable 2 m long", "missing", {"P006": ["unknown"], "P007": ["violated", "unknown"]})])
    split_sha = read_split_manifest(data_dirs(tcfg)[1])["split_manifest_sha256"]
    rows = [{"kind": "pair", "query_id": q, "query": text, "product_id": p, "constraint_label": label}
            for q, text, p, label in (("1", "usb-c cable 100w 2m braided", "P001", "satisfied"),
                                      ("1", "usb-c cable 100w 2m braided", "P002", "violated"),
                                      ("1", "usb-c cable 100w 2m braided", "P003", None),
                                      ("2", "USB-C Cable 100W 2m Braided ", "P002", "unknown"))]
    _, spec = write_producer(root / "e05", rows, split_sha=split_sha)
    tcfg["train"]["challenge_freeze_manifest"] = str(freeze)
    tpath.write_text(yaml.safe_dump(tcfg))
    parent = "fixture-rank-l1.0"
    plans = {"pilots": [("esci-ce", {"heads": ["esci"], "model": {"artifact_id": "t-ce"}}),
                        ("rank-l1.0", {"heads": ["esci", "rank"], "model": {"artifact_id": "t-rank"}})],
             "b5": [("b5-l1-0.3", {"heads": HEADS3, "parent_run_id": parent, "constraint_labels": spec,
                                   "model": {"artifact_id": "t-b5-03"}, "loss": {"lambda_1": 0.3}}),
                    ("b5-l1-1.0", {"heads": HEADS3, "parent_run_id": parent, "constraint_labels": spec,
                                   "model": {"artifact_id": "t-b5-10"}, "loss": {"lambda_1": 1.0}}),
                    ("rank-alone", {"heads": ["rank"], "model": {"artifact_id": "t-rank-alone"}}),
                    ("constraint-alone", {"heads": ["constraint"], "constraint_labels": spec,
                                          "model": {"artifact_id": "t-con-alone"}, "loss": {"lambda_1": 1.0},
                                          "selection": {"enabled": False}})]}
    dirs = {}
    for name, runs in plans.items():
        plan = root / f"{name}.yaml"
        plan.write_text(yaml.safe_dump({"name": f"fixture-{name}", "base_config": str(tpath), "seeds": [13],
                                        "drop_checkpoints": True, "runs": [{"name": n, "set": s} for n, s in runs]}))
        dirs[name] = teacher_runs.run_plan(plan, exp, device="cpu")
    b5_rows = {r["name"]: r for r in json.loads((dirs["b5"] / "run.json").read_text())["runs"]}
    states_run = exp / "20261222-130000-eval-b6-rules-validation-s13"          # E05 constraint states stand-in
    esci = next(r for r in json.loads((dirs["pilots"] / "run.json").read_text())["runs"] if r["name"] == "esci-ce")
    lines = read_per_query(per_query_path(exp / esci["run_id"], "P-A", "validation"))
    write_per_query(per_query_path(states_run, "P-A", "validation"), [
        {**ln, "ranked": [{**it, "constraint_states": ["violated" if it["product_id"] == "P002" else "satisfied"]}
                          for it in ln["ranked"]]} for ln in lines])
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "b5_eval.yaml").read_text())
    cfg.update(data_config=tcfg["data_config"], evaluation_config=tcfg["evaluation_config"],
               challenge_freeze_manifest=str(freeze))
    cfg["runs"].update(pilot_plan=str(dirs["pilots"]), b5_plan=str(dirs["b5"]), constraint_states=str(states_run))
    path = root / "b5_eval.yaml"
    path.write_text(yaml.safe_dump(cfg))
    report_run = trp.b5(path, exp)
    return {"root": root, "exp": exp, "cfg": cfg, "cfg_path": path, "b5_rows": b5_rows, "tpath": tpath,
            "spec": spec, "out": json.loads((report_run / "metrics.json").read_text())}


def test_b5_runs_record_head2_outputs(ws):
    for name in ("b5-l1-0.3", "b5-l1-1.0", "constraint-alone"):
        rec = json.loads((ws["exp"] / ws["b5_rows"][name]["run_id"] / "run.json").read_text())
        assert rec["outcome"] != "failed" and rec["constraint_labels"]["n_labelled_train_pairs"] == 3
        lines = read_per_query(rec["per_query_pd"])
        assert [ln["query_id"] for ln in lines] == ["ch-a", "ch-b", "ch-c"]
        for it in (it for ln in lines for it in ln["ranked"]):
            assert set(it["neural_constraint_probs"]) == {"satisfied", "violated", "unknown"}   # keyed by state
            assert abs(sum(it["neural_constraint_probs"].values()) - 1) < 1e-5
    alone = json.loads((ws["exp"] / ws["b5_rows"]["rank-alone"]["run_id"] / "run.json").read_text())
    assert alone["validation_pc"] is None and alone["per_query_pc"] is None and "per_query_pd" not in alone


def test_b5_report_holds_every_section(ws):
    out = ws["out"]
    assert out["pending"] == ["P-D evaluator alone vs evaluator + Head 2 (E04-REQ-63): the owner picks how the two "
                              "signals combine without changing state"]
    check_lambda_table(out)
    check_ablation_table(out, RESAMPLES)
    check_head2_counter_metrics(out)
    check_suitable(out, RESAMPLES, ("suitable@10", "substitute_precision@10"))   # fixture validation has no S label,
    assert not [c for c in out["P-A/es"]["comparisons"] if c["metric"] == "substitute_recall@10"]  # so R@10 is null
    assert any("single-seed" in x for x in out["limitations"])
    assert out["selections"]["lambdas"]["system_id"].startswith("B5-l1-")


def test_b5_freeze_record(ws):
    sel = ws["out"]["selections"]["lambdas"]["system_id"]
    run = ws["exp"] / next(r["run_id"] for r in ws["b5_rows"].values()
                           if trp.system_id(r) == sel)
    rec = json.loads((run / "run.json").read_text())
    cfg = {**ws["cfg"], "teacher": {"artifact_dir": rec["model_dir"]}, "runs": {**ws["cfg"]["runs"], "B5": str(run)}}
    path = ws["root"] / "b5_freeze.yaml"
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(PermissionError, match="approved-by"):
        trp.freeze(path, ws["exp"], approved_by=None, system="B5")
    frozen = trp.freeze(path, ws["exp"], approved_by="fixture-owner", system="B5")
    check_b5_freeze(json.loads((frozen / "run.json").read_text()), Path(rec["model_dir"]).parent, cfg)


def test_b5_plan_refused_without_hand_off(ws, tmp_path: Path):
    bad = [({"heads": HEADS3, "parent_run_id": "p", "loss": {"lambda_1": 0.5}}, "constraint_labels"),
           ({"heads": HEADS3, "parent_run_id": "p", "constraint_labels": ws["spec"]}, "lambda_1"),
           ({"heads": ["constraint"], "constraint_labels": ws["spec"], "loss": {"lambda_1": 1.0}}, "selection")]
    for over, match in bad:
        plan = {"name": "bad", "base_config": str(ws["tpath"]), "seeds": [13], "runs": [{"name": "r", "set": over}]}
        (tmp_path / "plan.yaml").write_text(yaml.safe_dump(plan))
        with pytest.raises(SelectionError, match=match):
            teacher_runs.run_plan(tmp_path / "plan.yaml", tmp_path / "exp", check=True)
    assert not (tmp_path / "exp").exists()
