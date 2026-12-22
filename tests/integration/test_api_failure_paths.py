"""E07-REQ-12, 13, 15, 17, 18 (FP-2, FP-5, FP-6, FP-7; INV-16, INV-19) through the API on s1 workspace variants.

FP-1 teacher_timeout, FP-3 query_unparsed and FP-4 Unknown wait for the E05 / E06 stages (story Notes).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.inference.pipeline import SearchRequest
from tests.api_fixture import CT15_DEGRADED, QUERY, assert_envelope, client, ids
from tests.s1_fixture import edit_manifest, variant

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

DENSE = "b1-bge-small-flatip"


def _fail(*_args, **_kwargs):
    raise RuntimeError("branch down")


def _no_rerank(s1_workspace: Path, tmp: Path):
    rerank = {"teacher_dir": str(tmp / "missing"), "rerank_k": 20, "deadline_ms": None, "batch_size": 4,
              "device": "cpu"}
    return client(variant(s1_workspace, tmp, rerank=rerank), tmp, system="B4")


def _index_mismatch(s1_workspace: Path, tmp: Path):
    cfg = variant(s1_workspace, tmp)
    edit_manifest(tmp / "indexes" / DENSE, embedding_dim=16)
    return client(cfg, tmp)


def test_fp7_retrieval_unavailable(s1_workspace: Path, tmp_path: Path, monkeypatch):
    api = client(s1_workspace, tmp_path)
    monkeypatch.setattr(api.app.state.pipeline, "retrieve_bm25", _fail)
    monkeypatch.setattr(api.app.state.pipeline, "retrieve_dense", _fail)
    response = api.post("/search", json={"query": QUERY})
    assert_envelope(response, 503, "retrieval_unavailable")
    assert "results" not in response.json()


def test_fp2_no_rerank_returns_fused_order(s1_workspace: Path, tmp_path: Path):
    api = _no_rerank(s1_workspace, tmp_path)
    body = api.post("/search", json={"query": QUERY}).json()
    fused = api.app.state.pipeline.search(SearchRequest(query=QUERY, system="RRF", top_k=10))
    assert "no_rerank" in body["degraded"]
    assert [r["product_id"] for r in body["results"]] == [r.product_id for r in fused.results]
    assert "no_rerank" in api.get("/health").json()["degraded"]


def test_fp5_index_mismatch_serves_lexical_only(s1_workspace: Path, tmp_path: Path):
    api = _index_mismatch(s1_workspace, tmp_path)
    assert api.get("/health").json()["degraded"] == ["lexical_only"]
    response = api.post("/search", json={"query": QUERY})
    bm25 = api.app.state.pipeline.search(SearchRequest(query=QUERY, system="B0", top_k=100))
    assert response.json()["degraded"] == ["lexical_only"]
    assert set(ids(response)) <= {r.product_id for r in bm25.results}


def test_fp6_bm25_down_serves_dense_only(s1_workspace: Path, tmp_path: Path, monkeypatch):
    api = client(s1_workspace, tmp_path)
    dense = api.app.state.pipeline.search(SearchRequest(query=QUERY, system="B1", top_k=100))
    monkeypatch.setattr(api.app.state.pipeline, "retrieve_bm25", _fail)
    response = api.post("/search", json={"query": QUERY})
    assert response.status_code == 200 and response.json()["degraded"] == ["dense_only"]
    assert set(ids(response)) <= {r.product_id for r in dense.results}


def test_degraded_codes_stay_in_closed_set(s1_workspace: Path, tmp_path: Path, monkeypatch):
    healthy = client(s1_workspace, tmp_path / "healthy")
    assert healthy.post("/search", json={"query": QUERY}).json()["degraded"] == []
    apis = [_no_rerank(s1_workspace, tmp_path / "no-rerank"), _index_mismatch(s1_workspace, tmp_path / "mismatch"),
            client(s1_workspace, tmp_path / "bm25-down")]
    monkeypatch.setattr(apis[2].app.state.pipeline, "retrieve_bm25", _fail)
    seen = set()
    for api in [healthy, *apis]:
        degraded = api.post("/search", json={"query": QUERY}).json()["degraded"]
        assert isinstance(degraded, list) and set(degraded) <= CT15_DEGRADED
        seen |= set(degraded)
    assert seen == {"no_rerank", "lexical_only", "dense_only"}
