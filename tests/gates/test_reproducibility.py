"""E01-REQ-71, E01-REQ-72: a clean rebuild from raw files reproduces both hashes."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from substituterank.data_processing import preprocess, reproduce, split
from substituterank.data_processing.download import write_manifest
from tests.conftest import REPO_ROOT, write_tiny_raw

pytestmark = pytest.mark.gate


def _fixture_config(tmp_path: Path) -> Path:
    raw = write_tiny_raw(tmp_path / "raw")
    write_manifest(raw, approved_by="fixture", source_url="fixture://esci_tiny", source_revision="fixture")
    config = tmp_path / "data.yaml"
    config.write_text(f"seed: 13\nlocale: us\nconflict_rule: majority\nraw_dir: {raw}\n"
                      f"processed_dir: {tmp_path / 'processed'}\n")
    return config


def _hashes(processed: Path) -> dict:
    manifest = json.loads((processed / "splits" / "MANIFEST.json").read_text())
    return {"catalog": json.loads((processed / "data_quality.json").read_text())["catalog_sha256"],
            "split": manifest["split_manifest_sha256"],
            "ids": {n: e.get("query_ids_sha256") for n, e in manifest["splits"].items()}}


def test_fixture_rebuild_reproduces_hashes(tmp_path: Path):
    config = _fixture_config(tmp_path)
    runs = []
    for _ in range(2):
        shutil.rmtree(tmp_path / "processed", ignore_errors=True)
        assert preprocess.main(["--config", str(config), "--experiments", str(tmp_path / "exp"), "--tracker", "none"]) == 0
        assert split.main(["--config", str(config), "--experiments", str(tmp_path / "exp"), "--tracker", "none"]) == 0
        runs.append(_hashes(tmp_path / "processed"))
    assert runs[0] == runs[1]
    assert reproduce.main(["--config", str(config), "--workdir", str(tmp_path / "rebuild"),
                           "--experiments", str(tmp_path / "gate")]) == 0
    (gate_dir,) = (tmp_path / "gate").iterdir()
    assert json.loads((gate_dir / "run.json").read_text())["evidence_label"] != "MEASURED"


@pytest.mark.needs_data
@pytest.mark.slow
def test_real_rebuild_reproduces_hashes(tmp_path: Path):
    if not (REPO_ROOT / "data" / "processed" / "splits" / "MANIFEST.json").exists():
        pytest.skip("build real processed tables and splits first")
    config = REPO_ROOT / "configs" / "data.yaml"
    assert reproduce.main(["--config", str(config), "--workdir", str(tmp_path / "rebuild"),
                           "--experiments", str(tmp_path / "gate")]) == 0
    (gate_dir,) = (tmp_path / "gate").iterdir()
    record = json.loads((gate_dir / "run.json").read_text())
    assert record["hashes_match"] is True
    assert record["evidence_label"] == "MEASURED"
    assert record["hardware"] and record["stored"] == record["rebuilt"]
