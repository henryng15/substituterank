"""E07-REQ-12 … 19, INV-12, 13, 16, 18, 19: every failure path FP-1 … FP-7 through the API on serving-mini variants."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.inference.pipeline import SearchRequest
from tests.api_fixture import CT15_DEGRADED, Q1, assert_envelope, break_stage, by_id, check, client, ids

pytestmark = [pytest.mark.integration, pytest.mark.fixture]


def _tier(result: dict) -> int:
    return 2 if not result["eligible"] else int(any(c["state"] == "unknown" for c in result["constraints"]))


def test_fp7_retrieval_unavailable(serving_mini: Path, tmp_path: Path, monkeypatch):
    api = client(serving_mini, tmp_path)
    break_stage(api, monkeypatch, "retrieval-down")
    response = api.post("/search", json={"query": Q1})
    assert_envelope(response, 503, "retrieval_unavailable")
    assert "results" not in response.json()


def test_fp1_teacher_timeout_returns_student_order(serving_mini: Path, tmp_path: Path):
    api = client(serving_mini, tmp_path, "teacher-timeout")
    body = api.post("/search", json={"query": Q1, "violation_policy": "demote"}).json()
    assert body["degraded"] == ["teacher_timeout"]
    assert ids(body)[0] == "FX-001" and ids(body)[-2:] == ["FX-002", "FX-010"]   # student order, not reversed
    assert "fx-teacher" not in body["artifacts"]["model_artifact_ids"]
    pipeline = api.app.state.pipeline
    reversed_teacher = pipeline.teacher(Q1, [("us", p) for p in ids(body)])
    assert max(reversed_teacher, key=reversed_teacher.get)[1] == "FX-006"           # the order that did not serve


def test_fp2_no_rerank_returns_fused_order(serving_mini: Path, tmp_path: Path):
    api = client(serving_mini, tmp_path, "no-rerank")
    body = api.post("/search", json={"query": Q1}).json()
    fused = [r.product_id for r in api.app.state.pipeline.search(SearchRequest(query=Q1, system="RRF",
                                                                                 top_k=10)).results]
    assert "no_rerank" in body["degraded"]
    # the fuse output, then the constraint stages: all-Satisfied before Unknown, Violated filtered (E04-REQ-24)
    tiers = {r["product_id"]: _tier(r) for r in body["results"]}
    assert ids(body) == sorted((p for p in fused if p in tiers), key=tiers.get)
    assert len(ids(body)) == 8 and all(r["constraints"] for r in body["results"])
    assert all(r["verdict"] is None and r["confidence"] is None for r in body["results"])   # no reranker: none
    assert "no_rerank" in api.get("/health").json()["degraded"]


def test_fp2_student_past_deadline_shows_no_verdict(api_healthy, monkeypatch):
    """A student that answers after the rerank deadline serves the fused order without its (partial) verdicts."""
    pipeline = api_healthy.app.state.pipeline
    monkeypatch.setattr(pipeline, "rerank_deadline_ms", 1.0)
    monkeypatch.setattr(pipeline, "clock", iter(range(0, 10**6, 10)).__next__)   # every call: +10 s
    body = api_healthy.post("/search", json={"query": Q1}).json()
    assert body["degraded"] == ["no_rerank"]
    assert all(r["verdict"] is None and r["confidence"] is None for r in body["results"])


def test_fp3_unparsed_query(serving_mini: Path, tmp_path: Path, monkeypatch):
    api = client(serving_mini, tmp_path)
    empty = api.post("/search", json={"query": "zzqx"}).json()
    assert empty["parsed"]["parse_status"] == "empty" and "query_unparsed" in empty["degraded"]
    break_stage(api, monkeypatch, "extractor-fails")
    failed = api.post("/search", json={"query": Q1, "include_excluded": True}).json()
    assert failed["parsed"]["parse_status"] == "failed" and "query_unparsed" in failed["degraded"]
    assert len(failed["results"]) == 10 and failed["excluded"] == []     # no constraint filtering
    assert all(r["eligible"] and r["constraints"] == [] for r in failed["results"])


def test_fp4_missing_attribute_is_unknown(api_healthy):
    body = api_healthy.post("/search", json={"query": Q1}).json()
    fx004 = by_id(body, "FX-004")
    power = check(fx004, "power_w")
    assert power["state"] == "unknown" and power["product_value"] is None and fx004["eligible"] is True


def test_fp5_index_mismatch_serves_lexical_only(serving_mini: Path, tmp_path: Path):
    api = client(serving_mini, tmp_path, "index-mismatch")
    assert api.get("/health").json()["degraded"] == ["lexical_only"]
    response = api.post("/search", json={"query": Q1})
    bm25 = api.app.state.pipeline.search(SearchRequest(query=Q1, system="B0", top_k=100))
    assert "lexical_only" in response.json()["degraded"]
    assert set(ids(response)) <= {r.product_id for r in bm25.results}


def test_fp6_bm25_down_serves_dense_only(serving_mini: Path, tmp_path: Path, monkeypatch):
    api = client(serving_mini, tmp_path)
    dense = api.app.state.pipeline.search(SearchRequest(query=Q1, system="B1", top_k=100))
    break_stage(api, monkeypatch, "bm25-down")
    response = api.post("/search", json={"query": Q1})
    assert response.status_code == 200 and "dense_only" in response.json()["degraded"]
    assert set(ids(response)) <= {r.product_id for r in dense.results}


def test_degraded_codes_stay_in_closed_set(serving_mini: Path, tmp_path: Path, monkeypatch):
    healthy = client(serving_mini, tmp_path / "healthy")
    assert healthy.post("/search", json={"query": Q1}).json()["degraded"] == []
    apis = [client(serving_mini, tmp_path / n, n) for n in ("teacher-timeout", "no-rerank", "index-mismatch")]
    for name in ("bm25-down", "extractor-fails"):
        apis.append(client(serving_mini, tmp_path / name))
        break_stage(apis[-1], monkeypatch, name)
    seen = set()
    for api in [healthy, *apis]:
        degraded = api.post("/search", json={"query": Q1}).json()["degraded"]
        assert isinstance(degraded, list) and set(degraded) <= CT15_DEGRADED
        seen |= set(degraded)
    assert seen == CT15_DEGRADED


def test_state_comes_from_evaluator_not_head2(api_healthy):
    """The stub teacher's Head 2 says FX-002 is satisfied at 0.99; the evaluator's state stands (AD-3). Head 2 is not
    placed in the serving output yet (D-027 / E04-REQ-63 open), so the pipeline never asks it."""
    body = api_healthy.post("/search", json={"query": Q1, "violation_policy": "demote"}).json()
    teacher = api_healthy.app.state.pipeline.teacher
    assert teacher.stub["head2"]["FX-002"][0] == 0.99 and "fx-teacher" in body["artifacts"]["model_artifact_ids"]
    power = check(by_id(body, "FX-002"), "power_w")
    assert power["state"] == "violated" and by_id(body, "FX-002")["eligible"] is False
    assert all(c["neural_constraint_probs"] is None for r in body["results"] for c in r["constraints"])
    assert teacher.head2_calls == 0


@pytest.fixture(scope="module")
def api_healthy(serving_mini: Path, tmp_path_factory: pytest.TempPathFactory):
    return client(serving_mini, tmp_path_factory.mktemp("healthy"))
