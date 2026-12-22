"""E06-REQ-16 (HNSW without measured recall) and E06-REQ-18 (reduced index with a full-size encoder) start
`lexical_only` (FP-5, INV-16); with recall, or with the matching `dense.embedding_dim`, they serve.

E06-REQ-58 … REQ-60 (FP-1, FP-2, AD-9; INV-18, INV-19): the B8 cascade's teacher timeout, an unavailable student
and a refused teacher."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from substituterank.evaluation import run_baselines as rb
from substituterank.inference.pipeline import SearchPipeline, SearchRequest
from substituterank.retrieval.dense import DenseIndex, ann_recall, build_hnsw
from tests.cascade_fixture import StubStudent, cascade_pipeline
from tests.distill_fixture import tiny_teacher, tiny_teacher_base
from tests.integration.test_rerank_stage import SCORES, FakeClock, StubTeacher, ids
from tests.s1_fixture import variant

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

DENSE = "b1-bge-small-flatip"
QUERY = SearchRequest(query="usb c cable 100w", system="B1", top_k=3)


def _with_dense(s1_workspace: Path, tmp: Path, **dense) -> Path:
    cfg = yaml.safe_load(s1_workspace.read_text())
    return variant(s1_workspace, tmp, dense={**cfg["dense"], **dense})


def test_hnsw_without_recall_lexical_only(s1_workspace: Path, tmp_path: Path):
    cfg = _with_dense(s1_workspace, tmp_path, index_id="b1-hnsw")
    indexes = tmp_path / "indexes"
    flat = DenseIndex.load(indexes / DENSE)
    build_hnsw(flat, index_id="b1-hnsw", m=8, ef_construction=40, ef_search=64).save(indexes / "b1-hnsw")
    p = SearchPipeline.from_config(cfg)
    assert p.health["degraded"] == ["lexical_only"] and p.health["refused"] == {"retrieve_dense": "ann_recall"}
    hnsw = build_hnsw(flat, index_id="b1-hnsw", m=8, ef_construction=40, ef_search=64)
    ann_recall(hnsw, flat, flat.vectors[:4], 3)
    hnsw.save(indexes / "b1-hnsw")
    served = SearchPipeline.from_config(cfg)
    assert served.health["degraded"] == [] and served.dense.manifest["ann_recall"]["k"] == 3
    exact = SearchPipeline.from_config(_with_dense(s1_workspace, tmp_path / "exact"))
    assert [r.product_id for r in served.search(QUERY).results] == [r.product_id for r in exact.search(QUERY).results]


def test_dimension_mismatch_lexical_only(s1_workspace: Path, tmp_path: Path):
    base = variant(s1_workspace, tmp_path / "base")
    pf = tmp_path / "pf.yaml"
    pf.write_text(yaml.safe_dump({"seed": 13, "pipeline_config": str(base), "indexes": {"reduced": [
        {"source_index_id": DENSE, "index_id": "b1-d4", "embedding_dim": 4}]}}))
    (out,) = rb.build_reduced(pf, tmp_path / "experiments")
    reduced = DenseIndex.load(out)
    assert reduced.manifest["embedding_dim"] == 4 and reduced.manifest["reduction"] == {"method": "truncate",
                                                                                         "from_dim": 8}
    cfg = yaml.safe_load(base.read_text())
    mismatch = base.parent / "mismatch.yaml"
    mismatch.write_text(yaml.safe_dump({**cfg, "dense": {**cfg["dense"], "index_id": "b1-d4"}}))
    p = SearchPipeline.from_config(mismatch)
    assert p.health["degraded"] == ["lexical_only"] and p.health["refused"] == {"retrieve_dense": "embedding_dim"}
    matched = base.parent / "matched.yaml"
    matched.write_text(yaml.safe_dump({**cfg, "dense": {**cfg["dense"], "index_id": "b1-d4", "embedding_dim": 4}}))
    served = SearchPipeline.from_config(matched)
    assert served.health["degraded"] == [] and served.encoder.encode(["usb"], query=True).shape == (1, 4)
    assert len(served.search(QUERY).results) == 3
    full = base.parent / "full.yaml"  # a full-size index refused under a reduced `embedding_dim`
    full.write_text(yaml.safe_dump({**cfg, "dense": {**cfg["dense"], "embedding_dim": 4}}))
    assert SearchPipeline.from_config(full).health["refused"] == {"retrieve_dense": "embedding_dim"}


B8 = SearchRequest(query="usb c cable 100w", system="B8", top_k=10)


def test_teacher_timeout_returns_student_order():
    clock = FakeClock()
    teacher = StubTeacher(SCORES, clock, overrun_s=0.1)       # 100 ms against a 50 ms deadline
    p = cascade_pipeline(student=StubStudent(), teacher=teacher, teacher_deadline_ms=50, clock=clock)
    response = p.search(B8)                                    # uniform student: routed
    assert teacher.calls == 1 and response.degraded == ["teacher_timeout"]
    assert ids(response) == ["B001", "B002", "B003", "B005", "B004"]   # student order (ties by key), fused tail
    assert p.fallback_counts["teacher_timeout"] == 1 and response.timings_ms["rerank_teacher"] == pytest.approx(100)


def test_student_unavailable_no_rerank(s1_workspace: Path, tmp_path: Path):
    from substituterank.constraints.query_rules import extract_query_rules
    from substituterank.constraints.stage import ConstraintStage
    from tests.integration.test_pipeline_constraints import POOL, Q_CABLE, ROWS

    def constrained(**kw) -> SearchPipeline:
        return cascade_pipeline(POOL, constraints=ConstraintStage(ROWS, policy="demote", extractor=extract_query_rules),
                                rerank_k=4, **kw)

    b8 = constrained(student=None).search(SearchRequest(query=Q_CABLE, system="B8"))
    b6 = constrained(student=None).search(SearchRequest(query=Q_CABLE, system="B6-rules"))  # no teacher: fused order
    assert b8.degraded == ["no_rerank"] and [r.constraints for r in b8.results] == [r.constraints for r in b6.results]
    assert ids(b8) == ids(b6) and all(r.constraints for r in b8.results)
    base = tiny_teacher_base(tmp_path / "base")
    v2 = tiny_teacher(tmp_path / "v2", base, artifact_id="student-v2", role="student_ce",
                      serialization_version="v2-title")
    for student_dir, field in ((tmp_path / "missing", "manifest"), (v2, "serialization_version")):
        rerank = {"teacher_dir": None, "student_dir": str(student_dir), "rerank_k": 3, "deadline_ms": None,
                  "batch_size": 4, "device": "cpu", "cascade": {"signal": "entropy", "threshold": 1.0}}
        p = SearchPipeline.from_config(variant(s1_workspace, tmp_path / field, rerank=rerank))
        fused, b8 = (p.search(SearchRequest(query=B8.query, system=s)) for s in ("RRF", "B8"))
        assert p.refused == {"rerank_student": field} and b8.degraded == ["no_rerank"] and ids(b8) == ids(fused)


def test_teacher_manifest_mismatch_disables_escalation(s1_workspace: Path, tmp_path: Path, monkeypatch):
    from substituterank.models.multitask_ranker import TeacherScorer

    base = tiny_teacher_base(tmp_path / "base")
    student = tiny_teacher(tmp_path / "student", base, artifact_id="student-tiny", role="student_ce")
    rerank = {"teacher_dir": str(tiny_teacher(tmp_path / "teacher", base, serialization_version="v2-title")),
              "student_dir": str(student),
              "rerank_k": 3, "deadline_ms": None, "batch_size": 4, "device": "cpu",
              "cascade": {"signal": "entropy", "threshold": 0.0}}  # any entropy > 0: every query is uncertain
    p = SearchPipeline.from_config(variant(s1_workspace, tmp_path / "a", rerank=rerank))
    assert p.refused == {"rerank_teacher": "serialization_version"}
    assert p.health["cascade"]["teacher_escalation"] == "disabled"
    assert p.health["cascade"]["teacher_refused"] == "serialization_version"
    calls = []
    monkeypatch.setattr(TeacherScorer, "__call__", lambda self, q, keys: calls.append(q) or {})  # any score call
    response = p.search(B8)
    assert calls == [] and "rerank_teacher" not in response.timings_ms and response.degraded == []
    assert "student-tiny" in response.artifacts["model_artifact_ids"]
