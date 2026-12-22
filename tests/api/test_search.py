"""E07-REQ-01 … 04, 06, 22, 24, INV-14, INV-15: `/search` serializes the one SearchPipeline response (CT-14, CT-15,
AD-2) on `serving-mini` (B8: calibrated stub student, router, stub teacher, constraint stages)."""

from __future__ import annotations

import numpy as np
import pytest

from substituterank.constraints.stage import explain
from substituterank.inference.pipeline import STAGES, SearchRequest
from substituterank.ranking.router import softmax
from tests.api_fixture import PRODUCTS, Q1, Q4, TEMPERATURE, by_id, check, ids, spy_on

pytestmark = [pytest.mark.api, pytest.mark.fixture]

Q1_DEMOTE = ["FX-001", "FX-007", "FX-008", "FX-009", "FX-004", "FX-003", "FX-005", "FX-006", "FX-002", "FX-010"]
CT08 = {"attribute", "operator", "target_value", "product_value", "state"}


def test_valid_query_returns_ranked_results(api):
    response = api.post("/search", json={"query": Q1, "top_k": 10, "violation_policy": "demote"})
    assert response.status_code == 200
    body = response.json()
    direct = api.app.state.pipeline.search(SearchRequest(query=Q1, system="B8", top_k=10, violation_policy="demote"))
    assert ids(response) == Q1_DEMOTE == [r.product_id for r in direct.results]
    assert [r["rank"] for r in body["results"]] == list(range(1, 11))


def test_top_k_limits_result_count(api):
    response = api.post("/search", json={"query": Q1, "top_k": 3})
    assert response.status_code == 200 and ids(response) == ["FX-001", "FX-007", "FX-008"]


def test_result_fields_match_ct15(api):
    results = api.post("/search", json={"query": Q1, "violation_policy": "demote"}).json()["results"]
    for r in results:
        for name in ("rank", "product_id", "product_locale", "title", "verdict", "constraints", "eligible",
                     "confidence", "explanation"):
            assert r[name] is not None, name
        p = PRODUCTS[r["product_id"]]
        assert r["product_locale"] == "us" and r["title"] == p["title"] and r["verdict"] == p["verdict"]
        assert r["constraints"] and all(CT08 <= set(c) for c in r["constraints"])
        assert isinstance(r["eligible"], bool) and isinstance(r["explanation"], str)
    assert by_id({"results": results}, "FX-003")["verdict"] == "C"


def test_confidence_is_calibrated_pipeline_value(api):
    """The stub student's logits are T·log p and the calibrator divides by T, so confidence = max p."""
    student = api.app.state.pipeline.student
    for r in api.post("/search", json={"query": Q1, "top_k": 10}).json()["results"]:
        calibrated = softmax(student.stub["logits"][r["product_id"]], TEMPERATURE)
        assert isinstance(r["confidence"], float) and 0 <= r["confidence"] <= 1
        assert r["confidence"] == pytest.approx(float(np.max(calibrated)), abs=1e-9)
        assert r["confidence"] == pytest.approx(max(PRODUCTS[r["product_id"]]["probs"]), abs=1e-9)
        assert r["confidence"] != pytest.approx(float(np.max(softmax(student.stub["logits"][r["product_id"]]))))


def test_search_calls_pipeline_once(api, monkeypatch):
    calls = spy_on(api, monkeypatch)
    for n in (1, 2):
        assert api.post("/search", json={"query": Q1, "top_k": 5, "rerank_k": 50,
                                         "violation_policy": "demote"}).status_code == 200
        assert len(calls) == n
    assert calls[0] == SearchRequest(query=Q1, system="B8", top_k=5, rerank_k=50, violation_policy="demote")


def test_response_carries_request_id_and_artifacts(api):
    first, second = (api.post("/search", json={"query": Q1}).json() for _ in range(2))
    assert first["request_id"] and second["request_id"] and first["request_id"] != second["request_id"]
    served = first["artifacts"]["index_ids"] + first["artifacts"]["model_artifact_ids"]
    assert sorted(served) == sorted(a["id"] for a in api.get("/health").json()["artifacts"])


def test_debug_timings_returns_ct18_stage_keys(api):
    timings = api.post("/search", json={"query": Q1, "debug_timings": True}).json()["timings_ms"]
    assert list(timings) == [*STAGES, "total"]
    assert set(STAGES) == {"extract", "retrieve_bm25", "retrieve_dense", "fuse", "rerank_student", "rerank_teacher",
                           "verify", "rank_and_explain"}
    assert all(v >= 0 for v in timings.values()) and all(timings["total"] >= v for v in timings.values())
    for body in ({"query": Q1, "debug_timings": False}, {"query": Q1}):
        assert "timings_ms" not in api.post("/search", json=body).json()


def test_explanations_are_templates(api):
    body = api.post("/search", json={"query": Q1, "violation_policy": "demote"}).json()
    fx002, fx001 = by_id(body, "FX-002"), by_id(body, "FX-001")
    assert fx002["explanation"] == "Fails the minimum-power requirement (65W < 100W)"
    assert all(c["state"] == "satisfied" for c in fx001["constraints"]) and len(fx001["constraints"]) == 3
    for name in ("minimum-power", "minimum-length", "material"):
        assert f"Meets the {name} requirement" in fx001["explanation"]
    for r in body["results"]:
        assert r["explanation"] == explain(r["constraints"])


def test_unknown_ranks_below_all_satisfied(api):
    results = api.post("/search", json={"query": Q1, "violation_policy": "filter"}).json()["results"]
    order = [r["product_id"] for r in results]
    assert order.index("FX-004") > order.index("FX-009")  # 0.92 with an Unknown below 0.86 all-Satisfied
    tiers = [any(c["state"] == "unknown" for c in r["constraints"]) for r in results]
    assert tiers == sorted(tiers)  # every all-Satisfied result before every result with an Unknown


def test_soft_preference_never_removes(api):
    """rules-v0 reads "preferred" as no soft marker, so Q4's braided is a hard check that FX-010 (no material row)
    meets as Unknown; "preferably braided" makes it a preference. Neither removes FX-010 (INV-15)."""
    base = api.post("/search", json={"query": "USB-C cable at least 100W", "include_excluded": True}).json()
    for query in (Q4, "USB-C cable at least 100W, preferably braided"):
        body = api.post("/search", json={"query": query, "violation_policy": "filter", "include_excluded": True})
        body = body.json()
        assert "FX-010" in ids(body) and "FX-010" not in ids(body, "excluded")
        for pid in ("FX-010", "FX-001"):
            r, b = by_id(body, pid), by_id(base, pid)
            assert r["score"] == b["score"] and b["soft_score_adjustment"] == 0
            adjusted = r["score"] + r["soft_score_adjustment"]
            assert adjusted - (b["score"] + b["soft_score_adjustment"]) == pytest.approx(r["soft_score_adjustment"])
    preferred = api.post("/search", json={"query": "USB-C cable at least 100W, preferably braided"}).json()
    assert [p["attribute"] for p in preferred["parsed"]["preferences"]] == ["material"]
    assert by_id(preferred, "FX-001")["soft_score_adjustment"] == pytest.approx(0.05)   # Satisfied preference
    assert by_id(preferred, "FX-010")["soft_score_adjustment"] == 0                    # Unknown: no change
    assert check(by_id(preferred, "FX-010"), "power_w")["state"] == "satisfied"
