"""E04-REQ-13 (AD-9): a teacher manifest with an unknown schema version stops the reader before any model is built."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.models import multitask_ranker as mr
from substituterank.retrieval.manifests import ManifestError

pytestmark = pytest.mark.unit


def test_unknown_manifest_schema_version_stops(tmp_path: Path, monkeypatch):
    (tmp_path / "MANIFEST.json").write_text(json.dumps({"schema_version": 99, "role": "teacher"}))
    built = []
    monkeypatch.setattr(mr.AutoModel, "from_config", lambda *a, **k: built.append(a))
    with pytest.raises(ManifestError, match="schema_version 99"):
        mr.MultiTaskRanker.load(tmp_path)
    assert built == []
