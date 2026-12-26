"""E05-REQ-04 … E05-REQ-08: unit normalization to canonical units."""

from __future__ import annotations

import pytest

from substituterank.constraints.units import iter_quantities, normalize_quantity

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


@pytest.mark.parametrize(("text", "expected"), [
    ('1.5" wide', [(0.0381, "m")]),
    ("1.5'' wide", [(0.0381, "m")]),
    ('27"W chair', [(0.6858, "m")]),
    ("4-1/2-inch saw", [(0.1143, "m")]),
    ('3/8" drive', [(0.009525, "m")]),
    ("1,000 watts", [(1000.0, "W")]),
    ("52 x 14 x 6 inches", [(1.3208, "m"), (0.3556, "m"), (0.1524, "m")]),
    ("8x10mm", [(0.008, "m"), (0.01, "m")]),
    ("110/220V", [(110.0, "V"), (220.0, "V")]),
    ("4 x 1.5V cells", [(1.5, "V")]),
    ("2x 10W speakers", [(10.0, "W")]),
    ("Circle Rug 5'X5' for kids", [(1.524, "m"), (1.524, "m")]),
    # not quantities
    ("90's x 80's party", []),
    ('case for "iPhone 12" owners', []),
    ("model is 5' 9\" tall", []),
    ("8,27 inches", []),
])
def test_iter_quantities_reads_listing_formats(text, expected):
    assert [(v, u) for v, u, *_ in iter_quantities(text)] == [(pytest.approx(v), u) for v, u in expected]
