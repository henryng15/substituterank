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


# --- story 4: rules vs neural on one held-out file (E05-REQ-76 … REQ-78) -------------------------------------------

from substituterank.constraints import extraction_eval as ee  # noqa: E402
from substituterank.evaluation.report import ReportError  # noqa: E402

SHA = "a" * 64


def _results(neural_query: float, neural_product: float, sha: str = SHA) -> dict:
    """Stub scores (fixture values): rules 0.5 on both sides."""
    def one(q: float, p: float, h: str) -> dict:
        part = {"micro_f1": {"query": q, "product": p}}
        return {"heldout_sha256": h, "validation": part, "heldout": {**part, "span_f1": {}}}
    return {"rules": one(0.5, 0.5, SHA), "neural": one(neural_query, neural_product, sha)}


def test_both_extractors_same_held_out_set():
    lines = HELDOUT
    neural = {"query": lambda t: stub_query(t) | {("length_m", t.index("2m"), t.index("2m") + 2)},
              "product": stub_product}
    results = {"rules": ee.score(lines, {"query": stub_query, "product": stub_product}, SHA, 0.0),
               "neural": ee.score(lines, neural, SHA, 0.0)}   # fraction 0: every line is held out
    report = ee.build_comparison(results, reason="product side ties: same stub")
    assert report["heldout_sha256"] == SHA and report["neural_beats_rules"] == {"query": True, "product": False}
    f1 = {n: r["heldout"]["span_f1"]["query"] for n, r in report["extractors"].items()}
    assert f1["rules"]["length_m"]["f1"] == 0.0 and f1["neural"]["length_m"]["recall"] == 1.0
    assert f1["rules"]["power_w"]["f1"] == f1["neural"]["power_w"]["f1"] == 1.0
    results["neural"]["heldout_sha256"] = "b" * 64
    with pytest.raises(ReportError, match="different held-out sets"):
        ee.build_comparison(results, reason="x")


def test_heldout_portions_are_stable():
    ids = [f"q{i}" for i in range(200)]
    first = [ee.portion(i, 0.5) for i in ids]
    assert first == [ee.portion(i, 0.5) for i in ids] and 60 < first.count("validation") < 140


def test_reason_required_when_neural_not_better():
    with pytest.raises(ReportError, match="E05-REQ-78"):
        ee.build_comparison(_results(0.5, 0.6))   # query side: not above the rules
    report = ee.build_comparison(_results(0.5, 0.6), reason="weak labels from the rules cap the tagger")
    assert report["reason"] == "weak labels from the rules cap the tagger"
    assert report["neural_beats_rules"] == {"query": False, "product": True}
    assert report["selected"] == {"query": "rules", "product": "neural"}
    assert ee.build_comparison(_results(0.7, 0.6))["reason"] is None


def test_wdc_pave_section(tmp_path):
    rows = [{"id": "o1", "text": "anker 65w usb-c charger 2m", "attribute": "power_w", "value": "65W",
             "normalized": {"value": 65.0, "unit": "W"}},
            {"id": "o1", "text": "anker 65w usb-c charger 2m", "attribute": "length_m", "value": "6.6 ft",
             "normalized": {"value": 2.01168, "unit": "m"}}]
    path = tmp_path / "wdc.jsonl"
    path.write_text("".join(__import__("json").dumps(r) + "\n" for r in rows))
    section = ee.wdc_pave({"enabled": True, "path": str(path)}, {"rules": ee.extract_product_rules})
    assert section["status"] == "run" and section["n_pairs"] == 2
    assert section["extraction"]["rules"]["power_w"]["f1"] == 1.0
    assert section["extraction"]["rules"]["length_m"]["recall"] == 0.0   # the offer text says 2m, the gold 6.6 ft
    assert section["normalization"] == {"power_w": {"n": 1, "n_correct": 1, "accuracy": 1.0},
                                        "length_m": {"n": 1, "n_correct": 1, "accuracy": 1.0}}
    off = ee.wdc_pave({"enabled": False, "path": str(path)}, {"rules": ee.extract_product_rules})
    assert off["status"] == "not_run" and "not approved" in off["reason"]
