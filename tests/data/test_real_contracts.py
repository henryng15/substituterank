"""E01-REQ-36 … 57 (real): processed ESCI tables pass every data contract."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from substituterank.data_processing.data_contract import check_processed
from tests.conftest import REPO_ROOT

pytestmark = [pytest.mark.data, pytest.mark.needs_data, pytest.mark.slow]

PROCESSED = REPO_ROOT / "data" / "processed"


def test_real_processed_tables_pass_contracts():
    if not (PROCESSED / "data_quality.json").exists():
        pytest.skip("run the preprocess command on real ESCI first")
    examples = pd.read_parquet(PROCESSED / "examples.parquet")
    products = pd.read_parquet(PROCESSED / "products.parquet", columns=["product_locale", "product_id"])
    check_processed(examples, products)
    report = json.loads((PROCESSED / "data_quality.json").read_text())
    assert report["rows_processed"] == len(examples)
    assert report["n_products"] == len(products)
    assert not examples["source"].isna().any()
    serialized = pd.read_parquet(PROCESSED / f"products_serialized_{report['serialization_version']}.parquet",
                                 columns=["product_id"])
    assert len(serialized) == len(products)
