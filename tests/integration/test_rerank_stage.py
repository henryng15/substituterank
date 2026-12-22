"""E04-REQ-19 … REQ-26 (INV-17, INV-19, FP-2): the `rerank_teacher` stage and its `no_rerank` fallback."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

from substituterank.constraints.stage import ConstraintStage
from substituterank.inference.pipeline import SearchPipeline, SearchRequest
from tests.s1_fixture import variant
from tests.teacher_fixture import FUSED_Q1, teacher_artifact, tiny_teacher_base

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

Key = tuple[str, str]


class StubIndex:
    """A retrieval branch that returns its keys in list order (row i scores 1 / (i + 1))."""

    def __init__(self, ids: list[str], index_id: str):
        self.keys = [("us", p) for p in ids]
        self.row_of = {p: i for i, p in enumerate(ids)}
        self.manifest = {"index_id": index_id, "model_artifact_id": "stub-encoder"}

    def search(self, _query: Any, top_k: int) -> list[tuple[int, float]]:
        return [(i, 1.0 / (i + 1)) for i in range(len(self.keys))][:top_k]


class StubEncoder:
    def encode(self, texts: list[str], query: bool = False) -> np.ndarray:
        return np.zeros((len(texts), 2), dtype=np.float32)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class StubTeacher:
    """Scores from a dict; optionally advances the injected clock past the deadline."""

    artifact_id = "teacher-stub"

    def __init__(self, scores: dict[str, float], clock: FakeClock | None = None, overrun_s: float = 0.0):
        self.scores, self.clock, self.overrun_s, self.calls = scores, clock, overrun_s, 0

    def __call__(self, _query: str, keys: list[Key]) -> dict[Key, float]:
        self.calls += 1
        if self.clock is not None:
            self.clock.now += self.overrun_s
        return {("us", p): s for p, s in self.scores.items()}


def pipeline(ids: list[str] = FUSED_Q1, **kwargs) -> SearchPipeline:
    return SearchPipeline(bm25=StubIndex(ids, "stub-bm25"), dense=StubIndex(ids, "stub-dense"),
                          encoder=StubEncoder(), rerank_k=kwargs.pop("rerank_k", 3), **kwargs)


def ids(response) -> list[str]:
    return [r.product_id for r in response.results]


B4 = SearchRequest(query="usb c cable 100w", system="B4", top_k=10)
SCORES = {"B001": 0.9, "B003": 0.5, "B002": 0.1}


def test_rerank_teacher_orders_top_k_by_score():
    response = pipeline(teacher=StubTeacher(SCORES)).search(B4)
    print("reranked fixture pool:", ids(response))
    assert ids(response) == ["B001", "B003", "B002", "B005", "B004"]
    assert "rerank_teacher" in response.timings_ms and response.degraded == []
    assert response.system_id == "B4" and "teacher-stub" in response.artifacts["model_artifact_ids"]


def test_reranker_output_is_permutation_of_input():
    rng = np.random.default_rng(13)
    for n in [0, 1, 2, 5, *rng.integers(3, 101, size=20).tolist(), 100]:
        pool = [f"B{i:03d}" for i in rng.permutation(n)]
        scores = {p: float(s) for p, s in zip(pool, rng.random(n).round(2))}  # rounding makes ties
        p = pipeline(pool, teacher=StubTeacher(scores), rerank_k=int(rng.integers(1, 101)))
        response = p.search(SearchRequest(query="q", system="B4", top_k=max(n, 1)))
        out = ids(response)
        assert len(out) == n == len(set(out)) and set(out) == set(pool) and response.degraded == []


def test_rerank_deadline_returns_fused_order_no_rerank():
    clock = FakeClock()
    p = pipeline(teacher=StubTeacher(SCORES, clock, overrun_s=0.1), rerank_deadline_ms=50, clock=clock)
    response = p.search(B4)
    print("forced-deadline fixture pool:", ids(response), response.degraded)
    assert ids(response) == FUSED_Q1 == ["B003", "B001", "B002", "B005", "B004"]
    assert response.degraded == ["no_rerank"]


def _with_teacher(s1_workspace: Path, tmp: Path, teacher_dir: Path) -> Path:
    rerank = {"teacher_dir": str(teacher_dir), "rerank_k": 3, "deadline_ms": None, "batch_size": 4, "device": "cpu"}
    return variant(s1_workspace, tmp, rerank=rerank)


def _fused_and_b4(cfg: Path, query: str = "usb c cable 100w"):
    p = SearchPipeline.from_config(cfg)
    return p, p.search(SearchRequest(query=query, system="RRF")), p.search(SearchRequest(query=query, system="B4"))


def test_missing_teacher_serves_no_rerank(s1_workspace: Path, tmp_path: Path):
    _, fused, b4 = _fused_and_b4(_with_teacher(s1_workspace, tmp_path, tmp_path / "missing"))
    assert fused.degraded == [] and len(fused.results) > 1
    assert ids(b4) == ids(fused) and b4.degraded == ["no_rerank"]


def test_teacher_serialization_mismatch_serves_no_rerank(s1_workspace: Path, tmp_path: Path):
    art = teacher_artifact(tmp_path / "teacher", tiny_teacher_base(tmp_path / "base"), serialization_version="v2-title")
    p, fused, b4 = _fused_and_b4(_with_teacher(s1_workspace, tmp_path, art))
    assert p.refused["rerank_teacher"] == "serialization_version"
    assert ids(b4) == ids(fused) and b4.degraded == ["no_rerank"]


def test_loaded_teacher_reranks_the_fused_pool(s1_workspace: Path, tmp_path: Path):
    art = teacher_artifact(tmp_path / "teacher", tiny_teacher_base(tmp_path / "base"))
    p, fused, b4 = _fused_and_b4(_with_teacher(s1_workspace, tmp_path, art))
    assert p.health["degraded"] == [] and "rerank_teacher" in p.health["loaded_stages"]
    assert b4.degraded == [] and sorted(ids(b4)) == sorted(ids(fused)) and "rerank_teacher" in b4.timings_ms
    assert ids(b4)[3:] == ids(fused)[3:]  # below rerank_k the fused order stays


def test_no_rerank_still_runs_verify_stage():
    """B6-rules (B4 + the E05 stages) verifies the fused order when the teacher is absent; no rows: all Unknown."""
    b6 = B4.model_copy(update={"system": "B6-rules"})
    response = pipeline(teacher=None, constraints=ConstraintStage({})).search(b6)
    assert response.degraded == ["no_rerank"] and ids(response) == FUSED_Q1 and "verify" in response.timings_ms
    assert all([c["state"] for c in r.constraints] == ["unknown"] and r.eligible for r in response.results)


def test_no_rerank_without_verify_stage():
    p = pipeline(teacher=None)
    response = p.search(B4)
    assert response.degraded == ["no_rerank"] and all(r.constraints is None for r in response.results)
    assert "verify" in p.health["absent_stages"] and "verify" not in p.health["loaded_stages"]


def test_startup_health_records_no_rerank(s1_workspace: Path, tmp_path: Path):
    health = SearchPipeline.from_config(_with_teacher(s1_workspace, tmp_path, tmp_path / "missing")).health
    assert "no_rerank" in health["degraded"] and health["status"] == "degraded"
    assert "rerank_teacher" in health["refused"] and "rerank_teacher" in health["absent_stages"]


def test_no_teacher_configured_keeps_health_and_rrf_unchanged(s1_workspace: Path):
    cfg = yaml.safe_load(s1_workspace.read_text())
    assert cfg["rerank"]["teacher_dir"] is None
    p = SearchPipeline.from_config(s1_workspace)
    assert p.health["degraded"] == [] and "rerank_teacher" in p.health["absent_stages"]


def test_no_rerank_fallback_counter():
    clock = FakeClock()
    teacher = StubTeacher(SCORES, clock, overrun_s=0.1)
    p = pipeline(teacher=teacher, rerank_deadline_ms=50, clock=clock)
    for _ in range(3):
        assert p.search(B4).degraded == ["no_rerank"]
    assert p.fallback_counts["no_rerank"] == 3 == p.health["fallback_counts"]["no_rerank"]
    teacher.overrun_s = 0.0
    assert p.search(B4).degraded == []
    assert p.fallback_counts["no_rerank"] == 3
