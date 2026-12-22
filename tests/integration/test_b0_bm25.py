"""E02-REQ-63, REQ-64: B0 BM25 index and validation tuning."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.retrieval.bm25 import BM25Index, tokenize

pytestmark = [pytest.mark.integration, pytest.mark.fixture]


def test_tokenizer_keeps_model_numbers_and_negations():
    assert tokenize("Slim Case WITHOUT ring, fits A2337; 100W usb-c") == [
        "slim", "case", "without", "ring", "fits", "a2337", "100w", "usb", "c"]


def test_index_covers_catalog(s1_workspace: Path):
    index = BM25Index.load(s1_workspace.parent / "indexes" / "b0-bm25")
    assert index.manifest["n_items"] == 7
    assert index.keys == [("us", f"P00{i}") for i in range(1, 8)]
    hits = index.search("usb-c cable 100w 2m braided", 10)
    assert hits and {index.keys[r] for r, _ in hits} <= set(index.keys)


def test_k1_b_chosen_on_validation(s1_workspace: Path):
    (run,) = (s1_workspace.parent / "experiments").glob("*-retrieval-b0-build-s13")
    record = json.loads((run / "run.json").read_text())
    values = record["validation_metrics"]
    assert len(values) == 4
    best = max(record["grid"], key=lambda g: g["ndcg@10"])
    assert values[f"k1={best['k1']},b={best['b']}"] == max(values.values())
    manifest = json.loads((s1_workspace.parent / "indexes" / "b0-bm25" / "MANIFEST.json").read_text())
    assert values[f"k1={manifest['k1']},b={manifest['b']}"] == max(values.values())
    assert "validation" in record["selection_reason"] and "ndcg@10" in record["selection_reason"]
    assert record["splits_read"] == ["validation"] and record["n_validation_queries"] == 2
    assert not (s1_workspace.parent / "frozen-openings.jsonl").exists()
