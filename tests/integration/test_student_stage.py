"""CT-14 `rerank_student` (B7) with the FP-2 `no_rerank` fallback (E06-REQ-59, E06-REQ-61, INV-19)."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.inference.pipeline import SearchPipeline, SearchRequest
from tests.distill_fixture import tiny_teacher, tiny_teacher_base
from tests.integration.test_rerank_stage import SCORES, FakeClock, StubTeacher, ids, pipeline
from tests.s1_fixture import variant
from tests.teacher_fixture import FUSED_Q1

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

B7 = SearchRequest(query="usb c cable 100w", system="B7", top_k=10)


class Broken:
    artifact_id = "student-broken"

    def __call__(self, _query, _keys):
        raise RuntimeError("student crashed")


def test_rerank_student_orders_top_k_by_score():
    student = StubTeacher(SCORES)
    response = pipeline(student=student).search(B7)
    assert ids(response) == ["B001", "B003", "B002", "B005", "B004"] and response.degraded == []
    assert "rerank_student" in response.timings_ms and "rerank_teacher" not in response.timings_ms
    assert response.system_id == "B7" and "teacher-stub" in response.artifacts["model_artifact_ids"]
    assert student.calls == 1


def test_student_failure_or_deadline_serves_fused_order():
    for p in (pipeline(student=Broken()), pipeline(student=None)):
        response = p.search(B7)
        assert ids(response) == FUSED_Q1 and response.degraded == ["no_rerank"]
    clock = FakeClock()
    p = pipeline(student=StubTeacher(SCORES, clock, overrun_s=0.1), rerank_deadline_ms=50, clock=clock)
    assert p.search(B7).degraded == ["no_rerank"] and p.fallback_counts["no_rerank"] == 1
    assert "rerank_student" in p.health["loaded_stages"]
    assert "rerank_student" in pipeline().health["absent_stages"]


def _with_student(s1_workspace: Path, tmp: Path, student_dir: Path) -> Path:
    rerank = {"teacher_dir": None, "student_dir": str(student_dir), "rerank_k": 3, "deadline_ms": None,
              "batch_size": 4, "device": "cpu"}
    return variant(s1_workspace, tmp, rerank=rerank)


def test_loaded_student_reranks_and_wrong_role_is_refused(s1_workspace: Path, tmp_path: Path):
    base = tiny_teacher_base(tmp_path / "base")
    student = tiny_teacher(tmp_path / "student", base, artifact_id="student-tiny", role="student_ce")
    p = SearchPipeline.from_config(_with_student(s1_workspace, tmp_path / "a", student))
    assert p.health["degraded"] == [] and "rerank_student" in p.health["loaded_stages"]
    fused, b7 = (p.search(SearchRequest(query="usb c cable 100w", system=s)) for s in ("RRF", "B7"))
    assert b7.degraded == [] and sorted(ids(b7)) == sorted(ids(fused)) and ids(b7)[3:] == ids(fused)[3:]
    assert "student-tiny" in b7.artifacts["model_artifact_ids"]

    teacher = tiny_teacher(tmp_path / "teacher", base)  # a teacher in the student slot is refused (AD-9)
    p = SearchPipeline.from_config(_with_student(s1_workspace, tmp_path / "b", teacher))
    assert p.refused["rerank_student"] == "role" and p.health["degraded"] == ["no_rerank"]
    assert p.search(B7).degraded == ["no_rerank"]
