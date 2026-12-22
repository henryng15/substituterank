"""E07-REQ-11, REQ-12 (FP-7, FP-8): every error body is the CT-15 envelope."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.api_fixture import Q1, assert_envelope, break_stage, make_app

pytestmark = [pytest.mark.api, pytest.mark.fixture]


def _fail(*_args, **_kwargs):
    raise RuntimeError("branch down: secret stack detail")


@pytest.mark.parametrize("body", [{"query": ""}, {}, {"query": "a" * 10_000}, {"query": Q1, "top_k": 0},
                                  {"query": Q1, "rerank_k": 30}, {"query": Q1, "debug_timings": "maybe"},
                                  {"query": Q1, "violation_policy": "drop"},
                                  {"query": Q1, "include_excluded": "maybe"}])
def test_every_error_uses_ct15_envelope(api, body):
    error = assert_envelope(api.post("/search", json=body), 422, "invalid_request")
    assert "a" * 300 not in error["message"]  # the input is never echoed


def test_malformed_json_and_unknown_route_use_the_envelope(api):
    assert_envelope(api.post("/search", content=b"{not json", headers={"content-type": "application/json"}), 422)
    assert_envelope(api.get("/nope"), 404, "http_404")
    assert_envelope(api.get("/search"), 405, "http_405")


def test_both_branches_down_returns_503(api, monkeypatch):
    break_stage(api, monkeypatch, "retrieval-down")
    response = api.post("/search", json={"query": Q1})
    error = assert_envelope(response, 503, "retrieval_unavailable")
    assert "results" not in response.json() and "secret" not in error["message"]


def test_unexpected_failure_returns_500_envelope(serving_mini: Path, tmp_path: Path, monkeypatch):
    app = make_app(serving_mini, tmp_path)
    monkeypatch.setattr(app.state.pipeline, "search", _fail)
    response = TestClient(app, raise_server_exceptions=False).post("/search", json={"query": Q1})
    error = assert_envelope(response, 500, "internal_error")
    assert "secret" not in response.text and "RuntimeError" not in error["message"]
