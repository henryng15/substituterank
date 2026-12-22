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


def test_constraint_training_set_has_no_unseen_product():
    """E05-REQ-67 (INV-4): a constraint training row with an unseen-product test product fails the build."""
    from substituterank.constraints.training_set import build_rows, check_training_rows
    from tests.challenge_fixture import TRAIN, UNSEEN, examples, rows_by_pid

    rows, _ = build_rows(examples(), rows_by_pid(), train_ids=TRAIN, banned_pairs=set())
    check_training_rows(rows, UNSEEN)
    injected = rows + [{**rows[0], "row_id": "ctr-x-P006", "product_id": "P006"}]
    with pytest.raises(LeakageError, match="P006"):
        check_training_rows(injected, UNSEEN)
    with pytest.raises(LeakageError, match="P007"):
        check_training_rows(rows + [{"row_id": "cf-x", "kind": "counterfactual", "query_id": "1",
                                     "product_ids": ["P001", "P007"]}], UNSEEN)


@pytest.mark.needs_data
@pytest.mark.slow
def test_real_constraint_training_set(tmp_path):
    """INV-4 on the real `train` build: the builder's leakage check passes and the CT-11 record holds the counts."""
    import json

    from substituterank.constraints import training_set

    if not (REPO_ROOT / "data" / "processed" / "attributes" / "rules-v0.parquet").exists():
        pytest.skip("build the CT-07 attribute store first")
    out = tmp_path / "rows.jsonl"
    assert training_set.main(["--config", str(REPO_ROOT / "configs" / "challenge.yaml"), "--out", str(out),
                              "--experiments", str(tmp_path / "exp")]) == 0
    [record] = [json.loads(p.read_text()) for p in (tmp_path / "exp").glob("*/run.json")]
    metrics = json.loads((tmp_path / "exp" / record["run_id"] / "metrics.json").read_text())
    assert metrics["n_pair_rows"] > 0 and record["splits_read"] == ["train"]
    assert sum(1 for _ in out.open()) == metrics["n_pair_rows"] + metrics["n_counterfactual_rows"]


@pytest.mark.fixture
def test_mave_unseen_asins_dropped(fixture_split, tmp_path):
    """E05-REQ-75 (INV-4): enabled, unseen-test ASINs are dropped and counted; disabled, no MAVE row is read."""
    from substituterank.constraints.train_extractor import mave_lines

    _, a = fixture_split
    unseen = set(a["unseen_product_ids"]) | {"B0UNSEEN01"}
    path = REPO_ROOT / "tests" / "fixtures" / "mave_tiny" / "mave.jsonl"
    lines, stats = mave_lines({"enabled": True, "path": str(path)}, unseen)
    assert [ln["id"] for ln in lines] == ["B0SEEN0001"] and lines[0]["origin"] == "mave"
    assert stats["n_rows"] == 3 and stats["n_dropped_unseen"] == 2
    lines, stats = mave_lines({"enabled": False, "path": str(tmp_path / "absent.jsonl")}, unseen)
    assert lines == [] and stats == {"enabled": False}
