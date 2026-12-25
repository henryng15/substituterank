"""E02-REQ-108 … REQ-121 (OKR-1, 3, 4, 7, 11; INV-2, INV-22, INV-24): the final tables built from a hand-made
opening run and its validation inputs (`tables_workspace` in tests/final_fixture.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.evaluation import final_tables as ft
from substituterank.evaluation.report import ReportError
from tests.final_fixture import PA, tables_workspace

pytestmark = [pytest.mark.gate, pytest.mark.fixture]


@pytest.fixture(scope="module")
def tw(tmp_path_factory: pytest.TempPathFactory) -> dict:
    return tables_workspace(tmp_path_factory.mktemp("final_tables"))


@pytest.fixture(scope="module")
def built(tw: dict) -> tuple[Path, dict]:
    run = ft.tables(tw["config"], tw["opening"], tw["experiments"])
    return run, json.loads((run / "metrics.json").read_text())


def _rows(rows: list[dict], **match) -> list[dict]:
    return [r for r in rows if all(r.get(k) == v for k, v in match.items())]


def test_b0_b8_table_per_protocol(tw):
    reports = tw["reports"]
    assert {"P-A", "P-B", "P-E"} <= set(reports)
    for key in ("P-A", "P-B", "P-E"):
        rep = reports[key]
        for sid in [s for s in rep["systems"] if s not in ("B0", "B1")]:
            against = {c["system_b"] for c in rep["comparisons"] if c["system_a"] == sid and c["metric"] == "ndcg@10"}
            assert {"B0", "B1"} <= against, (key, sid)
            for c in rep["comparisons"]:
                assert c["ci95_low"] <= c["delta"] <= c["ci95_high"] and c["paired_ci"]["paired"]
    c = next(c for c in reports["P-A"]["comparisons"] if c["systems"] == ["B8", "B0"] and c["metric"] == "ndcg@10")
    by_hand = sum(PA["B8"][q] - PA["B0"][q] for q in ("5", "6")) / 2
    assert c["delta"] == pytest.approx(by_hand) == pytest.approx(0.375)
    assert c["decision"] == ft.DECISION   # test numbers choose nothing (INV-2)


def test_pe_beside_official(built):
    rows = built[1]["system_table"]
    for sid in ("B0", "B1", "B4", "B8"):
        i = next(i for i, r in enumerate(rows) if r["system_id"] == sid)
        assert [(r["protocol"], r["split"]) for r in rows[i:i + 3]] == [
            ("P-A", "test_official"), ("P-B", "test_official"), ("P-E", "test_unseen_product")]


def test_pc_table_with_amazon_references(built):
    rows = built[1]["pc_table"]
    assert [r["row"] for r in rows[:2]] == ["B4", "B8"]
    for r in rows[:2]:
        assert set(ft.PC_COLUMNS) <= set(r)
    t2, t3 = rows[2], rows[3]
    assert (t2["macro_f1"], t2["micro_f1"], t3["task3_macro_f1"], t3["task3_micro_f1"]) == (0.23, 0.62, 0.44, 0.76)
    assert t2["note"] == t3["note"] == "Amazon reference, not comparable split"
    # B4 by hand: predicted E, I, E, E for gold E, I, E, C → micro 3/4.
    assert rows[0]["micro_f1"] == pytest.approx(0.75)


def test_ba0_beside_083(tw, built, tmp_path):
    row = built[1]["b_a0"]
    assert row["comparable_to"] == "amazon-task1-baseline-0.83" == tw["reports"]["P-A/B-A0"]["comparable_to"]
    assert row["ndcg@10"] == pytest.approx(0.81)
    deferred = tables_workspace(tmp_path, ba0_deferred=True)
    data = json.loads((ft.tables(deferred["config"], deferred["opening"], deferred["experiments"]) / "metrics.json")
                      .read_text())
    assert data["b_a0"]["evidence_label"] == "DEFERRED" and data["b_a0"]["ndcg@10"] is None
    assert "no GPU budget" in data["b_a0"]["reason"] and "P-A/B-A0" not in deferred["reports"]


def test_ba0_tolerance_or_pending(built, tmp_path):
    row = built[1]["b_a0"]
    assert row["delta"] == pytest.approx(-0.02) and row["tolerance"] == "0.0300" and row["within_tolerance"]
    assert "delta -0.0200, tolerance 0.0300" in row["text"]
    unset = tables_workspace(tmp_path, tolerance=None)
    data = json.loads((ft.tables(unset["config"], unset["opening"], unset["experiments"]) / "metrics.json").read_text())
    assert data["b_a0"]["tolerance"] == "pending OQ-4" and data["b_a0"]["within_tolerance"] is None


def test_suitable_table(built):
    rows = {r["system_id"]: r for r in built[1]["suitable_table"]}
    assert rows["B8"]["suitable@10"] == pytest.approx(0.15)
    assert rows["B8"]["substitute_precision@10"] == pytest.approx(0.15)
    assert rows["B8"]["substitute_recall@10"] == pytest.approx(0.75)
    assert rows["B0"]["suitable@10"] is None and rows["B0"]["null_reason"] == "missing_constraint_states"


def test_ablation_steps_listed(built):
    assert [r["step"] for r in built[1]["ablation"]] == [step for step, _ in ft.ABLATION]
    assert {"B0→B1", "B7→B8", "A/B/C", "single vs multi-task", "title-only vs full text"} <= {
        r["step"] for r in built[1]["ablation"]}


def test_ablation_rows_cite_reports_and_split(tw, built):
    for r in built[1]["ablation"]:
        path, key = r["report"].split("#")
        assert Path(path).is_file() and key and r["run_id"] and r["split"] in ("validation", "test_official")
    first = built[1]["ablation"][0]
    assert (first["run_id"], first["split"]) == (tw["opening"].name, "test_official")
    assert {r["split"] for r in built[1]["ablation"][1:]} == {"validation"}


def test_sensitivity_validation_only(built, tmp_path):
    rows = built[1]["sensitivity"]
    assert [r["parameter"] for r in rows] == [label for _, label, _ in ft.SENSITIVITY]
    for r in rows:
        assert r.get("status") == "missing" or (r["split"] == "validation" and r["values"])
    bad = tables_workspace(tmp_path, lambda1_split="test_official")
    with pytest.raises(ReportError, match=rf"sensitivity λ₁: run {bad['sensitivity']['lambda1']} read"):
        ft.tables(bad["config"], bad["opening"], bad["experiments"])


def test_missing_study_named(built):
    row = _rows(built[1]["sensitivity"], parameter="RRF k")[0]
    assert row["status"] == "missing" and row["text"] == "missing — epic-neural-retrieval-hard-negatives"


def test_calibration_on_test(tw, built):
    rows = {r["role"]: r for r in built[1]["calibration"]}
    assert rows["teacher"]["system_id"] == "B4" and rows["student"]["system_id"] == "B8"
    for r in rows.values():
        assert len(r["bins"]) == 10 and sum(b["n"] for b in r["bins"]) == 4 and 0 <= r["ece"] <= 1
    assert rows["student"]["temperature"] == 2.0
    assert rows["student"]["temperature_run"] == yaml.safe_load(tw["config"].read_text())["calibration"]["temperature_run"]


def test_final_source_buckets(built):
    rows = built[1]["source_buckets"]
    assert {r["system_id"] for r in rows} == {"B0", "B1", "B8"}
    b8 = {r["source_bucket"]: r for r in rows if r["system_id"] == "B8"}
    assert (b8["negations"]["n"], b8["negations"]["ndcg@10"]) == (1, pytest.approx(0.90))
    assert (b8["behavioral"]["n"], b8["behavioral"]["ndcg@10"]) == (1, pytest.approx(0.75))


def test_every_number_linked(tw, capsys):
    pq = tw["opening"] / "per_query" / "B4" / "P-A-test_official.jsonl"
    saved = pq.read_bytes()
    pq.unlink()
    try:
        with pytest.raises(ReportError, match=rf"final-b4-p-a-test-official/ndcg@10 = .*missing {pq}"):
            ft.tables(tw["config"], tw["opening"], tw["experiments"])
    finally:
        pq.write_bytes(saved)
    capsys.readouterr()
    run = ft.tables(tw["config"], tw["opening"], tw["experiments"])
    data = json.loads((run / "metrics.json").read_text())
    assert f"Linked numbers: {data['linked']} of {data['reported']}" in capsys.readouterr().out
    assert data["linked"] == data["reported"] > 0


def test_final_evidence_proposed(tw, built):
    run, data = built
    before = {p: json.loads(p.read_text())["evidence_label"] for p in tw["experiments"].glob("*/run.json")}
    rows = json.loads((run / "evidence_proposal.json").read_text())["rows"]
    markdown = (run / "final-tables.md").read_text()
    assert len(rows) == data["linked"]
    for r in rows:
        for field in ("number", "value", "protocol", "split", "run_id", "command", "config", "seed",
                      "split_manifest_sha256", "hardware", "raw_log_path", "date", "report_row", "current_label"):
            assert field in r, field
        assert r["status"] == "proposed: awaiting owner approval" and r["report_row"].startswith("final-tables.md#")
        assert f'<a id="{r["report_row"].split("#", 1)[1]}"></a>' in markdown
        assert r["raw_log_paths"] and r["raw_log_paths"][0] == r["raw_log_path"]
        if "/delta" in r["number"]:
            assert len(r["raw_log_paths"]) >= 2
    after = {p: json.loads(p.read_text())["evidence_label"] for p in before}
    assert after == before   # no evidence label moves (INV-24)
