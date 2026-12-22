"""E07-REQ-01, 02, 04, 06, 22: `/search` serializes the one SearchPipeline response (CT-14, CT-15, AD-2)."""

from __future__ import annotations

import pytest

from substituterank.inference.pipeline import STAGES, SearchRequest
from tests.api_fixture import QUERY, ids, spy_on

pytestmark = [pytest.mark.api, pytest.mark.fixture]


def test_valid_query_returns_ranked_results(api):
    response = api.post("/search", json={"query": QUERY, "top_k": 10})
    assert response.status_code == 200
    body = response.json()
    direct = api.app.state.pipeline.search(SearchRequest(query=QUERY, system="RRF", top_k=10))
    assert 1 < len(body["results"]) <= 10
    assert ids(response) == [r.product_id for r in direct.results]
    assert [r["rank"] for r in body["results"]] == list(range(1, len(body["results"]) + 1))


def test_top_k_limits_result_count(api):
    response = api.post("/search", json={"query": QUERY, "top_k": 3})
    assert response.status_code == 200 and len(response.json()["results"]) == 3
    assert ids(response) == ids(api.post("/search", json={"query": QUERY}))[:3]


def test_result_fields_match_ct15(api):
    """The fields the current pipeline produces; title, verdict, eligible, confidence and explanation arrive
    with the E05 / E06 stages (story Notes)."""
    for result in api.post("/search", json={"query": QUERY}).json()["results"]:
        assert isinstance(result["rank"], int) and result["product_id"] and result["product_locale"] == "us"
        assert isinstance(result["score"], float)
        assert result["constraints"] is None  # `verify` absent: not faked (CT-14)


def test_search_calls_pipeline_once(api, monkeypatch):
    calls = spy_on(api, monkeypatch)
    for n in (1, 2):
        assert api.post("/search", json={"query": QUERY, "top_k": 5, "rerank_k": 50}).status_code == 200
        assert len(calls) == n
    assert calls[0] == SearchRequest(query=QUERY, system="RRF", top_k=5, rerank_k=50)


def test_response_carries_request_id_and_artifacts(api):
    first, second = (api.post("/search", json={"query": QUERY}).json() for _ in range(2))
    assert first["request_id"] and second["request_id"] and first["request_id"] != second["request_id"]
    served = set(first["artifacts"]["index_ids"]) | set(first["artifacts"]["model_artifact_ids"])
    assert served == {a["id"] for a in api.get("/health").json()["artifacts"]}


def test_debug_timings_returns_ct18_stage_keys(api):
    timings = api.post("/search", json={"query": QUERY, "debug_timings": True}).json()["timings_ms"]
    assert {"retrieve_bm25", "retrieve_dense", "fuse", "total"} <= set(timings) <= set(STAGES) | {"total"}
    assert all(v >= 0 for v in timings.values()) and all(timings["total"] >= v for v in timings.values())
    for body in ({"query": QUERY, "debug_timings": False}, {"query": QUERY}):
        assert "timings_ms" not in api.post("/search", json=body).json()
