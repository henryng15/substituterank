"""E07-REQ-23: identical requests against unchanged artifacts return identical bodies (CT-14 determinism)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.api_fixture import QUERY, client

pytestmark = [pytest.mark.integration, pytest.mark.fixture]


def test_identical_requests_return_identical_order(s1_workspace: Path, tmp_path: Path):
    api = client(s1_workspace, tmp_path)
    request = {"query": QUERY, "top_k": 10, "debug_timings": True}
    bodies = [api.post("/search", json=request).json() for _ in range(5)]
    for body in bodies:
        del body["request_id"], body["timings_ms"]
    assert len(bodies[0]["results"]) > 1 and all(b == bodies[0] for b in bodies)
