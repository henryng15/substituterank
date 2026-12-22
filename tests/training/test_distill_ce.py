"""E06-REQ-28 (B7): the cross-encoder student starts from the pinned MiniLM-L-12 and writes a `student_ce`
CT-09 manifest; with the teacher's per-query file set, the run records retention (REQ-37)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.models.multitask_ranker import LABEL_ORDER
from substituterank.retrieval.manifests import read_manifest, sha256_file
from substituterank.training import distill
from tests.conftest import REPO_ROOT
from tests.distill_fixture import TEACHER_ID, set_keys
from tests.training.test_distill_selection import cached_config

pytestmark = [pytest.mark.smoke, pytest.mark.fixture]

PIN = yaml.safe_load((REPO_ROOT / "configs" / "b_a0.yaml").read_text())["model"]


def test_student_ce_manifest(tmp_path: Path):
    cfg = set_keys(cached_config(tmp_path), distill__objectives=["mse"])
    shipped = yaml.safe_load((REPO_ROOT / "configs" / "distill.yaml").read_text())["model"]
    assert (shipped["model_id"], shipped["revision"]) == (PIN["model_id"], PIN["revision"])  # the B-A0 pin
    run_dir = distill.train(cfg, tmp_path / "exp")
    rec = json.loads((run_dir / "run.json").read_text())
    assert rec["base_checkpoint"] == {"model_id": PIN["model_id"], "revision": PIN["revision"]}
    assert rec["base_checkpoint_revision"] == PIN["revision"]
    art = Path(rec["model_dir"])
    m = read_manifest(art)
    assert m["role"] == "student_ce" and m["artifact_id"] == "student_ce-b7-minilm-l12-esci"
    assert m["base_checkpoint"] == {"model_id": PIN["model_id"], "revision": PIN["revision"]}
    assert m["label_order"] == LABEL_ORDER and m["heads"] == ["esci"] and m["objective"] == "mse"
    assert m["teacher_artifact_id"] == TEACHER_ID and m["precision"] == "fp32" and m["backend"] == "pytorch"
    cache = json.loads((tmp_path / "cache" / "MANIFEST.json").read_text())
    assert m["teacher_cache_sha256"] == cache["sha256"] and m["run_id"] == rec["run_id"]
    assert all(sha256_file(art / f["name"]) == f["sha256"] for f in m["files"])
    assert rec["retention"] == {"status": "teacher_per_query_missing"}

    # the same run's per-query file stands in for the teacher's: retention 1.0, verdict against 0.95
    again = distill.train(set_keys(cfg, teacher__per_query_validation=rec["per_query_outputs"]), tmp_path / "exp2")
    retention = json.loads((again / "run.json").read_text())["retention"]
    assert retention["ratio"] == pytest.approx(1.0) and retention["verdict"] == "met"
    assert retention["ci95_low"] <= 1.0 <= retention["ci95_high"] and retention["protocol"] == "P-A"
