"""E06 story 3 fixture: a stub student that returns fixed ESCI distributions, B8 pipelines on the stub retrieval pool,
and a calibration workspace on esci_tiny. Hand-made inputs, not measurements (D-002); every expected value in the
tests is computed by hand from these.

The validation P-A list of esci_tiny is query `3`: P004 (label E) and P005 (label I).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from substituterank.evaluation.protocols import per_query_path, write_per_query
from substituterank.inference.pipeline import SearchPipeline
from tests.conftest import REPO_ROOT
from tests.integration.test_rerank_stage import StubEncoder, StubIndex
from tests.s1_fixture import make_workspace
from tests.teacher_fixture import FUSED_Q1

GAIN = [1.0, 0.1, 0.01, 0.0]
UNIFORM = [0.25, 0.25, 0.25, 0.25]          # entropy ln 4 ≈ 1.386
CONFIDENT = [0.97, 0.01, 0.01, 0.01]        # entropy ≈ 0.168 (any permutation)
# Confident, different per product: student scores (Σ wₖ·pₖ) B002 0.9711, B003 0.1071, B001 0.0207.
CONFIDENT_POOL = {"B002": CONFIDENT, "B003": [0.01, 0.97, 0.01, 0.01], "B001": [0.01, 0.01, 0.97, 0.01]}
# The student's P-A validation probabilities: wrong at 0.9 on P004, right at 0.9 on P005 (overconfident).
STUDENT_PA = {"P004": [0.05, 0.9, 0.025, 0.025], "P005": [0.025, 0.025, 0.05, 0.9]}
# The teacher's: 0.5 on E for both, right on P004, wrong on P005 (ECE 0 before scaling: `negative`).
TEACHER_PA = {"P004": [0.5, 1 / 6, 1 / 6, 1 / 6], "P005": [0.5, 1 / 6, 1 / 6, 1 / 6]}


class StubStudent:
    """ESCI logits = log of a fixed distribution per product (uniform when not listed)."""

    artifact_id = "student-stub"
    gain_weights = GAIN

    def __init__(self, dists: dict[str, list[float]] | None = None):
        self.dists, self.calls = dists or {}, 0

    def esci_logits(self, _query: str, keys: list) -> dict:
        self.calls += 1
        return {k: np.log(self.dists.get(k[1], UNIFORM)).tolist() for k in keys}


def cascade_pipeline(ids: list[str] = FUSED_Q1, *, student: Any = None, teacher: Any = None, signal: str = "entropy",
                     threshold: float = 1.0, temperature: float = 1.0, teacher_deadline_ms: float | None = None,
                     **kwargs: Any) -> SearchPipeline:
    """B8 on the stub pool (rerank_k 3: head = the first three fused IDs)."""
    cascade = {"signal": signal, "threshold": threshold, "temperature": temperature,
               "teacher_deadline_ms": teacher_deadline_ms}
    return SearchPipeline(bm25=StubIndex(ids, "stub-bm25"), dense=StubIndex(ids, "stub-dense"), encoder=StubEncoder(),
                          student=student, teacher=teacher, rerank_k=kwargs.pop("rerank_k", 3), cascade=cascade,
                          **kwargs)


def _pa_run(root: Path, name: str, probs: dict[str, list[float]], split_hash: str) -> Path:
    run = root / name
    run.mkdir(parents=True)
    (run / "run.json").write_text(json.dumps({"run_id": name, "split_manifest_sha256": split_hash}))
    line = {"query_id": "3", "system_id": name, "protocol": "P-A", "degraded": [],
            "ranked": [{"product_id": p, "product_locale": "us", "rank": i + 1, "score": 1.0 / (i + 1),
                        "esci_probs": pr} for i, (p, pr) in enumerate(probs.items())]}
    return write_per_query(per_query_path(run, "P-A", "validation"), [line])


def calibration_config(root: Path) -> Path:
    """configs/cascade.yaml on esci_tiny with the student and teacher P-A files above; models under `root`."""
    retrieval = yaml.safe_load(make_workspace(root / "ws", build=False).read_text())
    data_cfg = yaml.safe_load(Path(retrieval["data_config"]).read_text())
    split_hash = json.loads((Path(data_cfg["processed_dir"]) / "splits" / "MANIFEST.json").read_text())[
        "split_manifest_sha256"]
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "cascade.yaml").read_text())
    cfg.update(data_config=retrieval["data_config"], evaluation_config=retrieval["evaluation_config"],
               models_dir=str(root / "models"))
    cfg["calibration"]["student"]["per_query_validation"] = str(_pa_run(root / "exp", "b7", STUDENT_PA, split_hash))
    cfg["calibration"]["teacher"]["per_query_validation"] = str(_pa_run(root / "exp", "b4", TEACHER_PA, split_hash))
    path = root / "cascade.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path


# --- the selection chain on esci_tiny (validation queries 3 and 4) -----------------------------------------------
# Fused pools and the stored B4 lists (rerank_k 10 covers each pool: the whole list in teacher order).
RRF_POOLS = {"3": ["P005", "P004", "P001", "P002"], "4": ["P002", "P001", "P003"]}
B4_LISTS = {"3": [("P004", 0.9), ("P005", 0.5), ("P001", 0.1), ("P002", 0.0)],
            "4": [("P001", 0.8), ("P002", 0.6), ("P003", 0.2)]}
# Student: P005, P004 uniform; P002, P001, P003 confident. Query 3: entropy (2 ln4 + 2 × 0.168) / 4 ≈ 0.78, order
# P002, P004, P005, P001 (disagreement 4 of 6 pairs); query 4: entropy ≈ 0.168, order P002, P001, P003 (= retrieval).
SWEEP_STUDENT = {"P002": CONFIDENT, "P001": [0.01, 0.97, 0.01, 0.01], "P003": [0.01, 0.01, 0.97, 0.01]}
P95 = {"teacher_only": 400.0, "student_only": 60.0}   # fixture P-F latencies; every threshold point 150 ms


RRF_POOL_RETRIEVAL = {"bm25": {"index_id": "b0-bm25"},
                      "dense": {"index_id": "b3-fixture-flatip", "artifact_id": "bi_encoder-b3-fixture"}}


def _run(root: Path, name: str, record: dict, lines: list[dict]) -> Path:
    (root / name).mkdir(parents=True)
    (root / name / "run.json").write_text(json.dumps({"run_id": name, **record}))
    write_per_query(per_query_path(root / name, "P-B", "validation"), lines)
    return root / name


def _line(q: str, ranked: list[tuple[str, float]], system: str) -> dict:
    return {"query_id": q, "system_id": system, "protocol": "P-B", "degraded": [],
            "ranked": [{"product_id": p, "product_locale": "us", "rank": i + 1, "score": s}
                       for i, (p, s) in enumerate(ranked)]}


def chain_config(root: Path) -> Path:
    """configs/cascade.yaml for sweep → P-F rows → select → freeze on esci_tiny; L = 200 ms."""
    from substituterank.retrieval.manifests import write_manifest
    from substituterank.training.calibrate import write_calibrator

    path = calibration_config(root)
    cfg = yaml.safe_load(path.read_text())
    split_hash = json.loads((root / "exp" / "b7" / "run.json").read_text())["split_manifest_sha256"]
    exp = root / "experiments"
    rrf = _run(exp, "rrf", {"split_manifest_sha256": split_hash, "rrf_k": 7},
               [_line(q, [(p, 1.0 / (i + 1)) for i, p in enumerate(ps)], "RRF") for q, ps in RRF_POOLS.items()])
    (rrf / "config.resolved.yaml").write_text(yaml.safe_dump(RRF_POOL_RETRIEVAL))
    b4 = _run(exp, "b4pool", {"split_manifest_sha256": split_hash, "rerank_k": 10, "model_artifact_id": "teacher-stub"},
              [_line(q, r, "B4") for q, r in B4_LISTS.items()])
    for name, ident in (("student", "student-stub"), ("teacher", "teacher-stub")):
        write_manifest(root / "models" / name, {"artifact_id": ident})
    row = {"temperature": 1.0, "ece_before": 0.4, "ece_after": 0.1, "outcome": "improved"}
    write_calibrator(root / "models", "student-stub", row, run_id="cal", split_manifest_sha256=split_hash)
    pf = yaml.safe_load((REPO_ROOT / "configs" / "pf.yaml").read_text())
    pf["pipeline_config"] = str(root / "ws" / "retrieval.yaml")
    (root / "pf.yaml").write_text(yaml.safe_dump(pf))
    cfg.update(pf_config=str(root / "pf.yaml"))
    cfg["cascade"].update(student_dir=str(root / "models" / "student"), teacher_dir=str(root / "models" / "teacher"),
                          calibrator_dir=str(root / "models" / "calibrator-student-stub"), latency_budget_ms=200)
    cfg["sweep"].update(rrf_run=str(rrf), b4_run=str(b4), signals=["entropy", "disagreement"], routed_fractions=[0.5])
    cfg["freeze"]["output"] = str(root / "cascade.frozen.yaml")
    path.write_text(yaml.safe_dump(cfg))
    return path


def pf_report(sweep_run: Path, experiments: Path) -> Path:
    """A P-F report of the sweep's pf_cascade.yaml as the harness writes it, with fixture latencies; each variant
    run folder holds its resolved pipeline config."""
    from substituterank.inference.latency import quality, variants

    pf = yaml.safe_load((sweep_run / "pf_cascade.yaml").read_text())
    rows = []
    for label, v in variants(pf, "cascade").items():
        run = experiments / f"pf-{label}"
        run.mkdir(parents=True)
        (run / "pipeline.resolved.yaml").write_text(yaml.safe_dump(v["pipeline"]))
        p95 = P95.get(label, 150.0)
        rows.append({"label": label, "run_id": run.name, "system": v["replay"]["system"],
                     "rerank_k": v["replay"]["rerank_k"], "reference": v["reference"], "config_sha256": label,
                     "raw_trace_path": f"benchmarks/traces/{run.name}/trace.jsonl", "p95_ms": p95,
                     "total_ms": {"p50": p95 / 2, "p95": p95, "p99": p95 + 10}, "mean_ms": p95 / 2,
                     "routed_to_teacher_fraction": None, **quality(v["quality"])})
    report = experiments / "pf-report"
    report.mkdir()
    (report / "metrics.json").write_text(json.dumps({"protocol": "P-F", "rows": rows, "trace_sha256": "t" * 64,
                                                     "hardware": {"cpu_model": "Fixture CPU 1"}}))
    return report
