"""E05-REQ-40 … E05-REQ-42: items from verified specs, counterfactual links, real queries first."""

from __future__ import annotations

import pytest

from substituterank.constraints.challenge import build_item, check_item, generate, link_counterfactuals
from tests.challenge_fixture import rows_by_pid

pytestmark = [pytest.mark.unit, pytest.mark.fixture]
CABLE = "computer accessories"


def _states(item, attribute):
    return {s[i] for s in item["draft"].values()
            for i, c in enumerate(item["gold_constraints"]["constraints"]) if c["attribute"] == attribute}


def test_item_built_from_specs():
    rows = rows_by_pid()
    pool = {p: rows[p] for p in ("P001", "P002", "K-100", "K-NOWATT")}
    query = "usb-c cable at least {power}W".format(power=100)
    item = build_item(query, pool, origin="template", category=CABLE)
    [c] = item["gold_constraints"]["constraints"]
    assert (c["attribute"], c["operator"], c["value"]) == ("power_w", ">=", 100.0)
    assert {"satisfied", "violated"} <= _states(item, "power_w")
    assert item["constraint_type"] == "numeric" and item["review_status"] == "pending"
    check_item(item)
    assert all(c["gold_states"] == [] and c["gold_eligible"] is None for c in item["candidates"])


def test_counterfactual_link_one_attribute_only():
    rows = rows_by_pid()
    q = "usb-c cable at least 100W"
    k100, k65 = (build_item(q, rows, origin="template", category=CABLE, candidates=[p]) for p in ("K-100", "K-65"))
    link_counterfactuals([k100, k65], rows)
    assert k100["counterfactual_of"] is None and k65["counterfactual_of"] == k100["item_id"]
    p1, p2 = (build_item(q, rows, origin="template", category=CABLE, candidates=[p]) for p in ("P001", "P002"))
    link_counterfactuals([p1, p2], rows)
    assert p1["counterfactual_of"] is None and p2["counterfactual_of"] is None


def test_generator_emits_linked_pair():
    rows = rows_by_pid()
    pool = ["K-100", "K-65", "P001", "P002"]
    out, _ = generate([], [{"query": "usb-c cable at least 100W", "origin": "template", "category": CABLE,
                            "pool": pool}], rows, cap=10)
    pairs = [it for it in out if len(it["candidates"]) == 1]
    assert [c["product_id"] for it in pairs for c in it["candidates"]] == ["K-100", "K-65"]
    assert pairs[1]["counterfactual_of"] == pairs[0]["item_id"]


def test_real_queries_before_templates():
    rows = rows_by_pid()
    cable = ["P001", "P002", "K-100", "K-NOWATT"]
    real = [{"query": "usb c cable 100w 2m", "origin": "esci_source_bucket", "bucket": "parse_pattern",
             "category": CABLE, "pool": cable, "esci_query_id": "4"},
            {"query": "phone case without ring", "origin": "esci_source_bucket", "bucket": "negations",
             "category": "consumer electronics", "pool": ["P004", "P005"], "esci_query_id": "3"}]
    templates = [{"query": q, "origin": "template", "category": CABLE, "pool": cable}
                 for q in ("usb-c cable at least 100W", "usb-c cable at least 60W")]
    out, stats = generate(real, templates, rows, cap=3)
    assert [it["origin"] for it in out] == ["esci_source_bucket", "esci_source_bucket", "template"]
    assert out[0]["query"] == "phone case without ring" and out[0]["constraint_type"] == "negation"
    assert out[0]["esci_query_id"] == "3" and stats["n_items"] == 3
