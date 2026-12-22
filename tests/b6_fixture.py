"""E05 story 2 fixture workspace: esci_tiny (validation = queries 3, 4), the challenge fixture frozen as `v0` with
its CT-04 pointer, the rule attribute store, a stored B4 pool run and the S3 exit runs (stub teacher scores).
Values are fixture values, not measurements."""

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


class StubScorer:
    """Teacher stand-in for the challenge candidates: a fixed score per product."""

    artifact_id = "teacher-stub"
    SCORES = {"P002": 0.9, "K-65": 0.85, "P007": 0.8, "K-NOWATT": 0.7, "P001": 0.6, "C-PLAIN": 0.5, "K-100": 0.4,
              "P004": 0.3}

    def __call__(self, _query: str, keys: list) -> dict:
        return {k: self.SCORES.get(k[1], 0.0) for k in keys}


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
    pool = root / "experiments" / "b4pool"
    pool.mkdir(parents=True)
    (pool / "run.json").write_text(json.dumps({"run_id": "b4pool", "split_manifest_sha256": split_hash,
                                               "model_artifact_id": "teacher-stub", "rerank_k": 3}))
    write_per_query(pool / "per_query" / "P-B-validation.jsonl", [
        {"query_id": q, "system_id": "B4", "protocol": "P-B", "rerank_k": 3, "degraded": [],
         "ranked": [{"product_id": p, "product_locale": "us", "score": s, "rank": i + 1} for i, (p, s) in enumerate(r)]}
        for q, r in B4_POOL.items()])
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "b6_rules.yaml").read_text())
    cfg.update(data_config=retrieval["data_config"], evaluation_config=retrieval["evaluation_config"],
               attribute_store=str(store_path), b4_pool_run=str(pool))
    path = root / "b6_rules.yaml"
    path.write_text(yaml.safe_dump(cfg))
    ledger = Path(yaml.safe_load(Path(retrieval["evaluation_config"]).read_text())["frozen_ledger"])
    return {"cfg": path, "exp": root / "experiments", "ledger": ledger, "freeze": freeze}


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
