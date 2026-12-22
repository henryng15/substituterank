"""E01-REQ-58 … E01-REQ-65: query-grouped, frozen split manifest."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from substituterank.data_processing import preprocess, split
from substituterank.data_processing.raw_loader import sha256_file
from tests.conftest import load_tiny_frames, tiny_cross_boundary, train40

pytestmark = pytest.mark.data

CONFIG = {"seed": 13, "locale": "us", "conflict_rule": "majority"}
INPUTS = {"raw_files": {"fixture": "0" * 64}, "examples_parquet_sha256": "1" * 64}


def _examples(frames=None):
    return preprocess.build(frames or load_tiny_frames(), dict(CONFIG))["examples"]


def _manifest(tmp_path: Path, frames=None, config=None):
    examples = _examples(frames)
    cfg = {**CONFIG, **(config or {})}
    assignment = split.assign_splits(examples, cfg)
    return split.build_manifest(examples, assignment, cfg, tmp_path / "splits", INPUTS), assignment


def test_official_test_unchanged(tmp_path):
    manifest, assignment = _manifest(tmp_path)
    assert assignment["ids"]["test_official"] == [5, 6]
    entry = manifest["splits"]["test_official"]
    assert (entry["n_queries"], entry["n_pairs"]) == (2, 4)


def test_validation_is_query_grouped_ten_percent():
    examples = train40()
    for cfg in ({"seed": 13, "splits": {"validation_fraction": 0.10}}, {"seed": 13}):
        ids = split.assign_splits(examples, cfg)["ids"]
        val, train = set(ids["validation"]), set(ids["train"])
        assert (len(val), len(train)) == (4, 36)
        assert not val & train and val | train == set(range(40))
        pair_split = examples["query_id"].map(lambda q: "validation" if q in val else "train")
        assert (pair_split.groupby(examples["query_id"]).nunique() == 1).all()


def test_near_duplicates_share_split(tmp_path):
    examples = _examples()
    for seed in range(20):
        ids = split.assign_splits(examples, {**CONFIG, "seed": seed, "splits": {"validation_fraction": 0.25}})["ids"]
        where = {q: name for name in ("train", "validation") for q in ids[name]}
        assert where[1] == where[2], seed
    manifest, _ = _manifest(tmp_path)
    assert manifest["near_duplicate_method"] == "token_sorted_text"
    assert "near_duplicate_threshold" in manifest


def test_cross_boundary_cluster_keeps_test_side(tmp_path):
    manifest, assignment = _manifest(tmp_path, tiny_cross_boundary())
    ids = assignment["ids"]
    assert 8 not in ids["train"] and 8 not in ids["validation"]
    assert 6 in ids["test_official"]
    assert manifest["n_removed_cross_boundary_queries"] == 1


def test_unseen_product_split(tmp_path):
    manifest, assignment = _manifest(tmp_path)
    assert assignment["ids"]["test_unseen_product"] == [5]
    assert assignment["unseen_product_ids"] == ["P006", "P007"]
    examples = _examples()
    seen = set(examples.loc[examples["query_id"].isin(assignment["ids"]["train"] + assignment["ids"]["validation"]),
                            "product_id"])
    assert not seen & {"P006", "P007"}
    assert manifest["splits"]["test_unseen_product"]["subset_of"] == "test_official"


def test_manifest_fields_per_split(tmp_path):
    manifest, _ = _manifest(tmp_path)
    s = manifest["splits"]
    assert (s["test_official"]["n_queries"], s["test_official"]["n_pairs"]) == (2, 4)
    assert s["test_official"]["label_distribution"] == {"E": 2, "S": 0, "C": 1, "I": 1}
    assert (s["test_unseen_product"]["n_queries"], s["test_unseen_product"]["n_pairs"]) == (1, 2)
    assert s["test_unseen_product"]["label_distribution"] == {"E": 1, "S": 0, "C": 0, "I": 1}
    tv_queries = s["train"]["n_queries"] + s["validation"]["n_queries"]
    tv_pairs = s["train"]["n_pairs"] + s["validation"]["n_pairs"]
    tv_labels = {k: s["train"]["label_distribution"][k] + s["validation"]["label_distribution"][k] for k in "ESCI"}
    assert (tv_queries, tv_pairs, tv_labels) == (4, 9, {"E": 4, "S": 2, "C": 1, "I": 2})
    for name in ("train", "validation", "test_official", "test_unseen_product"):
        assert s[name]["query_ids_sha256"] == sha256_file(tmp_path / "splits" / s[name]["query_ids_file"])
    assert manifest["inputs"] == INPUTS and manifest["seed"] == 13 and len(manifest["config_sha256"]) == 64


def test_manifest_hash_recomputes(tmp_path):
    manifest, _ = _manifest(tmp_path)
    assert split.manifest_hash(manifest) == manifest["split_manifest_sha256"]
    edited = copy.deepcopy(manifest)
    edited["splits"]["test_official"]["n_pairs"] = 5
    assert split.manifest_hash(edited) != manifest["split_manifest_sha256"]


def test_frozen_flags(tmp_path):
    s = _manifest(tmp_path)[0]["splits"]
    assert all(s[n]["frozen"] for n in ("test_official", "test_unseen_product", "challenge"))
    assert not s["train"]["frozen"] and not s["validation"]["frozen"]
    assert s["challenge"]["freeze_manifest"] is None


def test_query_carved_by_row_at_source_stays_test(tmp_path):
    """ESCI query 79706 has rows in both official splits; it stays test, its train rows drop."""
    frames = load_tiny_frames()
    ex = frames["examples"]
    extra = ex[ex["example_id"] == 12].assign(example_id=19, product_id="P003", esci_label="S", split="train")
    frames["examples"] = __import__("pandas").concat([ex, extra], ignore_index=True)
    manifest, assignment = _manifest(tmp_path, frames)
    assert 5 in assignment["ids"]["test_official"] and 5 not in assignment["ids"]["train"] + assignment["ids"]["validation"]
    assert manifest["source_row_carved_queries"] == [5]
    assert manifest["n_dropped_train_rows_of_test_queries"] == 1
    assert manifest["splits"]["test_official"]["n_pairs"] == 4
