"""Load raw ESCI files after checking them against CT-01 (E01-REQ-25)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd


class RawHashMismatch(RuntimeError):
    """A raw file's SHA-256 differs from data/raw/MANIFEST.json. Preprocessing stops."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def manifest_sha256(raw_dir: Path) -> str:
    return sha256_file(raw_dir / "MANIFEST.json")


def verify_raw(raw_dir: Path) -> dict:
    manifest = json.loads((raw_dir / "MANIFEST.json").read_text())
    if manifest.get("schema_version") != 1:
        raise ValueError(f"{raw_dir / 'MANIFEST.json'}: unknown schema_version {manifest.get('schema_version')}")
    for entry in manifest["files"]:
        actual = sha256_file(raw_dir / entry["name"])
        if actual != entry["sha256"]:
            raise RawHashMismatch(f"{entry['name']}: sha256 {actual} != manifest {entry['sha256']}")
    return manifest


def load_raw(raw_dir: Path, columns: dict[str, list[str]] | None = None,
             locale: str | None = None) -> dict[str, pd.DataFrame]:
    """Verify hashes, then read examples, products and sources (products of `locale` only, if given)."""
    verify_raw(raw_dir)
    product_filter = [("product_locale", "==", locale)] if locale else None
    columns = columns or {}
    return {
        "examples": pd.read_parquet(raw_dir / "shopping_queries_dataset_examples.parquet",
                                    columns=columns.get("examples")),
        "products": pd.read_parquet(raw_dir / "shopping_queries_dataset_products.parquet",
                                    columns=columns.get("products"), filters=product_filter),
        "sources": pd.read_csv(raw_dir / "shopping_queries_dataset_sources.csv", keep_default_na=False),
    }
