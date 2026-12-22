"""E05-REQ-17, E05-REQ-18: the rule product extractor (CT-07)."""

from __future__ import annotations

import pytest

from substituterank.constraints.product_rules import extract_product
from tests.unit.constraints.conftest import CASES, tiny_products

pytestmark = [pytest.mark.unit, pytest.mark.fixture]


def _key(r):
    return (r["attribute"], r["value"], r["unit"], r["raw_text"], r["evidence_field"], r["evidence_span"])


def test_p001_attribute_rows():
    rows = extract_product(tiny_products()["P001"])
    keys = [_key(r) for r in rows]
    assert ("power_w", 100.0, "W", "100W", "title", [0, 4]) in keys
    assert ("material", "braided", None, "Braided", "title", [5, 12]) in keys
    assert ("connector", "USB-C", None, "USB-C", "title", [13, 18]) in keys
    assert ("length_m", 2.0, "m", "2 meters", "bullet", [0, 8]) in keys
    assert all(r["extractor"] == "rules" and r["confidence"] is None for r in rows)
    assert all(r["product_id"] == "P001" and r["product_locale"] == "us" for r in rows)


def test_no_price_row_on_esci():
    products = list(tiny_products().values()) + [CASES["products"]["E-PRICE"]]
    for product in products:
        assert all(r["attribute"] != "price_usd" for r in extract_product(product))
