"""E01-REQ-36 … 57 and INV-22: preprocessing on the esci_tiny fixture."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import pytest

from substituterank.data_processing import preprocess
from substituterank.data_processing.download import write_manifest
from substituterank.data_processing.raw_loader import manifest_sha256
from tests.conftest import load_tiny_frames, write_tiny_raw

pytestmark = pytest.mark.data


def _build(rule: str = "majority", frames=None) -> dict:
    return preprocess.build(frames or load_tiny_frames(), {"seed": 13, "locale": "us", "conflict_rule": rule})


@pytest.fixture
def majority():
    return _build("majority")


def test_only_us_rows_written(majority):
    ex = majority["examples"]
    assert len(ex) == 13
    assert set(ex["product_locale"]) == {"us"}
    assert 16 not in set(ex["example_id"])
    assert set(majority["products"]["product_locale"]) == {"us"}


def test_join_uses_locale_and_product_id(majority):
    ex = majority["examples"]
    row = ex[ex["example_id"] == 1].iloc[0]
    joined = ex.merge(majority["products"], on=["product_locale", "product_id"])
    assert joined.loc[joined["example_id"] == 1, "product_title"].item() == "100W Braided USB-C Cable"
    assert row["product_locale"] == "us"
    assert "Cable USB-C 100W trenzado" not in set(joined["product_title"])


def test_exact_duplicate_removed(majority):
    assert (majority["examples"]["example_id"] == 6).sum() == 1
    assert majority["report"]["duplicates_removed"] == 1


def test_conflict_rule_majority(majority):
    ex = majority["examples"]
    pair = ex[(ex["query_id"] == 4) & (ex["product_id"] == "P002")]
    assert pair["esci_label"].tolist() == ["E"]
    assert majority["report"]["conflicting_pairs"] == 1


def test_conflict_rule_drop():
    ex = _build("drop")["examples"]
    assert len(ex) == 12
    assert ex[(ex["query_id"] == 4) & (ex["product_id"] == "P002")].empty


def test_majority_tie_drops_pair():
    frames = load_tiny_frames()
    ex = frames["examples"]
    frames["examples"] = ex[ex["example_id"] != 17]  # leaves E (9) and I (10): a tie
    out = _build("majority", frames)["examples"]
    assert out[(out["query_id"] == 4) & (out["product_id"] == "P002")].empty


def test_data_quality_report_on_fixture(majority):
    report = majority["report"]
    assert report["duplicates_removed"] == 1
    assert report["conflicting_pairs"] == 1
    assert report["missing_values"] == {"title": 0, "description": 2, "bullet_point": 1,
                                        "brand": 1, "color": 1, "esci_label": 0}


def test_catalog_holds_every_us_product(majority):
    products = majority["products"]
    assert sorted(products["product_id"]) == [f"P00{i}" for i in range(1, 8)]
    report = majority["report"]
    assert report["n_products"] == 7
    assert re.fullmatch(r"[0-9a-f]{64}", report["catalog_sha256"])
    assert _build()["report"]["catalog_sha256"] == report["catalog_sha256"]
    frames = load_tiny_frames()
    frames["products"] = frames["products"][frames["products"]["product_id"] != "P007"]
    frames["examples"] = frames["examples"][frames["examples"]["product_id"] != "P007"]
    without = _build("majority", frames)["report"]
    assert without["n_products"] == 6
    assert without["catalog_sha256"] != report["catalog_sha256"]


def test_candidate_groups(majority):
    groups = {
        row.query_id: {(c["product_id"], c["esci_label"]) for c in row.candidates}
        for row in majority["groups"].itertuples()
    }
    assert groups == {
        1: {("P001", "E"), ("P002", "S"), ("P003", "C")},
        2: {("P001", "E"), ("P002", "I")},
        3: {("P004", "E"), ("P005", "I")},
        4: {("P002", "E"), ("P001", "S")},
        5: {("P006", "E"), ("P007", "I")},
        6: {("P003", "E"), ("P001", "C")},
    }


def test_source_attached(majority):
    ex = majority["examples"]
    assert set(ex.loc[ex["query_id"] == 3, "source"]) == {"negations"}
    assert set(ex.loc[ex["query_id"] == 4, "source"]) == {"parse_pattern"}
    assert not ex["source"].isna().any()


def test_processed_label_distribution(majority):
    assert majority["report"]["labels"] == {
        "large": {"E": 6, "S": 2, "C": 2, "I": 3},
        "reduced": {"E": 5, "S": 1, "C": 2, "I": 3},
    }


def test_preprocess_run_record_provenance(tmp_path: Path):
    raw = write_tiny_raw(tmp_path / "raw")
    write_manifest(raw, approved_by="fixture", source_url="fixture://esci_tiny", source_revision="fixture")
    config = tmp_path / "data.yaml"
    config.write_text(f"seed: 13\nlocale: us\nconflict_rule: majority\nraw_dir: {raw}\n"
                      f"processed_dir: {tmp_path / 'processed'}\n")
    assert preprocess.main(["--config", str(config), "--experiments", str(tmp_path / "exp"),
                            "--tracker", "none"]) == 0
    (run_dir,) = (tmp_path / "exp").iterdir()
    record = json.loads((run_dir / "run.json").read_text())
    assert record["raw_manifest_sha256"] == manifest_sha256(raw)
    assert record["config_sha256"] and record["seed"] == 13 and record["hardware"]
    assert record["n_products"] == 7
    assert record["serialization_version"] == "v1"
    assert record["catalog_sha256"] == json.loads((tmp_path / "processed" / "data_quality.json").read_text())["catalog_sha256"]
    assert record["evidence_label"] != "MEASURED"
    assert len(pd.read_parquet(tmp_path / "processed" / "examples.parquet")) == 13
    serialized = pd.read_parquet(tmp_path / "processed" / "products_serialized_v1.parquet")
    assert set(serialized["serialization_version"]) == {"v1"} and len(serialized) == 7
