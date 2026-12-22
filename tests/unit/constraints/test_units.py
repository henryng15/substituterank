"""E05-REQ-04 … E05-REQ-08: unit normalization to canonical units."""

from __future__ import annotations

import pytest

from substituterank.constraints.units import normalize_quantity

pytestmark = pytest.mark.unit


def test_power_variants_to_watts():
    for text in ["100W", "100 watts", "100-watt"]:
        assert normalize_quantity(text, "W") == (100.0, "W")


def test_length_to_metres():
    value, unit = normalize_quantity("6.6 ft", "m")
    assert unit == "m" and value == pytest.approx(2.01168) and round(value, 2) == 2.01
    assert normalize_quantity("200 cm", "m") == (2.0, "m")
    assert normalize_quantity("2m", "m") == (2.0, "m")


def test_storage_decimal_convention():
    assert normalize_quantity("1TB", "GB") == (1000.0, "GB")
    assert normalize_quantity("512GB", "GB") == (512.0, "GB")


def test_storage_binary_units():
    assert normalize_quantity("1 TiB", "GB")[0] == pytest.approx(1099.511627776)
    assert normalize_quantity("512 GiB", "GB")[0] == pytest.approx(549.755813888)
    assert normalize_quantity("1TB", "GB") == (1000.0, "GB")


def test_unrecognised_unit_returns_none():
    assert normalize_quantity("5 zorbs", "W") is None
    assert normalize_quantity("100 parsecs", "m") is None
