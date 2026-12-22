"""E02-REQ-106, REQ-121 on the real S6 opening (gate, needs_data); each test skips until the owner has run it."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.evaluation.final_eval import TEST_SPLITS
from tests.conftest import REPO_ROOT

pytestmark = [pytest.mark.gate, pytest.mark.needs_data]

EXP = REPO_ROOT / "experiments"


def _latest(name: str) -> Path:
    runs = sorted(p.parent for p in EXP.glob(f"*-eval-{name}-*/run.json"))
    if not runs:
        pytest.skip(f"no {name} run yet (owner step in S6)")
    return runs[-1]


def test_single_opening_ledger():
    opening = _latest("final-opening")
    assert len(sorted(EXP.glob("*-eval-final-opening-*/run.json"))) == 1, "more than one opening run (INV-3)"
    record = json.loads((opening / "run.json").read_text())
    frozen = json.loads(Path(record["freeze_record"]).read_text())["config_sha256"]
    ledger = [json.loads(x) for x in (EXP / "frozen-openings.jsonl").read_text().splitlines() if x.strip()]
    tests = [x for x in ledger if x["split"] in TEST_SPLITS]
    assert sorted(x["split"] for x in tests) == sorted(TEST_SPLITS)
    assert {x["config_sha256"] for x in tests} == {frozen} == {record["config_sha256"]}
    for sid in (p.name for p in (opening / "per_query").iterdir()):
        splits = {f.stem.split("-", 2)[2] for f in (opening / "per_query" / sid).glob("*.jsonl")}
        assert set(TEST_SPLITS) <= splits, sid


def test_final_evidence_rows():
    tables = _latest("final-tables")
    data = json.loads((tables / "metrics.json").read_text())
    rows = json.loads((tables / "evidence_proposal.json").read_text())["rows"]
    assert data["linked"] == data["reported"] == len(rows) > 0
    for r in rows:
        rec = json.loads(next(EXP.glob(f"**/{r['run_id']}/run.json")).read_text())
        assert r["current_label"] == rec["evidence_label"] and r["status"].startswith("proposed")
