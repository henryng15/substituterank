"""E05-REQ-39: the challenge-set tooling rejects an item that lacks a CT-16 field."""

from __future__ import annotations

import pytest

from substituterank.constraints.challenge import ChallengeError, check_item
from substituterank.constraints.schema import SchemaError
from tests.challenge_fixture import items

pytestmark = pytest.mark.unit


def test_fixture_items_are_complete():
    for item in items():
        check_item(item)


def test_item_missing_field_rejected():
    no_eligible = items()[0]
    del no_eligible["candidates"][0]["gold_eligible"]
    with pytest.raises(ChallengeError, match=r"ch-01.*candidates\[0\]\.gold_eligible"):
        check_item(no_eligible)
    no_origin = items()[1]
    del no_origin["origin"]
    with pytest.raises(ChallengeError, match="ch-02.*origin"):
        check_item(no_origin)


def test_item_bad_type_or_attribute_rejected():
    bad_type = items()[0]
    bad_type["constraint_type"] = "price"
    with pytest.raises(ChallengeError, match="constraint_type"):
        check_item(bad_type)
    bad_attr = items()[0]
    bad_attr["gold_constraints"]["constraints"][0]["attribute"] = "weight_kg"
    with pytest.raises(SchemaError, match="weight_kg"):
        check_item(bad_attr)
