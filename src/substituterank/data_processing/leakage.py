"""Leakage guards (E01-REQ-67 … E01-REQ-70; INV-1, INV-4).

`test_unseen_product` is a view of `test_official` (D-020), so only the partition
train / validation / test_official is checked for overlap.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path

import pandas as pd

from substituterank.data_processing.split import normalize_query, read_split_manifest

PARTITION = ("train", "validation", "test_official")


class LeakageError(AssertionError):
    """Data from a held-out split reached a split or corpus it must not touch."""


def check_query_partition(ids: Mapping[str, Iterable], clusters: Mapping | None = None) -> None:
    owner: dict = {}
    for split in PARTITION:
        for qid in ids.get(split, []):
            if qid in owner and owner[qid] != split:
                raise LeakageError(f"query {qid} is in {owner[qid]} and {split}")
            owner[qid] = split
    if clusters is None:
        return
    cluster_splits: dict[str, dict] = {}
    for qid, split in owner.items():
        cluster_splits.setdefault(clusters[qid], {})[qid] = split
    for members in cluster_splits.values():
        if len(set(members.values())) > 1:
            raise LeakageError(f"near-duplicate cluster {sorted(members)} spans {sorted(set(members.values()))}")


def check_row_carving(pairs: pd.DataFrame) -> None:
    """`pairs` has query_id and split per judged pair; every query must sit in one split."""
    n_splits = pairs.groupby("query_id")["split"].nunique()
    bad = sorted(n_splits.index[n_splits > 1])
    if bad:
        raise LeakageError(f"queries carved by row across splits: {bad}")


def check_unseen_products(unseen_ids: Iterable[str], *, training_product_ids: Iterable[str] = (),
                          mlm_corpus_ids: Iterable[str] = (), mave_asins: Iterable[str] = ()) -> None:
    unseen = set(unseen_ids)
    for name, ids in (("training pairs", training_product_ids), ("MLM corpus", mlm_corpus_ids),
                      ("MAVE training rows", mave_asins)):
        hit = sorted(unseen & set(ids))
        if hit:
            raise LeakageError(f"unseen-product id(s) {hit} found in {name}")


def check_trec_overlap(qrels: pd.DataFrame, test_official: pd.DataFrame) -> None:
    """`qrels` and `test_official` have product_id and query columns (test also query_id)."""
    products = sorted(set(qrels["product_id"]) & set(test_official["product_id"]))
    if products:
        raise LeakageError(f"TREC training qrels share product(s) {products} with test_official")
    test_text = {normalize_query(q): qid for qid, q in
                 test_official[["query_id", "query"]].drop_duplicates().itertuples(index=False)}
    for query in qrels["query"].drop_duplicates():
        key = normalize_query(query)
        if key in test_text:
            raise LeakageError(f"TREC training query {query!r} matches test_official query {test_text[key]}")


SPLIT_BUILD_CHECKS = ["query_partition", "near_duplicate_clusters", "row_carving", "unseen_products",
                      "unseen_within_test_official"]


def check_split_build(splits_dir: Path, examples_path: Path) -> list[str]:
    """INV-4 on a built CT-04 split: the checks of E01's real-split leakage test, on query IDs and product IDs only
    (no label is read). Returns the names of the checks run; raises `LeakageError` on the first failure."""
    splits_dir = Path(splits_dir)
    manifest = read_split_manifest(splits_dir / "MANIFEST.json")
    ids = {name: [int(x) for x in (splits_dir / manifest["splits"][name]["query_ids_file"]).read_text().split()]
           for name in ("train", "validation", "test_official", "test_unseen_product")}
    examples = pd.read_parquet(examples_path, columns=["query_id", "query", "product_id"])
    queries = examples.drop_duplicates("query_id")
    check_query_partition(ids, dict(zip(queries["query_id"], queries["query"].map(normalize_query))))
    owner = {q: n for n in PARTITION for q in ids[n]}
    check_row_carving(examples.assign(split=examples["query_id"].map(owner)).dropna(subset=["split"]))
    train_val = set(ids["train"]) | set(ids["validation"])
    unseen = (splits_dir / manifest["unseen_product_ids_file"]).read_text().split()
    check_unseen_products(unseen, training_product_ids=examples.loc[examples["query_id"].isin(train_val), "product_id"])
    if not set(ids["test_unseen_product"]) <= set(ids["test_official"]):
        raise LeakageError("test_unseen_product holds queries outside test_official")
    return list(SPLIT_BUILD_CHECKS)
