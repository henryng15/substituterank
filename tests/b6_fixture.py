"""E05 story 2 fixture workspace: esci_tiny (validation = queries 3, 4), the challenge fixture frozen as `v0` with
its CT-04 pointer, the rule attribute store, a stored B4 pool run and the S3 exit runs (stub teacher scores).
Story 5 adds the same seven items frozen as the S4 version `v1` (base `v0`), a stored B5 pool run, an extractor
compare run, a stub B5 with or without Head 2 and the S4 exit runs. Values are fixture values, not measurements."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from substituterank.constraints.freeze import freeze_version
from substituterank.evaluation import b6_report as b6
from substituterank.evaluation.protocols import write_per_query
from tests.challenge_fixture import GUIDELINES, items, store
from tests.conftest import REPO_ROOT
from tests.s1_fixture import make_workspace

# Stored B4 P-B lines (head = rerank_k 3 in teacher order, the tail in fused order).
B4_POOL = {"3": [("P005", 0.9), ("P004", 0.8), ("P006", 0.5), ("P001", 0.01), ("P002", 0.005)],
           "4": [("P007", 0.9), ("P001", 0.7), ("P002", 0.6), ("P003", 0.02), ("P004", 0.01)]}
# Stored B5 P-B lines over the same fused candidates (another teacher order in the head).
B5_POOL = {"3": [("P004", 0.95), ("P006", 0.7), ("P005", 0.6), ("P001", 0.01), ("P002", 0.005)],
           "4": [("P001", 0.9), ("P002", 0.8), ("P007", 0.4), ("P003", 0.02), ("P004", 0.01)]}
B5_HEADS = ["esci", "rank", "constraint"]


class StubScorer:
    """Teacher stand-in for the challenge candidates: a fixed score per product."""

    artifact_id = "teacher-stub"
    SCORES = {"P002": 0.9, "K-65": 0.85, "P007": 0.8, "K-NOWATT": 0.7, "P001": 0.6, "C-PLAIN": 0.5, "K-100": 0.4,
              "P004": 0.3}

    def __call__(self, _query: str, keys: list) -> dict:
        return {k: self.SCORES.get(k[1], 0.0) for k in keys}


class StubB5(StubScorer):
    """B5 stand-in: other scores, the manifest `heads` and, with Head 2, one fixed pair distribution per product."""

    artifact_id = "teacher-b5-stub"
    SCORES = {"K-100": 0.95, "P001": 0.9, "K-NOWATT": 0.8, "C-PLAIN": 0.75, "P004": 0.7, "P002": 0.6, "K-65": 0.3,
              "P007": 0.2}

    def __init__(self, heads: list[str] = B5_HEADS):
        self.manifest = {"artifact_id": self.artifact_id, "heads": list(heads)}

    def constraint_probs(self, _query: str, keys: list) -> dict | None:
        if "constraint" not in self.manifest["heads"]:
            return None
        return {pid: [0.2, 0.7, 0.1] for _, pid in keys}   # CONSTRAINT_ORDER: satisfied, violated, unknown


def _pool_run(root: Path, name: str, pool: dict, split_hash: str, artifact: str) -> Path:
    run = root / "experiments" / name
    run.mkdir(parents=True)
    (run / "run.json").write_text(json.dumps({"run_id": name, "split_manifest_sha256": split_hash,
                                              "model_artifact_id": artifact, "rerank_k": 3, "rrf_run_id": "rrf"}))
    write_per_query(run / "per_query" / "P-B-validation.jsonl", [
        {"query_id": q, "system_id": "B4", "protocol": "P-B", "rerank_k": 3, "degraded": [],
         "ranked": [{"product_id": p, "product_locale": "us", "score": s, "rank": i + 1} for i, (p, s) in enumerate(r)]}
        for q, r in pool.items()])
    return run


def workspace(root: Path) -> dict:
    """Configs, data and inputs; returns paths (cfg, exp, ledger, freeze)."""
    retrieval = yaml.safe_load(make_workspace(root / "ws", build=False).read_text())
    data_cfg = yaml.safe_load(Path(retrieval["data_config"]).read_text())
    manifest_path = Path(data_cfg["processed_dir"]) / "splits" / "MANIFEST.json"
    freeze = freeze_version(items(), version="v0", guidelines=GUIDELINES, root=root / "challenge_sets",
                            split_manifest=manifest_path)
    store_path = root / "attributes.parquet"
    store().to_parquet(store_path, index=False)
    split_hash = json.loads(manifest_path.read_text())["split_manifest_sha256"]
    pool = _pool_run(root, "b4pool", B4_POOL, split_hash, "teacher-stub")
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "b6_rules.yaml").read_text())
    cfg.update(data_config=retrieval["data_config"], evaluation_config=retrieval["evaluation_config"],
               attribute_store=str(store_path), b4_pool_run=str(pool))
    path = root / "b6_rules.yaml"
    path.write_text(yaml.safe_dump(cfg))
    ledger = Path(yaml.safe_load(Path(retrieval["evaluation_config"]).read_text())["frozen_ledger"])
    return {"cfg": path, "exp": root / "experiments", "ledger": ledger, "freeze": freeze, "manifest": manifest_path,
            "split_hash": split_hash}


def s3_exit(root: Path) -> dict:
    """The workspace plus every S3 exit run (validation and challenge, filter and demote) and the report."""
    ws = workspace(root)
    cfg = yaml.safe_load(ws["cfg"].read_text())
    for split in ("validation", "challenge"):
        for policy in ("filter", "demote"):
            cfg["runs"][split][policy] = str(b6.run(ws["cfg"], split, policy, ws["exp"], scorer=StubScorer()))
    ws["cfg"].write_text(yaml.safe_dump(cfg))
    ws["report"] = b6.report(ws["cfg"], ws["exp"])
    ws["runs"] = cfg["runs"]
    return ws


def s4_workspace(root: Path) -> dict:
    """The workspace plus the S4 version `v1` (pointer moved to it), the B5 pool run, an extractor compare run whose
    validation F1 keeps the rules (no neural model is loaded) and `configs/b6.yaml` pointed at them."""
    ws = workspace(root)
    ws["s4"] = freeze_version(items(), version="v1", guidelines=GUIDELINES, root=root / "challenge_sets",
                              split_manifest=ws["manifest"], base=ws["freeze"])
    b5pool = _pool_run(root, "b5pool", B5_POOL, ws["split_hash"], StubB5.artifact_id)
    compare = root / "experiments" / "compare"
    compare.mkdir(parents=True)
    (compare / "run.json").write_text(json.dumps({"run_id": "compare", "model_dir": str(root / "no-neural-model")}))
    (compare / "metrics.json").write_text(json.dumps({"validation_micro_f1": {"query": {"rules": 0.7, "neural": 0.6},
                                                                              "product": {"rules": 0.5, "neural": 0.4}}}))
    story2 = yaml.safe_load(ws["cfg"].read_text())
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "b6.yaml").read_text())
    cfg.update({k: story2[k] for k in ("data_config", "evaluation_config", "attribute_store", "b4_pool_run")},
               b6_pool_run=str(b5pool), extractor_compare_run=str(compare), s4_version="v1")
    ws["cfg"] = root / "b6.yaml"
    ws["cfg"].write_text(yaml.safe_dump(cfg))
    return ws


def s4_exit(root: Path, heads: list[str] = B5_HEADS) -> dict:
    """The S4 workspace plus B6's validation and challenge runs under the default policy and the report."""
    ws = s4_workspace(root)
    cfg = yaml.safe_load(ws["cfg"].read_text())
    policy = cfg["violation_policy"]
    for split in ("validation", "challenge"):
        cfg["runs"][split][policy] = str(b6.run(ws["cfg"], split, policy, ws["exp"], scorer=StubScorer(),
                                                b6_scorer=StubB5(heads)))
    ws["cfg"].write_text(yaml.safe_dump(cfg))
    ws["report"] = b6.report(ws["cfg"], ws["exp"])
    ws["runs"] = cfg["runs"]
    return ws
