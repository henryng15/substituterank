"""E01-REQ-67 … E01-REQ-70: leakage guards."""

from __future__ import annotations

import pandas as pd
import pytest

from substituterank.data_processing import preprocess, split
from substituterank.data_processing.leakage import (
    LeakageError,
    check_query_partition,
    check_row_carving,
    check_trec_overlap,
    check_unseen_products,
)
from tests.conftest import REPO_ROOT, load_tiny_frames

pytestmark = pytest.mark.data


@pytest.fixture
def fixture_split():
    examples = preprocess.build(load_tiny_frames(), {"seed": 13, "locale": "us", "conflict_rule": "majority"})["examples"]
    return examples, split.assign_splits(examples, {"seed": 13})


def test_query_in_two_splits_fails(fixture_split):
    _, a = fixture_split
    ids = {"train": [1, 2, 3, 4], "validation": [3], "test_official": [5, 6]}
    with pytest.raises(LeakageError, match="query 3"):
        check_query_partition(ids, a["clusters"])


def test_cluster_across_splits_fails(fixture_split):
    _, a = fixture_split
    ids = {"train": [1, 3, 4], "validation": [2], "test_official": [5, 6]}
    with pytest.raises(LeakageError, match=r"cluster \[1, 2\]"):
        check_query_partition(ids, a["clusters"])


def test_row_carved_validation_fails():
    pairs = pd.DataFrame({"query_id": [3, 3, 1], "product_id": ["P004", "P005", "P001"],
                          "split": ["validation", "train", "train"]})
    with pytest.raises(LeakageError, match=r"\[3\]"):
        check_row_carving(pairs)


def test_unseen_product_leakage_guards():
    unseen = ["P006", "P007"]
    with pytest.raises(LeakageError, match="P006.*training pairs"):
        check_unseen_products(unseen, training_product_ids=["P001", "P002", "P006"])
    with pytest.raises(LeakageError, match="P007.*MLM corpus"):
        check_unseen_products(unseen, mlm_corpus_ids=["P001", "P007"])
    with pytest.raises(LeakageError, match="P006.*MAVE"):
        check_unseen_products(unseen, mave_asins=["P006"])
    check_unseen_products(unseen, mave_asins=["P004"])


def test_trec_overlap_guard(fixture_split):
    examples, _ = fixture_split
    test = examples[examples["split"] == "test"]
    with pytest.raises(LeakageError, match="P006"):
        check_trec_overlap(pd.DataFrame({"product_id": ["P006"], "query": ["any"]}), test)
    with pytest.raises(LeakageError, match="query 6|test_official query 6"):
        check_trec_overlap(pd.DataFrame({"product_id": ["P004"], "query": ["100W USB-C charger"]}), test)
    check_trec_overlap(pd.DataFrame({"product_id": ["P004", "P005"], "query": ["slim phone case"] * 2}), test)


@pytest.mark.needs_data
@pytest.mark.slow
def test_real_splits_leakage_free():
    splits_dir = REPO_ROOT / "data" / "processed" / "splits"
    if not (splits_dir / "MANIFEST.json").exists():
        pytest.skip("run the split command on real ESCI first")
    manifest = split.read_split_manifest(splits_dir / "MANIFEST.json")
    ids = {name: [int(x) for x in (splits_dir / manifest["splits"][name]["query_ids_file"]).read_text().split()]
           for name in ("train", "validation", "test_official", "test_unseen_product")}
    examples = pd.read_parquet(REPO_ROOT / "data" / "processed" / "examples.parquet",
                               columns=["query_id", "query", "product_id"])
    queries = examples.drop_duplicates("query_id")
    clusters = dict(zip(queries["query_id"], queries["query"].map(split.normalize_query)))
    check_query_partition(ids, clusters)
    owner = {q: n for n in ("train", "validation", "test_official") for q in ids[n]}
    check_row_carving(examples.assign(split=examples["query_id"].map(owner)).dropna(subset=["split"]))
    train_val = set(ids["train"]) | set(ids["validation"])
    unseen = (splits_dir / manifest["unseen_product_ids_file"]).read_text().split()
    check_unseen_products(unseen, training_product_ids=examples.loc[examples["query_id"].isin(train_val), "product_id"])
    assert set(ids["test_unseen_product"]) <= set(ids["test_official"])
