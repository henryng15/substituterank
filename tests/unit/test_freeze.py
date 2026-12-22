"""E06-REQ-69: the frozen cascade config holds artifact IDs, threshold, temperature and rerank K, and its stored
SHA-256 recomputes; the S6 replay (E06-REQ-70) loads it unchanged and refuses an edited copy."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.evaluation import cascade_report as cr
from substituterank.inference.latency import PFRefused, frozen_sha256, variants
from tests.cascade_fixture import SWEEP_STUDENT, StubStudent, chain_config, pf_report

pytestmark = [pytest.mark.unit, pytest.mark.fixture]


def test_frozen_cascade_config_hash(tmp_path: Path):
    cfg_path, exp = chain_config(tmp_path), tmp_path / "experiments"
    sweep = cr.sweep(cfg_path, exp, student=StubStudent(SWEEP_STUDENT))
    select = cr.select(cfg_path, pf_report(sweep, exp), exp)
    with pytest.raises(cr.CascadeRefused, match="approval"):
        cr.freeze(cfg_path, select, exp, approved_by=None)      # a person confirms the verdict
    record = cr.freeze(cfg_path, select, exp, approved_by="owner")
    out = Path(yaml.safe_load(cfg_path.read_text())["freeze"]["output"])
    doc = yaml.safe_load(out.read_text())
    chosen = json.loads((select / "metrics.json").read_text())["pareto"]["chosen"]
    f = doc["frozen"]
    assert f["label"] == chosen and f["system"] == "B8" and f["rerank_k"] == doc["rerank"]["rerank_k"] == 10
    assert f["threshold"] == doc["rerank"]["cascade"]["threshold"] and f["temperature"] == 1.0
    ids = f["artifact_ids"]
    assert ids["student"] == "student-stub" and ids["calibrator"] == "calibrator-student-stub"
    assert {"teacher", "bm25_index", "dense_index", "dense_model"} <= set(ids)
    stored = json.loads((record / "metrics.json").read_text())["config_sha256"]
    assert frozen_sha256(doc) == doc["config_sha256"] == stored
    with pytest.raises(cr.CascadeRefused, match="never overwritten"):
        cr.freeze(cfg_path, select, exp, approved_by="owner")
    pf = {"replay": {"system": "B4", "rerank_k": 20, "top_k": 10}, "experiments": {"final": {"frozen": str(out)}}}
    final = variants(pf, "final")["final"]
    assert final["frozen_sha256"] == doc["config_sha256"] and final["replay"]["system"] == "B8"
    assert final["quality"]["ndcg@10"] == f"points.{chosen}.ndcg@10"
    out.write_text(out.read_text().replace("rerank_k: 10", "rerank_k: 20", 1))   # edited after the freeze
    with pytest.raises(PFRefused, match="config_sha256"):
        variants(pf, "final")
