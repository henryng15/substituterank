"""E02-REQ-95 … REQ-101: the pooled audit of unjudged P-B results on `tests/fixtures/audit_tiny/`."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

from substituterank.evaluation import pooled_audit as pa
from substituterank.evaluation.gates import check_run_record
from substituterank.evaluation.protocols import judged_lists, read_per_query
from tests.conftest import REPO_ROOT

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

FIXTURE = REPO_ROOT / "tests" / "fixtures" / "audit_tiny"
VALIDATION = (FIXTURE / "validation_ids.txt").read_text().split()
QUERIES = dict(pd.read_csv(FIXTURE / "queries.csv", dtype=str).itertuples(index=False))
TEXTS = {(loc, pid): text for loc, pid, text in pd.read_csv(FIXTURE / "products.csv").itertuples(index=False)}
# 2 of B0's 8 unjudged (U01, U04) and 3 of B1's 9 unjudged (U01, U09, U10) are E or S.
LABELS = {"U01": "E", "U02": "C", "U03": "I", "U04": "S", "U05": "I", "U06": "C", "U07": "I", "U08": "I",
          "U09": "S", "U10": "e", "U11": "I", "U12": "C", "U13": "I", "U14": "I"}


def _pool(sample: list[str] = ["v00"]) -> pa.Pool:  # noqa: B006
    tops = {s: pa.top_k(read_per_query(FIXTURE / f"{s}.jsonl"), sample, 10) for s in ("B0", "B1")}
    frame = pd.read_csv(FIXTURE / "judged.csv")
    judged = {q: {("us", p) for p in j} for q, j in judged_lists(frame, sample, "large_version").items()}
    return pa.pool_unjudged(tops, judged, sample)


def _sheet(tmp_path: Path) -> tuple[Path, pa.Pool]:
    pool = _pool()
    path = tmp_path / "sheet.csv"
    pa.write_sheet(path, ["v00"], VALIDATION, pool, QUERIES, TEXTS)
    return path, pool


def _score(tmp_path: Path, sheet: Path, pool: pa.Pool) -> Path:
    """`score` command on the fixture: per-query files given, so no benchmark run is needed."""
    (tmp_path / "retrieval.yaml").write_text(yaml.safe_dump(
        {"seed": 13, "evaluation_config": str(REPO_ROOT / "configs" / "evaluation.yaml")}))
    cfg = {"seed": 13, "retrieval_config": str(tmp_path / "retrieval.yaml"), "tracker": "none",
           "audit": {"systems": ["B0", "B1"],
                     "per_query_files": {s: str(FIXTURE / f"{s}.jsonl") for s in ("B0", "B1")}}}
    (tmp_path / "audit.yaml").write_text(yaml.safe_dump(cfg))
    pool_path = pa.save_pool(tmp_path / "pool.json", pool, split_manifest_sha256="f" * 64)
    return pa.score_sheet(tmp_path / "audit.yaml", sheet, pool_path, tmp_path / "experiments")


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh))


def _label(path: Path, labels: dict[str, str]) -> Path:
    rows = _rows(path)
    for row in rows:
        row["label"] = labels[row["product_id"]]
    out = path.with_name("labelled.csv")
    with out.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=pa.SHEET_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return out


def test_sample_validation_queries_seeded():
    first, again, other = (pa.sample_queries(VALIDATION, 50, seed) for seed in (3, 3, 4))
    assert len(first) == len(set(first)) == 50 and set(first) <= set(VALIDATION)
    assert first == again and first != other
    assert len(pa.sample_queries(VALIDATION, None, 3)) == 50


def test_non_validation_query_raises(tmp_path: Path):
    sample = [*pa.sample_queries(VALIDATION, 50, 3)[:-1], "5"]
    sheet = tmp_path / "sheet.csv"
    with pytest.raises(pa.AuditError, match=r"\b5\b.*INV-3"):
        pa.write_sheet(sheet, sample, VALIDATION, _pool(sample), QUERIES, TEXTS)
    assert not sheet.exists()


def test_pool_unjudged_top10_dedup():
    pool = _pool()["v00"]
    assert len(pool) == 8 + 9 - 3 == 14
    assert not {pid for _, pid in pool} & {"J01", "J02", "J03"}
    assert not {pid for _, pid in pool} & {"U15", "U16"}  # below rank 10
    assert sorted(s for key, found in pool.items() for s in found).count("B0") == 8
    assert sum(found == ["B0", "B1"] for found in pool.values()) == 3


def test_label_sheet_columns(tmp_path: Path):
    path, _ = _sheet(tmp_path)
    rows = _rows(path)
    assert len(rows) == 14 and list(rows[0]) == pa.SHEET_COLUMNS
    for row in rows:
        assert row["query_id"] == "v00" and row["query"] == "fixture query v00" and row["label"] == ""
        assert row["product_text"] == f"[TITLE] Fixture product {row['product_id']}"


def test_label_sheet_blind(tmp_path: Path):
    path, _ = _sheet(tmp_path)
    rows = _rows(path)
    assert not [c for c in rows[0] if any(w in c.lower() for w in ("system", "rank", "score", "b0", "b1"))]
    assert not [v for row in rows for v in row.values() if v in ("B0", "B1")]
    keys = [(r["product_locale"], r["product_id"]) for r in rows]
    assert keys == sorted(keys)


def test_bad_label_fails(tmp_path: Path):
    path, pool = _sheet(tmp_path)
    labelled = _label(path, {**LABELS, "U02": "", "U07": "X"})
    with pytest.raises(pa.AuditError) as err:
        pa.read_labels(labelled, pool)
    assert "U02" in str(err.value) and "U07" in str(err.value) and "row 3" in str(err.value)
    with pytest.raises(pa.AuditError, match="U07"):
        _score(tmp_path, labelled, pool)
    assert not (tmp_path / "experiments").exists()  # no estimate written


def test_bias_estimate(tmp_path: Path):
    path, pool = _sheet(tmp_path)
    labels = pa.read_labels(_label(path, LABELS), pool)
    est = pa.estimate(pool, labels, n_resamples=200, seed=7)
    assert est["B0"]["share"] == pytest.approx(0.25, abs=1e-6)
    assert est["B1"]["share"] == pytest.approx(0.333333, abs=1e-6)
    for system in ("B0", "B1"):
        assert est[system]["n_queries"] == 1
        assert est[system]["ci95"] == pytest.approx([est[system]["share"]] * 2)
    assert (est["B0"]["n_unjudged"], est["B0"]["n_relevant"]) == (8, 2)
    assert (est["B1"]["n_unjudged"], est["B1"]["n_relevant"]) == (9, 3)
    run = _score(tmp_path, _label(path, LABELS), pool)
    stored = json.loads((run / "metrics.json").read_text())["pooled_audit"]
    assert stored["B0"]["share"] == pytest.approx(0.25) and len(stored["B1"]["sheet_sha256"]) == 64
    check_run_record(run / "run.json")
