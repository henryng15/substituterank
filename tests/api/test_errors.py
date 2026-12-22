"""E07-REQ-11, REQ-12 (FP-7, FP-8): every error body is the CT-15 envelope."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.api_fixture import QUERY, assert_envelope, serving_config

pytestmark = [pytest.mark.api, pytest.mark.fixture]


def _fail(*_args, **_kwargs):
    raise RuntimeError("branch down: secret stack detail")


@pytest.mark.parametrize("body", [{"query": ""}, {}, {"query": "a" * 10_000}, {"query": QUERY, "top_k": 0},
                                  {"query": QUERY, "rerank_k": 30}, {"query": QUERY, "debug_timings": "maybe"}])
def test_every_error_uses_ct15_envelope(api, body):
    error = assert_envelope(api.post("/search", json=body), 422, "invalid_request")
    assert "a" * 300 not in error["message"]  # the input is never echoed


def test_malformed_json_and_unknown_route_use_the_envelope(api):
    assert_envelope(api.post("/search", content=b"{not json", headers={"content-type": "application/json"}), 422)
    assert_envelope(api.get("/nope"), 404, "http_404")
    assert_envelope(api.get("/search"), 405, "http_405")


def test_both_branches_down_returns_503(api, monkeypatch):
    monkeypatch.setattr(api.app.state.pipeline, "retrieve_bm25", _fail)
    monkeypatch.setattr(api.app.state.pipeline, "retrieve_dense", _fail)
    response = api.post("/search", json={"query": QUERY})
    error = assert_envelope(response, 503, "retrieval_unavailable")
    assert "results" not in response.json() and "secret" not in error["message"]


def test_unexpected_failure_returns_500_envelope(s1_workspace: Path, tmp_path: Path, monkeypatch):
    from api.app import create_app

    app = create_app(serving_config(s1_workspace, tmp_path))
    monkeypatch.setattr(app.state.pipeline, "search", _fail)
    response = TestClient(app, raise_server_exceptions=False).post("/search", json={"query": QUERY})
    error = assert_envelope(response, 500, "internal_error")
    assert "secret" not in response.text and "RuntimeError" not in error["message"]
