"""E02-REQ-04, REQ-08, REQ-28 … REQ-34, REQ-43, REQ-50, REQ-51: protocols and CT-12 outputs on the fixture."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from substituterank.evaluation import protocols as pr
from substituterank.evaluation.ranking import evaluate_ranking
from substituterank.evaluation.report import build_report
from tests import metrics_3q as fx

pytestmark = [pytest.mark.integration, pytest.mark.fixture]
approx = lambda v: pytest.approx(v, abs=5e-7)  # noqa: E731
QUERIES = ["q1", "q2", "q3"]


def _header(protocol: str = "P-A", **extra) -> dict:
    return {"protocol": protocol, "question": "fixture", "systems": ["B0"], "split": "validation",
            "split_manifest_sha256": "f" * 64, "run_ids": ["run-b0"], "seeds": [13],
            "hardware": {"cpu": "fixture"}, "n_queries": 3, "evidence_label": "IMPLEMENTED_UNVERIFIED", **extra}


def _pa_lines(run: str = "perfect") -> list[dict]:
    return pr.run_pa(pr.judged_lists(fx.judgments_frame(), QUERIES), "B0", fx.ranker(run))


def test_ranking_report_metric_set(tmp_path: Path):
    metrics = evaluate_ranking(_pa_lines(), fx.judged(), fx.config())["metrics"]
    build_report(_header(), metrics, out_path=tmp_path / "metrics.json")
    stored = json.loads((tmp_path / "metrics.json").read_text())["metrics"]
    assert {"ndcg@10", "ndcg@20", "map"} <= set(stored)
    assert stored["ndcg@20"] == stored["ndcg@10"]


def test_relevant_label_set_recorded():
    lines = _pa_lines("reversed")
    es = build_report(_header(), evaluate_ranking(lines, fx.judged(), fx.config())["metrics"])
    assert es["relevant_labels"] == ["E", "S"]
    e_only = evaluate_ranking(lines, fx.judged(), fx.config(relevant_labels=["E"]))["metrics"]
    report = build_report(_header(), e_only)
    assert report["relevant_labels"] == ["E"]
    assert report["metrics"]["mrr"] == approx(0.291667)


def test_ct12_lines_have_spine_fields(tmp_path: Path):
    path = pr.write_per_query(pr.per_query_path(tmp_path / "run-b0", "P-A", "validation"), _pa_lines())
    assert path.name == "P-A-validation.jsonl" and path.parent.name == "per_query"
    lines = pr.read_per_query(path)
    assert len(lines) == 3
    for line in lines:
        assert {"query_id", "system_id", "protocol", "ranked", "degraded"} <= set(line)
        assert (line["system_id"], line["protocol"]) == ("B0", "P-A")
        assert all({"product_id", "score", "rank"} <= set(it) for it in line["ranked"])


def test_failed_query_counted():
    replay = fx.ranker("perfect")

    def flaky(q, candidates):
        if q == "q2":
            raise pr.RetrievalUnavailable("index offline")
        return replay(q, candidates)

    lines = pr.run_pa(pr.judged_lists(fx.judgments_frame(), QUERIES), "B0", flaky)
    q2 = next(x for x in lines if x["query_id"] == "q2")
    assert q2["ranked"] == [] and q2["failed"] is True and q2["degraded"] == ["retrieval_unavailable"]
    result = evaluate_ranking(lines, fx.judged(), fx.config())
    assert result["per_query"]["q2"]["ndcg@10"] == 0.0
    assert result["metrics"]["n_queries"] == 3


def test_pa_judged_list_only():
    frame = pd.concat([fx.judgments_frame(), pd.DataFrame([
        {"query_id": "q1", "product_id": "Y", "product_locale": "us", "esci_label": "E", "small_version": 0,
         "large_version": 1, "source": "Negations"}])], ignore_index=True)
    seen: dict[str, list[str]] = {}

    def ranker(q, candidates):
        seen[q] = list(candidates)
        return [{"product_id": p, "score": 1.0} for p in [*candidates, "Z"]]  # tries to add Z

    judged = pr.judged_lists(frame, QUERIES)
    lines = pr.run_pa(judged, "B0", ranker)
    ranked = {p["product_id"] for line in lines for p in line["ranked"]}
    assert "Z" not in ranked and "Y" not in ranked
    assert seen["q1"] == ["A", "B", "C", "D"]
    assert "Y" not in judged["q1"]


def test_pb_full_catalog():
    catalog = [f"P{i:02d}" for i in range(12)]
    received: list[list[str]] = []

    def retriever(q, candidates):
        received.append(candidates)
        return [{"product_id": p, "score": 1.0 / (i + 1)} for i, p in enumerate(candidates[:3])]

    lines, header = pr.run_pb(QUERIES, catalog, "B1", retriever, index_ids=["bm25-fixture"])
    assert all(sorted(r) == sorted(catalog) and len(r) == 12 for r in received)
    assert header["index_ids"] == ["bm25-fixture"] and len(header["catalog_sha256"]) == 64
    report = build_report(_header("P-B", **header),
                          evaluate_ranking(lines, fx.judged(), fx.config())["metrics"])
    assert report["index_ids"] == ["bm25-fixture"] and report["catalog_sha256"] == header["catalog_sha256"]


def test_pc_large_version_pairs():
    pairs = pd.DataFrame({"query_id": ["c"] * 7, "product_id": list("abcdefg"), "product_locale": ["us"] * 7,
                          "esci_label": fx.GOLD + ["E"], "large_version": [1] * 6 + [0]})
    pred = dict(zip("abcdefg", fx.PRED + ["I"]))
    m = pr.run_pc(pairs, lambda rows: [pred[p] for p in rows["product_id"]])
    assert m["n_pairs"] == 6
    assert sum(map(sum, m["confusion_matrix"])) == 6
    assert m["macro_f1"] == approx(0.533333) and m["task3_macro_f1"] == approx(0.777778)


def test_pd_reads_frozen_gold_only(tmp_path: Path):
    system = json.loads((fx.PD_TINY / "system.json").read_text())
    metrics, header = pr.run_pd(fx.PD_TINY / "FREEZE.json", system, k=3)
    manifest = json.loads((fx.PD_TINY / "FREEZE.json").read_text())
    assert header["challenge_freeze_sha256"] == manifest["sha256"]
    assert metrics["violation_rate"] == approx(0.333333)
    report = build_report(_header("P-D", split="challenge", **header), metrics)
    assert report["challenge_freeze_sha256"] == manifest["sha256"]
    with pytest.raises(FileNotFoundError, match="CT-16"):
        pr.run_pd(tmp_path / "FREEZE.json", system, k=3)


def test_pe_unseen_products_only():
    lines, judged = pr.run_pe(fx.judgments_frame(), ["q1"], {"A", "D"}, "B0",
                              lambda q, c: [{"product_id": p, "score": 2.0 - i} for i, p in enumerate(c)])
    assert judged == {"q1": {"A": "E", "D": "I"}}
    assert [p["product_id"] for p in lines[0]["ranked"]] == ["A", "D"]
    assert evaluate_ranking(lines, judged, fx.config())["per_query"]["q1"]["ndcg@10"] == approx(1.0)


def test_recompute_from_per_query(tmp_path: Path):
    path = pr.write_per_query(pr.per_query_path(tmp_path, "P-A", "validation"), _pa_lines("reversed"))
    stored_path = tmp_path / "metrics.json"
    build_report(_header(), evaluate_ranking(_pa_lines("reversed"), fx.judged(), fx.config(), fx.sources())["metrics"],
                 out_path=stored_path)
    stored = json.loads(stored_path.read_text())
    recomputed = evaluate_ranking(pr.read_per_query(path), fx.judged(), fx.config(), fx.sources())["metrics"]
    again = build_report({**_header(), "created_at": stored["created_at"]}, recomputed)
    assert json.loads(json.dumps(again, sort_keys=True)) == stored


def test_source_bucket_breakdown():
    source = fx.evaluate("reversed")["metrics"]["breakdowns"]["source"]
    assert source["Negations"]["n"] == 1 and source["Negations"]["ndcg@10"] == approx(0.455940)
    assert source["Behavioral"]["n"] == 2 and source["Behavioral"]["ndcg@10"] == approx(0.596713)


def test_category_breakdown_when_present():
    lines = [{**ln, "category": c} for ln, c in zip(_pa_lines(), ["cable", "cable", "laptop"])]
    category = evaluate_ranking(lines, fx.judged(), fx.config())["metrics"]["breakdowns"]["category"]
    assert (category["cable"]["n"], category["laptop"]["n"]) == (2, 1)
    plain = evaluate_ranking(_pa_lines(), fx.judged(), fx.config())["metrics"]
    assert "breakdowns" not in plain


def test_pb_calls_pipeline_search(monkeypatch):
    """E02-REQ-78: P-B lists come only from `SearchPipeline.search` (AD-2)."""
    from substituterank.evaluation import run_baselines as rb
    from substituterank.inference.pipeline import SearchResponse, SearchResult
    from substituterank.retrieval.bm25 import BM25Index
    from substituterank.retrieval.dense import DenseIndex

    def forbidden(*_a, **_k):
        raise AssertionError("evaluation called an index directly")

    for cls, names in ((BM25Index, ("search", "scores", "score_rows")), (DenseIndex, ("search", "score_rows"))):
        for name in names:
            monkeypatch.setattr(cls, name, forbidden)

    class Stub:
        calls = 0

        def search(self, request):
            Stub.calls += 1
            return SearchResponse(request_id="r", system_id=request.system, artifacts={}, timings_ms={},
                                  results=[SearchResult(rank=1, product_id="P001", product_locale="us", score=1.0)])

    data = rb.EvalData("validation", ["1", "2", "3"], {"1": "a", "2": "b", "3": "c"}, None, "h")  # type: ignore[arg-type]
    lines = rb.run_protocol(Stub(), "B0", "P-B", data, 100, ["P001", "P002"])
    assert Stub.calls == 3 and [ln["ranked"][0]["product_id"] for ln in lines] == ["P001"] * 3
