"""E07-REQ-47, REQ-48: model and data cards state exactly what the CT-01, CT-04, CT-09 and CT-16 manifests hold."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests import report_fixture as rf

pytestmark = pytest.mark.gate


def _load(path: Path) -> dict:
    return json.loads(path.read_text())


def test_model_card_matches_manifests(tmp_path: Path):
    repo = rf.mini(tmp_path)
    rf.build(repo)
    card = (repo / "docs/cards/model-card.md").read_text()
    models = sorted((repo / "models").glob("*/MANIFEST.json"))
    assert len(models) == 3
    for path in models:
        m = _load(path)
        part = card.split(f"## {m['artifact_id']}\n", 1)[1].split("\n## ", 1)[0]
        assert f"- Role: {m['role']}" in part
        assert f"- Base checkpoint: {m['base_checkpoint']['model_id']} @ `{m['base_checkpoint']['revision']}`" in part
        assert f"- Run ID: `{m['run_id']}`" in part
        assert f"- Split manifest: `{m['split_manifest_sha256']}`" in part
        assert "- Evaluated protocols: P-A, P-E" in part
        assert "### Limitations\n\n- " in part


def test_data_card_matches_manifests(tmp_path: Path):
    repo = rf.mini(tmp_path)
    rf.build(repo)
    card = (repo / "docs/cards/data-card.md").read_text()
    raw = _load(repo / "data/raw/MANIFEST.json")
    splits = _load(repo / "data/processed/splits/MANIFEST.json")
    freeze = _load(repo / "data/challenge_sets/v1/FREEZE.json")
    assert "amazon-science/esci-data" in card and "License: Apache-2.0" in card
    assert all(f"`{f['sha256']}`" in card for f in raw["files"])
    for name, entry in splits["splits"].items():
        line = next(ln for ln in card.splitlines() if ln.startswith(f"| {name} |"))
        if "n_queries" in entry:
            assert f"| {entry['n_queries']} | {entry['n_pairs']} |" in line
    assert f"`{freeze['sha256']}`" in card
    assert "unjudged is not irrelevant" in card and "no price field" in card
