"""E05-REQ-09 … E05-REQ-16 and INV-6: the rule query extractor (CT-06)."""

from __future__ import annotations

import pytest

from substituterank.constraints.query_rules import normalize_query, parse_query
from tests.unit.constraints.conftest import CASES

pytestmark = pytest.mark.unit
Q = CASES["queries"]


def _tuples(items):
    return [(c["attribute"], c["operator"], c["value"], c["hard"]) for c in items]


def test_laptop_query_matches_architecture_json():
    parsed = parse_query(Q["Q-LAPTOP"])
    assert parsed["category"] == "laptop"
    assert _tuples(parsed["constraints"]) == [
        ("ram_gb", ">=", 16, True), ("storage_gb", ">=", 512, True),
        ("price_usd", "<", 800, True), ("touchscreen", "=", False, True)]
    assert parsed["preferences"] == []
    assert parsed["exclusions"] == ["touchscreen"]
    assert parsed["parse_status"] == "parsed" and parsed["extractor"] == "rules"
    for c in parsed["constraints"]:
        assert c["raw_text"] and c["span"] is not None
        start, end = c["span"]
        assert parsed_text(Q["Q-LAPTOP"])[start:end] == c["raw_text"]


def parsed_text(query):
    return normalize_query(query)


def test_operator_phrases():
    expected = [("cable at least 100W", ">=", 100, "W"), ("cable under 2m", "<", 2.0, "m"),
                ("laptop more than 16GB RAM", ">", 16, "GB"), ("charger up to 65W", "<=", 65, "W"),
                ("cable exactly 2m", "=", 2.0, "m")]
    for query, op, value, unit in expected:
        (c,) = parse_query(query)["constraints"]
        assert (c["operator"], c["value"], c["unit"]) == (op, value, unit), query


def test_soft_marker_goes_to_preferences():
    parsed = parse_query("laptop with 16GB RAM, preferably 1TB SSD")
    assert _tuples(parsed["constraints"]) == [("ram_gb", ">=", 16, True)]
    assert _tuples(parsed["preferences"]) == [("storage_gb", ">=", 1000, False)]


def test_negation_words_fill_exclusions():
    assert parse_query(Q["Q-LAPTOP"])["exclusions"] == ["touchscreen"]
    assert parse_query(Q["Q-CASE"])["exclusions"] == ["feature:ring"]
    assert parse_query("usb-c cable no right angle")["exclusions"] == ["right_angle"]


def test_negation_emits_absence_constraint():
    assert ("touchscreen", "=", False, True) in _tuples(parse_query(Q["Q-LAPTOP"])["constraints"])
    assert _tuples(parse_query(Q["Q-CASE"])["constraints"]) == [("feature:ring", "=", False, True)]
    assert _tuples(parse_query("usb-c cable no right angle")["constraints"]) == [
        ("right_angle", "=", False, True)]


def test_price_bound_parses():
    (a,) = parse_query("laptop under $800")["constraints"]
    (b,) = parse_query("charger up to $49.99")["constraints"]
    assert (a["attribute"], a["operator"], a["value"], a["unit"]) == ("price_usd", "<", 800, "USD")
    assert (b["attribute"], b["operator"], b["value"], b["unit"]) == ("price_usd", "<=", 49.99, "USD")


def test_no_constraint_is_empty():
    parsed = parse_query(Q["Q-NONE"])
    assert parsed["parse_status"] == "empty"
    assert parsed["constraints"] == parsed["preferences"] == parsed["exclusions"] == []
    assert parsed["category"] is None


def test_extractor_error_is_failed_status():
    def stub(text):
        raise RuntimeError("boom")

    parsed = parse_query(Q["Q-CABLE"], extractor=stub)
    assert parsed["parse_status"] == "failed"
    assert parsed["constraints"] == parsed["preferences"] == parsed["exclusions"] == []


def test_query_normalizer_keeps_signal():
    out = normalize_query("Phone case without ring, not 100W, no 6.6 ft cable")
    for token in ["without", "not", "no", "100W", "6.6 ft"]:
        assert token in out


@pytest.mark.parametrize("query,attribute,operator", [
    ("apple watch band 38mm", "length_m", "="),
    ("4 inch car speakers", "length_m", "="),
    ("12v led light string", "voltage_v", "="),
    ("uv 36w bulb", "power_w", "="),
    ("500w power supply", "power_w", ">="),
    ("tv stand for 50 inch tv", "length_m", ">="),
    ("hdmi cable 3ft", "length_m", ">="),
    ("usb flash drive 64gb storage", "storage_gb", ">="),
    ("apple watch band at least 38mm", "length_m", ">="),
])
def test_bare_quantity_is_exact_only_where_the_size_must_fit(query, attribute, operator):
    assert [(c["attribute"], c["operator"]) for c in parse_query(query)["constraints"]] == [(attribute, operator)]


def test_negated_words_that_are_not_known_features_add_no_constraint():
    for query in ("feast without fear", "do not disturb sign", "not the end of the world"):
        assert parse_query(query)["constraints"] == [], query
    assert parse_query("phone case without rings")["exclusions"] == ["feature:ring"]


def test_number_after_a_number_is_not_an_exact_size():
    (c,) = parse_query("ipad 9 7 inch cover")["constraints"]
    assert c["operator"] == ">="
