"""E07-REQ-05: `/health` reports the loaded artifact and index IDs, their schema versions and degraded modes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.inference.pipeline import STAGES
from tests.api_fixture import ARTIFACTS

pytestmark = [pytest.mark.api, pytest.mark.fixture]


def test_health_reports_artifacts_and_schema_versions(api, serving_mini: Path):
    response = api.get("/health")
    assert response.status_code == 200
    health = response.json()
    cfg = yaml.safe_load(serving_mini.read_text())
    folders = [Path(cfg["indexes_dir"], cfg[b]["index_id"]) for b in ("bm25", "dense")]
    folders += [Path(cfg["models_dir"], cfg["dense"]["artifact_id"]), *(Path(cfg["rerank"][f"{r}_dir"])
                                                                        for r in ("student", "teacher")),
                Path(cfg["rerank"]["cascade"]["calibrator_dir"])]
    manifests = [json.loads((f / "MANIFEST.json").read_text()) for f in folders]
    on_disk = {m.get("index_id") or m["artifact_id"]: m["schema_version"] for m in manifests}
    assert on_disk.keys() == ARTIFACTS and set(on_disk.values()) == {1}
    assert sorted(a["id"] for a in health["artifacts"]) == sorted(ARTIFACTS)  # each once, from its manifest
    assert all(a["schema_version"] == 1 and a["kind"] in ("model", "index") for a in health["artifacts"])
    assert health["status"] == "healthy" and health["degraded"] == [] and health["refused"] == {}
    assert health["loaded_stages"] == STAGES and health["absent_stages"] == []  # every CT-14 stage, in order
    assert health["system"] == "B8"
