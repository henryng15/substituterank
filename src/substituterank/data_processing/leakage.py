"""Leakage guards (E01-REQ-67 … E01-REQ-70; INV-1, INV-4).

`test_unseen_product` is a view of `test_official` (D-020), so only the partition
train / validation / test_official is checked for overlap.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import pandas as pd

from substituterank.data_processing.split import normalize_query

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
