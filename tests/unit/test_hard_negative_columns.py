"""Experiment B in the B2 trainer: mined hard negatives become extra in-batch columns (story 3.3)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from substituterank.retrieval import train_biencoder as tb
from tests.b2_fixture import train_cfg

pytestmark = pytest.mark.unit


def test_one_hard_negative_per_row_from_its_own_query():
    negatives = {"q1": ["n1", "n2"], "q3": ["n3"]}
    picks = tb.hard_negative_ids(["q1", "q2", "q3"], negatives, np.random.default_rng([13, 0, 0]))
    assert len(picks) == 2 and picks[0] in {"n1", "n2"} and picks[1] == "n3"
    again = tb.hard_negative_ids(["q1", "q2", "q3"], negatives, np.random.default_rng([13, 0, 0]))
    assert picks == again  # the batch RNG [seed, epoch, batch] makes resume exact
    assert tb.hard_negative_ids(["q1"], {}, np.random.default_rng(0)) == []


def test_hard_negative_judged_suitable_for_another_row_is_masked():
    judged = {"q1": {"p1": "E", "n1": "I"}, "q2": {"p2": "E", "n1": "S"}}
    mask = tb.positive_mask(["q1", "q2"], ["p1", "p2", "n1"], judged)
    assert mask.tolist() == [[False, False, False], [False, False, True]]


def test_build_train_data_loads_negative_texts_for_sampled_queries_only():
    rows = pd.DataFrame({"query_id": ["q1", "q1", "q2"], "query": ["a", "a", "b"],
                         "product_id": ["p1", "n1", "p2"], "esci_label": ["E", "I", "E"]})
    asked = []
    data = tb.build_train_data(rows, lambda ids: asked.append(set(ids)) or {p: p for p in ids},
                               train_cfg(positive_policy="e_only"), 13,
                               negatives={"q1": ["n1", "n9"], "q7": ["n7"]})
    assert data.negatives == {"q1": ["n1", "n9"]}
    assert asked == [{"p1", "p2", "n1", "n9"}]
    assert tb.build_train_data(rows, lambda ids: {p: p for p in ids}, train_cfg(), 13).negatives == {}


def _set(tmp: Path, **meta) -> Path:
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "negatives.jsonl").write_text(json.dumps({"query_id": "q1", "negatives": [
        {"product_id": "n1", "label": "I", "score": 1.0}]}) + "\n")
    from substituterank.retrieval.manifests import sha256_file
    base = {"file": "negatives.jsonl", "sha256": sha256_file(tmp / "negatives.jsonl"), "source": "bm25",
            "round": 1, "split_manifest_sha256": "h"}
    (tmp / "NEGATIVES.json").write_text(json.dumps({**base, **meta}))
    return tmp


def test_negative_set_hash_source_and_split_checked(tmp_path: Path):
    negs, meta = tb.load_negative_set(_set(tmp_path / "ok"), source="bm25", split_manifest_sha256="h")
    assert negs == {"q1": ["n1"]} and meta["round"] == 1
    with pytest.raises(tb.NegativeSetError, match="SHA-256"):
        tb.load_negative_set(_set(tmp_path / "bad", sha256="0" * 64), source="bm25", split_manifest_sha256="h")
    with pytest.raises(tb.NegativeSetError, match="source"):
        tb.load_negative_set(_set(tmp_path / "src"), source="dense", split_manifest_sha256="h")
    with pytest.raises(tb.NegativeSetError, match="split manifest"):
        tb.load_negative_set(_set(tmp_path / "split"), source="bm25", split_manifest_sha256="other")
    with pytest.raises(tb.NegativeSetError, match="run the miner"):
        tb.load_negative_set(tmp_path / "missing", source="bm25", split_manifest_sha256="h")
