"""E06-REQ-53, REQ-54, REQ-61, REQ-71 (INV-17, INV-21): the B8 cascade routes uncertain queries to the teacher,
keeps confident ones on the calibrated student, only reorders its pool and loads no generative LLM.

Stub retrieval returns the fused pool [B003, B001, B002, B005, B004]; rerank_k 3 reranks the first three. Teacher
scores B001 0.9, B003 0.5, B002 0.1 (teacher order B001, B003, B002)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from substituterank.inference.pipeline import SearchPipeline, SearchRequest
from tests.cascade_fixture import CONFIDENT_POOL, StubStudent, cascade_pipeline
from tests.distill_fixture import tiny_teacher, tiny_teacher_base
from tests.integration.test_rerank_stage import SCORES, StubTeacher, ids
from tests.s1_fixture import variant
from tests.unit.test_api_imports import LLM

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

B8 = SearchRequest(query="usb c cable 100w", system="B8", top_k=10)


def test_uncertain_query_routes_to_teacher():
    student, teacher = StubStudent(), StubTeacher(SCORES)   # uniform pairs: entropy ln 4 ≈ 1.386 > 1.0
    response = cascade_pipeline(student=student, teacher=teacher, threshold=1.0).search(B8)
    assert "rerank_teacher" in response.timings_ms              # CT-18 routed_to_teacher = true
    assert ids(response) == ["B001", "B003", "B002", "B005", "B004"] and response.degraded == []
    assert teacher.calls == 1 and response.artifacts["model_artifact_ids"][-2:] == ["student-stub", "teacher-stub"]


def test_confident_query_stays_on_student():
    teacher = StubTeacher(SCORES)
    for temperature, entropy in ((1.0, 0.1677), (1.5, 0.5123)):   # p^(1/T) renormalized, still below 1.0
        p = cascade_pipeline(student=StubStudent(CONFIDENT_POOL), teacher=teacher, temperature=temperature)
        response = p.search(B8)
        assert "rerank_teacher" not in response.timings_ms and "rerank_student" in response.timings_ms
        # calibrated student scores: B002 > B003 > B001, then the fused tail
        assert ids(response) == ["B002", "B003", "B001", "B005", "B004"] and response.degraded == []
        pool = [(("us", pid), 1.0) for pid in ["B003", "B001", "B002"]]
        assert p.rerank_cascade(B8.query, pool, 3)[1]["entropy"] == pytest.approx(entropy, abs=1e-4)
    assert teacher.calls == 0


def test_cascade_returns_permutation():
    pool = ["p1", "p2", "p3", "p4", "p5"]
    teacher = StubTeacher({"p1": 0.1, "p2": 0.9, "p3": 0.5})
    confident = {"p1": [0.01, 0.97, 0.01, 0.01], "p2": [0.01, 0.01, 0.97, 0.01], "p3": [0.97, 0.01, 0.01, 0.01]}
    for student in (StubStudent(), StubStudent(confident)):      # routed, then unrouted
        response = cascade_pipeline(pool, student=student, teacher=teacher).search(B8)
        out = ids(response)
        assert len(out) == 5 and len(set(out)) == 5 and set(out) == set(pool)
    assert teacher.calls == 1


def test_no_generative_llm_loaded(s1_workspace: Path, tmp_path: Path):
    from transformers import GenerationMixin

    base = tiny_teacher_base(tmp_path / "base")
    student = tiny_teacher(tmp_path / "student", base, artifact_id="student-tiny", role="student_ce")
    rerank = {"teacher_dir": str(tiny_teacher(tmp_path / "teacher", base)), "rerank_k": 3, "deadline_ms": None,
              "student_dir": str(student),
              "batch_size": 4, "device": "cpu", "cascade": {"signal": "entropy", "threshold": 0.0}}
    p = SearchPipeline.from_config(variant(s1_workspace, tmp_path / "a", rerank=rerank))
    assert p.health["cascade"]["teacher_escalation"] == "enabled" and p.search(B8).degraded == []
    assert not [m for m in sys.modules if m.split(".")[0] in LLM]
    for scorer in (p.student, p.teacher):
        assert not any(isinstance(m, GenerationMixin) for m in scorer.model.modules())
        config = scorer.model.backbone.config
        assert not config.is_decoder and not any("CausalLM" in a or "Generation" in a
                                                 for a in (config.architectures or []))
