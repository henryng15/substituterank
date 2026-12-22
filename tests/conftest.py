"""Shared test fixtures. The default selection runs offline on hand-made fixtures only."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = REPO_ROOT / "tests" / "fixtures" / "esci_tiny"
REAL_RAW_DIR = REPO_ROOT / "data" / "raw"

EXAMPLES_FILE = "shopping_queries_dataset_examples.parquet"
PRODUCTS_FILE = "shopping_queries_dataset_products.parquet"
SOURCES_FILE = "shopping_queries_dataset_sources.csv"


def load_tiny_frames() -> dict[str, pd.DataFrame]:
    """Read the esci_tiny CSVs with the raw ESCI dtypes."""
    examples = pd.read_csv(FIXTURE_DIR / "examples.csv", keep_default_na=False)
    products = pd.read_csv(
        FIXTURE_DIR / "products.csv",
        keep_default_na=False,
        na_values=["null"],
        dtype=str,
    )
    sources = pd.read_csv(FIXTURE_DIR / "sources.csv", keep_default_na=False)
    return {"examples": examples, "products": products, "sources": sources}


def write_tiny_raw(target: Path) -> Path:
    """Write the fixture under the real ESCI file names (parquet + CSV)."""
    target.mkdir(parents=True, exist_ok=True)
    frames = load_tiny_frames()
    frames["examples"].to_parquet(target / EXAMPLES_FILE, index=False)
    frames["products"].to_parquet(target / PRODUCTS_FILE, index=False)
    frames["sources"].to_csv(target / SOURCES_FILE, index=False)
    return target


@pytest.fixture
def data_root(request: pytest.FixtureRequest) -> Path:
    """Fixture data by default; the real raw folder only for `needs_data` tests."""
    if request.node.get_closest_marker("needs_data"):
        return REAL_RAW_DIR
    return FIXTURE_DIR


@pytest.fixture
def tiny_frames() -> dict[str, pd.DataFrame]:
    return load_tiny_frames()


@pytest.fixture
def tiny_raw(tmp_path: Path) -> Path:
    return write_tiny_raw(tmp_path / "raw")


@pytest.fixture
def real_raw_dir() -> Path:
    if not (REAL_RAW_DIR / "MANIFEST.json").exists():
        pytest.skip("real ESCI files not downloaded (needs owner approval, D-015)")
    return REAL_RAW_DIR


def tiny_variant(kind: str) -> dict[str, pd.DataFrame]:
    """Broken variants of esci_tiny (story 1.2): `missing_product` and `bad_label`."""
    frames = load_tiny_frames()
    examples = frames["examples"]
    if kind == "missing_product":
        extra = {"example_id": 18, "query": "usb-c cable 100w 2m braided", "query_id": 1,
                 "product_id": "P999", "product_locale": "us", "esci_label": "I",
                 "small_version": 1, "large_version": 1, "split": "train"}
        frames["examples"] = pd.concat([examples, pd.DataFrame([extra])], ignore_index=True)
    elif kind == "bad_label":
        examples.loc[examples["example_id"] == 13, "esci_label"] = "X"
    else:
        raise ValueError(kind)
    return frames
