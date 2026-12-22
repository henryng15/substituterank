"""E05-REQ-19 and INV-22: the CT-07 attribute store and its CT-11 run record."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

from substituterank.constraints import attribute_store
from substituterank.data_processing.preprocess import normalize_products
from tests.conftest import REPO_ROOT, load_tiny_frames

pytestmark = pytest.mark.data
RUN_FIELDS = ["run_id", "command", "config_sha256", "seed", "catalog_sha256", "hardware"]


def _run(config_path: Path, out_dir: Path, experiments: Path) -> dict:
    code = attribute_store.main(["--config", str(config_path), "--out-dir", str(out_dir),
                                 "--experiments", str(experiments)])
    assert code == 0
    (run_dir,) = list(experiments.iterdir())
    return json.loads((run_dir / "run.json").read_text())


@pytest.mark.fixture
def test_store_written_with_run_record(tmp_path):
    products = load_tiny_frames()["products"]
    processed = tmp_path / "processed"
    processed.mkdir()
    normalize_products(products[products["product_locale"] == "us"]).to_parquet(
        processed / "products.parquet", index=False)
    config = {"seed": 13, "processed_dir": str(processed), "serialization": {"version": "v1"}}
    config_path = tmp_path / "data.yaml"
    config_path.write_text(yaml.safe_dump(config))
    run = _run(config_path, processed / "attributes", tmp_path / "experiments")
    store = pd.read_parquet(processed / "attributes" / f"{attribute_store.EXTRACTOR_VERSION}.parquet")
    assert {"P001", "P002"} <= set(store["product_id"])
    assert json.loads(store[store["attribute"] == "power_w"]["value"].iloc[0]) == 100.0
    for name in RUN_FIELDS:
        assert run[name] is not None, name
    assert run["n_rows"] == len(store)


@pytest.mark.needs_data
@pytest.mark.slow
def test_store_on_real_catalog(tmp_path):
    if not (REPO_ROOT / "data" / "processed" / "products.parquet").exists():
        pytest.skip("processed ESCI catalog missing")
    run = _run(REPO_ROOT / "configs" / "data.yaml", tmp_path / "attributes", tmp_path / "experiments")
    store = pd.read_parquet(tmp_path / "attributes" / f"{attribute_store.EXTRACTOR_VERSION}.parquet")
    for name in RUN_FIELDS:
        assert run[name] is not None, name
    assert run["n_rows"] == len(store) > 0
    assert run["n_products"] > 1_000_000
    assert "price_usd" not in set(store["attribute"])
