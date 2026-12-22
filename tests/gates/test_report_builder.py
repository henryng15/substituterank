"""E02-REQ-06, REQ-35 … REQ-42, REQ-48, REQ-49, REQ-52: the CT-13 report and comparison builder."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.evaluation import report as rb
from substituterank.evaluation.protocols import per_query_path, write_per_query
from tests import metrics_3q as fx

pytestmark = pytest.mark.gate


def _header(protocol: str = "P-A", **extra) -> dict:
    return {"protocol": protocol, "question": "fixture", "systems": ["B0"], "split": "validation",
            "split_manifest_sha256": "f" * 64, "run_ids": ["run-b0"], "seeds": [13],
            "hardware": {"cpu": "fixture"}, "n_queries": 3, "evidence_label": "IMPLEMENTED_UNVERIFIED", **extra}


def _metrics(run: str = "perfect", **cfg) -> dict:
    return fx.evaluate(run, **cfg)["metrics"]


def _row(tmp_path: Path, system_id: str, run: str, protocol: str = "P-A", record: bool = True) -> dict:
    run_id = f"run-{system_id}"
    if record:
        (tmp_path / run_id).mkdir(parents=True, exist_ok=True)
        (tmp_path / run_id / "run.json").write_text("{}")
    path = write_per_query(per_query_path(tmp_path / run_id, protocol, "validation"), fx.lines(run, system_id))
    return {"system_id": system_id, "protocol": protocol, "run_ids": [run_id], "per_query_path": path}


def _fields(**extra) -> dict:
    return {"question": "Does B1 beat B0?", "split_manifest_sha256": "f" * 64, "revisions": {"data": "v1"},
            "command_and_config": "pytest fixture", "seeds": [13], "hardware": {"cpu": "fixture"},
            "metrics": {"ndcg@10": "per query, n 3"}, "decision": "keep", "limitations": ["fixture"], **extra}


def _values(run: str) -> dict[str, float]:
    return {q: m["ndcg@10"] for q, m in fx.evaluate(run)["per_query"].items()}


def _compare(tmp_path, a="perfect", b="reversed", n_examples=5, **fields):
    return rb.build_comparison(_row(tmp_path, a, a), _row(tmp_path, b, b), _values(a), _values(b), _fields(**fields),
                               experiments_root=tmp_path, metric="ndcg@10", n_resamples=1000, seed=7,
                               n_examples=n_examples)


def test_reject_substitute_only_ndcg(tmp_path: Path):
    metrics = {k: v for k, v in _metrics(substitute_gains={"E": 1, "S": 0.5, "C": 0.01, "I": 0}).items()
               if k != "ndcg@10"}
    out = tmp_path / "metrics.json"
    with pytest.raises(rb.ReportError, match="ndcg@10"):
        rb.build_report(_header(), metrics, out_path=out)
    assert not out.exists()


def test_common_header_complete(tmp_path: Path):
    out = tmp_path / "metrics.json"
    rb.build_report(_header(), _metrics(), out_path=out)
    stored = json.loads(out.read_text())
    assert set(rb.COMMON_HEADER) <= set(stored)
    for key in ("split_manifest_sha256", "run_ids", "seeds", "hardware", "evidence_label", "limitations"):
        assert key in stored
    with pytest.raises(rb.ReportError, match="hardware"):
        rb.build_report({k: v for k, v in _header().items() if k != "hardware"}, _metrics())


def test_missing_required_metric_fails():
    metrics = {k: v for k, v in _metrics().items() if k != "mrr"}
    with pytest.raises(rb.ReportError, match="mrr"):
        rb.build_report(_header("P-B"), metrics)


def test_lower_bound_flag():
    assert rb.build_report(_header("P-B"), _metrics())["recall_is_lower_bound"] is True
    assert rb.build_report(_header("P-E"), _metrics())["recall_is_lower_bound"] is True
    assert "recall_is_lower_bound" not in rb.build_report(_header("P-A"), _metrics())


def test_comparable_to_pa_only():
    with pytest.raises(rb.ReportError, match="comparable_to"):
        rb.build_report(_header("P-B", comparable_to="amazon-task1-baseline-0.83"), _metrics())
    ok = rb.build_report(_header("P-A", comparable_to="amazon-task1-baseline-0.83"), _metrics())
    assert ok["comparable_to"] == "amazon-task1-baseline-0.83"


def test_cross_protocol_rejected(tmp_path: Path):
    a, b = _row(tmp_path, "B0", "perfect", "P-A"), _row(tmp_path, "B1", "perfect", "P-B")
    with pytest.raises(rb.ReportError, match=r"P-A.*P-B"):
        rb.build_comparison(a, b, _values("perfect"), _values("perfect"), _fields(), experiments_root=tmp_path,
                            metric="ndcg@10", n_resamples=10, seed=7, n_examples=1)


def test_row_needs_run_record_and_per_query(tmp_path: Path):
    good = _row(tmp_path, "B0", "perfect")
    no_record = _row(tmp_path, "B1", "reversed", record=False)
    with pytest.raises(rb.ReportError, match="run-B1/run.json"):
        rb.build_comparison(good, no_record, _values("perfect"), _values("reversed"), _fields(),
                            experiments_root=tmp_path, metric="ndcg@10", n_resamples=10, seed=7, n_examples=1)
    no_file = {**_row(tmp_path, "B2", "reversed"), "per_query_path": tmp_path / "missing.jsonl"}
    with pytest.raises(rb.ReportError, match="missing.jsonl"):
        rb.check_row(no_file, tmp_path)


def test_template_fields_required(tmp_path: Path):
    with pytest.raises(rb.ReportError, match="limitations"):
        _compare(tmp_path, limitations=[])
    entry = _compare(tmp_path)
    assert len(rb.TEMPLATE_FIELDS) == 14
    for name in rb.TEMPLATE_FIELDS:
        with pytest.raises(rb.ReportError, match=name):
            rb.check_template_fields({**entry, name: None})


def test_negative_results_kept(tmp_path: Path):
    entry = _compare(tmp_path, "reversed", "perfect", decision="drop", outcome="negative")
    report = rb.build_report(_header(), _metrics(), comparisons=[entry])
    assert report["comparisons"] == [entry]
    table = rb.render_comparisons(report["comparisons"])
    assert "reversed vs perfect" in table and "| negative | drop |" in table
    labelled = rb.render_comparisons([{**entry, "label_set": "es"}])
    assert f"| {entry['protocol']} (E+S) |" in labelled


def test_multi_seed_summary():
    records = [{"validation_metrics": {"ndcg@10": v}} for v in (0.50, 0.52, 0.54)]
    values = [r["validation_metrics"]["ndcg@10"] for r in records]
    report = rb.build_report(_header(seeds=[1, 2, 3]), _metrics(), seed_values={"B3": values})
    summary = report["seed_summary"]["B3"]
    assert summary["values"] == [0.50, 0.52, 0.54]
    assert summary["mean"] == pytest.approx(0.52, abs=5e-7)
    assert summary["sd"] == pytest.approx(0.02, abs=5e-7)
    assert not any("fewer than 3" in x for x in report["limitations"])


def test_few_seeds_limitation():
    report = rb.build_report(_header(), _metrics(), seed_values={"B3": [0.5]})
    assert any("1 seed (fewer than 3)" in x for x in report["limitations"])


def test_win_loss_examples(tmp_path: Path):
    first = _compare(tmp_path, "ties", "reversed", n_examples=1)["error_examples"]
    assert [w["query_id"] for w in first["wins"]] == ["q2"] and first["losses"] == []
    assert first["wins"][0]["delta"] == pytest.approx(0.5, abs=5e-7)
    second = _compare(tmp_path, "reversed", "ties", n_examples=1)["error_examples"]
    assert [x["query_id"] for x in second["losses"]] == ["q2"] and second["wins"] == []
    assert second["losses"][0]["delta"] == pytest.approx(-0.5, abs=5e-7)


def test_pooled_audit_attached():
    """E02-REQ-102: P-B reports gain `pooled_audit` per audited system; a P-A report is unchanged."""
    est = {"B0": {"share": 0.25, "ci95": [0.1, 0.4], "n_queries": 50, "sheet_sha256": "a" * 64},
           "B1": {"share": 0.33, "ci95": [0.2, 0.5], "n_queries": 50, "sheet_sha256": "a" * 64}}
    b0 = rb.attach_pooled_audit(rb.build_report(_header("P-B"), _metrics()), est)
    assert b0["pooled_audit"] == {"B0": est["B0"]}
    assert set(b0["pooled_audit"]["B0"]) >= {"share", "ci95", "n_queries", "sheet_sha256"}
    b1 = rb.attach_pooled_audit(rb.build_report(_header("P-B", systems=["B1"]), _metrics()), est)
    assert b1["pooled_audit"] == {"B1": est["B1"]}
    pa_report = rb.build_report(_header("P-A"), _metrics())
    assert rb.attach_pooled_audit(pa_report, est) == pa_report and "pooled_audit" not in pa_report


def test_row_run_record_found_under_its_pod_job(tmp_path: Path):
    """A run trained on a pod is found under `<pod job>/pod/experiments/<run_id>` (INV-22 still holds)."""
    nested = tmp_path / "20261222-073830-compute-runpod-b2-pilot-s13" / "pod" / "experiments" / "r1"
    nested.mkdir(parents=True)
    (nested / "run.json").write_text("{}")
    per_query = tmp_path / "pq.jsonl"
    per_query.write_text("")
    rb.check_row({"system_id": "B2", "run_ids": ["r1"], "per_query_path": str(per_query)}, tmp_path)
    with pytest.raises(rb.ReportError, match="missing"):
        rb.check_row({"system_id": "B2", "run_ids": ["r2"], "per_query_path": str(per_query)}, tmp_path)
