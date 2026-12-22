"""Shared E05 constraint fixtures: hand-made cases plus the esci_tiny US products."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import load_tiny_frames

CASES = json.loads((Path(__file__).resolve().parents[2] / "fixtures" / "constraints" / "cases.json").read_text())


def tiny_products() -> dict[str, dict]:
    """esci_tiny US products P001 … P007 keyed by product_id."""
    products = load_tiny_frames()["products"]
    us = products[products["product_locale"] == "us"]
    return {row["product_id"]: row for row in us.to_dict("records")}


@pytest.fixture
def cases() -> dict:
    return CASES
