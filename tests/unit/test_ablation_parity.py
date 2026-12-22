"""E03-REQ-49: experiment configs may differ only in the negative source (and the output names)."""

from __future__ import annotations

import json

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


def test_shared_seed_set():
    from substituterank.retrieval.ablation import check_seed_set

    a, b, c = ({**_cfg(), "seed": 13} for _ in range(3))
    assert check_seed_set([a, b, c]) == [13, 17, 19]
    with pytest.raises(ParityError, match="seed"):  # a different list in C
        check_seed_set([a, b, {**c, "seeds": [13, 17, 23]}])
    with pytest.raises(ParityError, match="at least 3"):
        check_seed_set([{**x, "seeds": [13, 17]} for x in (a, b, c)])
    with pytest.raises(ParityError, match="seeds"):
        check_seed_set([a, b, {k: v for k, v in c.items() if k != "seeds"}])
    with pytest.raises(ParityError, match="seed 11"):
        check_seed_set([{**x, "seed": 11} for x in (a, b, c)])
    shipped = [yaml.safe_load((REPO_ROOT / "configs" / f).read_text()) for f in ("b2.yaml", "expb.yaml", "expc.yaml")]
    assert len(check_seed_set(shipped)) >= 3


def test_shipped_experiment_c_config_matches_experiment_a():
    a = yaml.safe_load((REPO_ROOT / "configs" / "b2.yaml").read_text())
    c = yaml.safe_load((REPO_ROOT / "configs" / "expc.yaml").read_text())
    check_parity(a, c)
    n = c["negatives"]
    assert n["source"] == "dense" and n["parity_with"] == "configs/b2.yaml" and n["round"] == 1
    assert 1 <= n["max_rounds"] <= 3 and n["constraints"]["attribute_store"].endswith(".parquet")
    run = json.loads((REPO_ROOT / n["previous_run"] / "run.json").read_text()) if (
        REPO_ROOT / n["previous_run"] / "run.json").is_file() else None
    if run is not None:  # the B2 pilot pulled back from its pod (experiment A); absent on a fresh clone
        assert run["index_id"] == a["dense"]["index_id"]


def test_expc_pod_job_runs_the_rounds_and_uploads_its_inputs():
    from substituterank.compute.runpod import load_job

    job = load_job(REPO_ROOT / "configs" / "jobs" / "expc-pilot.yaml")
    a = load_job(REPO_ROOT / "configs" / "jobs" / "b2-pilot.yaml")
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "expc.yaml").read_text())
    n, b2 = cfg["negatives"], yaml.safe_load((REPO_ROOT / "configs" / "b2.yaml").read_text())["dense"]
    assert "export USE_HUB_KERNELS=0 HF_HUB_OFFLINE=1" in job["command"]
    assert "substituterank.retrieval.mining_rounds --config configs/expc.yaml" in job["command"]
    assert "| tee experiments/train-stdout.log" in job["command"]
    assert (job["seed"], job["pilot_run"]) == (a["seed"], a["pilot_run"])
    assert job["steps"] >= n["max_rounds"] * 2 * a["steps"]  # each round costs at most one experiment B run
    needed = {f"indexes/{b2['index_id']}/{f}" for f in ("embeddings.npy", "id_map.tsv", "MANIFEST.json")}
    needed |= {n["constraints"]["attribute_store"], f"{n['previous_run']}/run.json",
               f"models/{b2['artifact_id']}/MANIFEST.json", f"models/{b2['artifact_id']}/model.safetensors"}
    assert needed <= set(job["upload"]) and set(a["upload"]) <= set(job["upload"])
    for r in range(1, n["max_rounds"] + 1):
        for path in (f"models/{cfg['dense']['artifact_id']}", f"indexes/{cfg['dense']['index_id']}", n["dir"]):
            out = path.replace("-r1", f"-r{r}")
            assert out in job["outputs"] and "mkdir -p" in job["command"] and out in job["command"]
