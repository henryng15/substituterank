"""E07-REQ-05: `/health` reports the loaded artifact and index IDs, their schema versions and degraded modes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

pytestmark = [pytest.mark.api, pytest.mark.fixture]


def test_health_reports_artifacts_and_schema_versions(api, s1_workspace: Path):
    response = api.get("/health")
    assert response.status_code == 200
    health = response.json()
    cfg = yaml.safe_load(s1_workspace.read_text())
    indexes = Path(cfg["indexes_dir"])
    on_disk = [json.loads((indexes / cfg[b]["index_id"] / "MANIFEST.json").read_text()) for b in ("bm25", "dense")]
    expected = {m["index_id"] for m in on_disk} | {on_disk[1]["model_artifact_id"]}
    assert {a["id"] for a in health["artifacts"]} == expected
    assert all(a["schema_version"] == 1 and a["kind"] in ("model", "index") for a in health["artifacts"])
    assert health["status"] == "healthy" and health["degraded"] == [] and health["refused"] == {}
    assert {"retrieve_bm25", "retrieve_dense"} <= set(health["loaded_stages"])
    assert "verify" in health["absent_stages"]  # stages not built yet are reported, not faked (CT-14)
    assert health["system"] == "RRF"
