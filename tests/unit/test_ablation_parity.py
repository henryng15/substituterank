"""E03-REQ-49: experiment configs may differ only in the negative source (and the output names)."""

from __future__ import annotations

import pytest
import yaml

from substituterank.retrieval.ablation import ParityError, check_parity
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.unit


def _cfg(**train) -> dict:
    return {"seed": 13, "seeds": [13, 17, 19], "train": {"max_steps": 3125, "batch_size": 64, **train},
            "dense": {"artifact_id": "a", "index_id": "a-idx", "pooling": "cls"}, "negatives": {"source": "random"}}


def test_configs_differ_only_in_negative_source():
    a = _cfg()
    b = {**_cfg(), "negatives": {"source": "bm25", "top_k": 100},
         "dense": {"artifact_id": "b", "index_id": "b-idx", "pooling": "cls"}}
    check_parity(a, b)  # (a) allowed
    with pytest.raises(ParityError, match=r"train\.max_steps"):  # (b)
        check_parity(a, {**b, "train": {**b["train"], "max_steps": 3000}})
    with pytest.raises(ParityError, match="seeds"):  # (c)
        check_parity(a, {**b, "seeds": [13, 17]})
    with pytest.raises(ParityError, match=r"dense\.pooling"):
        check_parity(a, {**b, "dense": {**b["dense"], "pooling": "mean"}})
    with pytest.raises(ParityError, match=r"train\.extra"):  # a key present on one side only
        check_parity(a, {**b, "train": {**b["train"], "extra": 1}})


def test_shipped_experiment_b_config_matches_experiment_a():
    a = yaml.safe_load((REPO_ROOT / "configs" / "b2.yaml").read_text())
    b = yaml.safe_load((REPO_ROOT / "configs" / "expb.yaml").read_text())
    check_parity(a, b)
    assert b["negatives"]["source"] == "bm25" and b["negatives"]["parity_with"] == "configs/b2.yaml"
    assert (b["dense"]["artifact_id"], b["dense"]["index_id"]) != (a["dense"]["artifact_id"], a["dense"]["index_id"])


def test_expb_pod_job_mirrors_b2_pilot():
    from substituterank.compute.runpod import load_job

    a, b = (load_job(REPO_ROOT / "configs" / "jobs" / f) for f in ("b2-pilot.yaml", "expb-pilot.yaml"))
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "expb.yaml").read_text())
    assert b["command"] == a["command"].replace("configs/b2.yaml", "configs/expb.yaml")
    assert (b["seed"], b["pilot_run"], b["steps"]) == (a["seed"], a["pilot_run"], 2 * a["steps"])
    neg_dir = cfg["negatives"]["dir"]
    assert set(b["upload"]) == set(a["upload"]) | {f"{neg_dir}/negatives.jsonl", f"{neg_dir}/NEGATIVES.json"}
    dense = cfg["dense"]
    assert b["outputs"] == ["experiments", f"models/{dense['artifact_id']}", f"indexes/{dense['index_id']}"]
