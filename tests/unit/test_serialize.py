"""E01-REQ-48 … E01-REQ-53: CT-05 serialization."""

import pytest

from substituterank.data_processing.preprocess import normalize_products
from substituterank.data_processing.serialize import SerializationError, serialize_product
from tests.conftest import load_tiny_frames

pytestmark = pytest.mark.unit

P001_FULL = ("[TITLE] 100W Braided USB-C Cable\n[BRAND] Example Brand\n[COLOR] Black\n"
             "[FEATURES] 2 meters, USB-C to USB-C\n[DESCRIPTION] Supports charging up to 100W.")


def _product(pid: str) -> dict:
    products = normalize_products(load_tiny_frames()["products"])
    row = products[(products["product_id"] == pid) & (products["product_locale"] == "us")]
    return row.iloc[0].to_dict()


def test_field_order_v1():
    assert serialize_product(_product("P001")).text == P001_FULL


def test_empty_field_omitted():
    assert serialize_product(_product("P002")).text == (
        "[TITLE] 65W USB-C Cable 2m\n[COLOR] White\n[FEATURES] 2m cable\n"
        "[DESCRIPTION] Charges at 65W. Not braided."
    )


def test_title_only_variant():
    assert serialize_product(_product("P001"), fields=["title"]).text == "[TITLE] 100W Braided USB-C Cable"


def test_truncation_priority():
    assert serialize_product(_product("P001"), max_tokens=11).text == (
        "[TITLE] 100W Braided USB-C Cable\n[FEATURES] 2 meters, USB-C to USB-C"
    )
    assert serialize_product(_product("P001"), max_tokens=100).text == P001_FULL


def test_serialization_version_stamped():
    assert serialize_product(_product("P003")).serialization_version == "v1"


def test_unknown_serialization_version_raises():
    with pytest.raises(SerializationError, match="v9"):
        serialize_product(_product("P001"), version="v9")
