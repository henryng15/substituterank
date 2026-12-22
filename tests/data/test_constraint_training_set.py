"""Constraint training set for E04's Head 2 (E05-REQ-64, E05-REQ-65, E05-REQ-69; INV-2)."""

from __future__ import annotations

import pytest

from substituterank.constraints.training_set import build_rows
from tests.challenge_fixture import TRAIN, examples, items, rows_by_pid

pytestmark = [pytest.mark.data, pytest.mark.fixture]


def _build():
    return build_rows(examples(), rows_by_pid(), train_ids=TRAIN, banned_pairs=set())


def test_rows_hold_weak_label_fields():
    rows, stats = _build()
    pairs = [r for r in rows if r["kind"] == "pair"]
    assert pairs and stats["n_pair_rows"] == len(pairs)
    for r in pairs:
        assert r["parse"]["parse_status"] == "parsed" and r["parse"]["schema_version"] == "v0"  # CT-06
        assert all({"attribute", "value", "evidence_field", "extractor_version"} <= set(a) for a in r["attributes"])
        assert r["result"]["product_id"] == r["product_id"] and "eligible" in r["result"]  # CT-08
        assert {c["state"] for c in r["result"]["constraints"]} <= {"satisfied", "violated", "unknown"}
    cf = [r for r in rows if r["kind"] == "counterfactual"]
    assert len(cf) == stats["n_counterfactual_rows"] >= 1
    by_id = {r["row_id"]: r for r in pairs}
    challenge_ids = {it["item_id"] for it in items()}
    for r in cf:
        a, b = (by_id[i] for i in r["item_ids"])
        assert {a["product_id"], b["product_id"]} == set(r["product_ids"]) and a["query_id"] == b["query_id"]
        assert r["states"] == ["satisfied", "violated"] and r["row_id"] not in challenge_ids
    assert {tuple(r["product_ids"]) for r in cf} == {("K-100", "K-65")}


def test_train_split_only():
    rows, stats = _build()
    assert {r["query_id"] for r in rows} <= set(TRAIN)
    assert not {r["query_id"] for r in rows} & {"3", "4", "5", "6"}
    assert stats["n_train_queries_parsed"] >= 1


def test_rows_match_handoff_contract():
    pytest.skip("blocked on OQ-6: E04's Head 2 hand-off format and confidence cut-off are not settled "
                "(Winston with E04/E05, by S4 start)")
