"""E07-REQ-20, REQ-21 (AD-20): `filter` lists Violated candidates in `excluded` on request; `demote` ranks them last."""

from __future__ import annotations

import pytest

from tests.api_fixture import Q1, Q2, by_id, check, ids

pytestmark = [pytest.mark.api, pytest.mark.fixture]


def test_filter_lists_violated_in_excluded(api):
    body = api.post("/search", json={"query": Q1, "violation_policy": "filter", "include_excluded": True}).json()
    assert len(body["results"]) == 8 and not {"FX-002", "FX-010"} & set(ids(body))
    assert ids(body, "excluded") == ["FX-002", "FX-010"]
    assert check(by_id(body, "FX-002", "excluded"), "power_w")["state"] == "violated"
    assert check(by_id(body, "FX-010", "excluded"), "length_m")["state"] == "violated"
    assert all(not r["eligible"] for r in body["excluded"])
    ring = api.post("/search", json={"query": Q2, "violation_policy": "filter", "include_excluded": True}).json()
    assert ids(ring, "excluded") == ["FX-005"]
    assert check(ring["excluded"][0], "feature:ring")["state"] == "violated"
    for body in ({"query": Q1, "violation_policy": "filter", "include_excluded": False},
                 {"query": Q1, "violation_policy": "filter"}):
        assert "excluded" not in api.post("/search", json=body).json()


def test_demote_ranks_violated_last(api):
    body = api.post("/search", json={"query": Q1, "violation_policy": "demote", "top_k": 10}).json()
    order = ids(body)
    assert order.index("FX-002") == 8 and order.index("FX-010") == 9  # ranks 9 and 10
    assert all(r["eligible"] for r in body["results"][:8]) and not any(r["eligible"] for r in body["results"][8:])
    assert by_id(body, "FX-002")["score"] == max(r["score"] for r in body["results"])  # 0.97, still last but one
    demoted = api.post("/search", json={"query": Q1, "violation_policy": "demote", "include_excluded": True}).json()
    assert demoted["excluded"] == []
