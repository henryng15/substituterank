"""E03 story 3.2 wiring in the B2 trainer: upload hash check before step 1 (E03-REQ-34),
ladder gate for the full rung (E03-REQ-36), and the smoke rung without full-catalog selection (§8.1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.compute.guard import GuardError
from substituterank.retrieval import train_biencoder as tb
from tests.b2_fixture import make_b2_workspace

pytestmark = pytest.mark.smoke


def _with(cfg_path: Path, **selection) -> Path:
    cfg = yaml.safe_load(cfg_path.read_text())
    cfg["selection"].update(selection)
    cfg_path.write_text(yaml.safe_dump(cfg))
    return cfg_path


def test_smoke_rung_skips_selection_and_records_step_time(tmp_path: Path):
    cfg = _with(make_b2_workspace(tmp_path / "ws"), checkpoints="none")
    run_dir = tb.run(cfg, tmp_path / "exp")
    rec = json.loads((run_dir / "run.json").read_text())
    assert rec["outcome"] == "success" and rec["selected_checkpoint"] is None
    assert rec["seconds_per_step"] > 0 and rec["splits_read"] == ["train"]
    assert not (tmp_path / "ws" / "indexes" / "b2-bge-small-ft-flatip").exists()


def test_upload_hash_mismatch_stops_before_step_1(tmp_path: Path, monkeypatch):
    cfg = _with(make_b2_workspace(tmp_path / "ws"), checkpoints="none")
    manifest = tmp_path / "upload.json"
    manifest.write_text(json.dumps({"files": [{"name": cfg.name, "sha256": "0" * 64}]}))
    monkeypatch.chdir(cfg.parent)
    monkeypatch.setenv("SR_UPLOAD_MANIFEST", str(manifest))
    with pytest.raises(GuardError, match=cfg.name):
        tb.run(cfg, tmp_path / "exp")
    run_dirs = list((tmp_path / "exp").iterdir())
    assert len(run_dirs) == 1 and not (run_dirs[0] / "checkpoints").exists()


def test_full_rung_refused_without_pilot(tmp_path: Path):
    cfg = make_b2_workspace(tmp_path / "ws")
    with pytest.raises(GuardError, match="pilot_run_id"):
        tb.run(cfg, tmp_path / "exp", rung="full")
