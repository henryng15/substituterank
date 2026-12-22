"""E07-REQ-07 … REQ-10 (INV-20, FP-8): CT-15 request bounds answer 422 before the pipeline runs.

N and the K sets come from configs/serving.yaml, never from literals here.
"""

from __future__ import annotations

import pytest

from tests.api_fixture import QUERY, SERVING, assert_envelope, spy_on

pytestmark = [pytest.mark.api, pytest.mark.fixture]

N = SERVING["max_query_chars"]
TOP_K_MAX = SERVING["top_k_max"]
RERANK_K = SERVING["rerank_k_choices"]


@pytest.mark.parametrize("body", [{"query": ""}, {}, {"query": "   "}, {"query": None}])
def test_empty_query_returns_422_without_pipeline_call(api, monkeypatch, body):
    calls = spy_on(api, monkeypatch)
    assert_envelope(api.post("/search", json=body), 422, "invalid_request")
    assert calls == []


def test_query_over_n_chars_returns_422(api, monkeypatch):
    calls = spy_on(api, monkeypatch)
    assert_envelope(api.post("/search", json={"query": "a" * (N + 1)}), 422, "invalid_request")
    assert calls == []
    assert api.post("/search", json={"query": "a" * N}).status_code == 200 and len(calls) == 1


@pytest.mark.parametrize("top_k", [0, TOP_K_MAX + 1, -1, "ten", 2.5])
def test_top_k_out_of_range_returns_422(api, monkeypatch, top_k):
    calls = spy_on(api, monkeypatch)
    assert_envelope(api.post("/search", json={"query": QUERY, "top_k": top_k}), 422)
    assert calls == []


def test_top_k_in_range_is_served(api):
    assert len(api.post("/search", json={"query": QUERY, "top_k": 1}).json()["results"]) == 1
    assert api.post("/search", json={"query": QUERY, "top_k": TOP_K_MAX}).status_code == 200


@pytest.mark.parametrize("rerank_k", [5, 30, 101, 0])
def test_rerank_k_outside_set_returns_422(api, monkeypatch, rerank_k):
    assert rerank_k not in RERANK_K
    calls = spy_on(api, monkeypatch)
    assert_envelope(api.post("/search", json={"query": QUERY, "rerank_k": rerank_k}), 422)
    assert calls == []


@pytest.mark.parametrize("rerank_k", RERANK_K)
def test_rerank_k_in_set_is_served(api, rerank_k):
    assert api.post("/search", json={"query": QUERY, "rerank_k": rerank_k}).status_code == 200


def test_unknown_field_returns_422(api, monkeypatch):
    """`candidate_ids` and `system` are evaluation-side pipeline inputs, not CT-15 request fields."""
    calls = spy_on(api, monkeypatch)
    for extra in ({"candidate_ids": ["P001"]}, {"system": "B0"}):
        assert_envelope(api.post("/search", json={"query": QUERY, **extra}), 422)
    assert calls == []
