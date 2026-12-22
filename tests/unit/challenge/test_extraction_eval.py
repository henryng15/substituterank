"""E05-REQ-50 (OKR-6): span F1 per attribute, query side and product side apart (stub extractors)."""

from __future__ import annotations

import pytest
import yaml

from substituterank.constraints.extraction_eval import evaluate, gold_spans, sample
from tests.s1_fixture import make_workspace

pytestmark = [pytest.mark.unit, pytest.mark.fixture]

QUERY = "usb-c cable at least 100w and 2m"
PRODUCT = "100w usb-c cable"
HELDOUT = [  # gold: power_w twice (one per side), length_m once
    {"side": "query", "id": "q1", "text": QUERY, "annotated": True,
     "spans": [{"attribute": "power_w", "span_text": "at least 100w"}, {"attribute": "length_m", "span_text": "2m"}]},
    {"side": "product", "id": "K-100", "field": "title", "text": PRODUCT, "annotated": True,
     "spans": [{"attribute": "power_w", "span_text": "100w"}]},
]


def stub_query(text: str) -> set:
    start = text.index("at least")
    return {("power_w", start, start + len("at least 100w")), ("length_m", 0, 2)}  # length_m offsets are wrong


def stub_product(text: str) -> set:
    return {("power_w", 0, 4)}


def test_span_f1_per_attribute():
    f1 = evaluate(HELDOUT, {"query": stub_query, "product": stub_product})
    assert set(f1) == {"query", "product"}
    assert f1["query"]["power_w"]["f1"] == 1.0 and f1["product"]["power_w"]["f1"] == 1.0
    assert f1["query"]["length_m"]["f1"] == 0.0 and f1["query"]["length_m"]["n_gold"] == 1
    assert "length_m" not in f1["product"]


def test_gold_span_must_be_in_text():
    assert gold_spans(HELDOUT[1]) == {("power_w", 0, 4)}
    with pytest.raises(ValueError, match="not in its text"):
        gold_spans({**HELDOUT[1], "spans": [{"attribute": "power_w", "span_text": "65w"}]})


def test_sample_writes_blank_normalized_lines(tmp_path):
    """The blank sheet: validation queries (3, 4) and one judged US title each; no label, no span."""
    cfg = yaml.safe_load(make_workspace(tmp_path, build=False).read_text())
    lines = sample(cfg, 2, 13)
    assert [ln["side"] for ln in lines] == ["query", "product"] * 2
    assert {ln["id"] for ln in lines if ln["side"] == "query"} == {"q3", "q4"}
    assert all(ln["spans"] == [] and "annotated" not in ln and "esci_label" not in ln for ln in lines)
