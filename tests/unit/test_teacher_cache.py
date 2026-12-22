"""E06-REQ-23, REQ-24: the distillation trainer refuses a mismatched cache; an unknown schema stops the reader."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from substituterank.retrieval.manifests import ManifestError
from substituterank.training import distill, teacher_cache
from tests.distill_fixture import distill_config, set_keys

pytestmark = [pytest.mark.unit, pytest.mark.fixture]


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("cache")
    cfg = distill_config(root)
    teacher_cache.run(cfg, root / "exp")
    manifest = json.loads((root / "cache" / "MANIFEST.json").read_text())
    return set_keys(cfg, cache__sha256=manifest["sha256"])


@pytest.mark.parametrize("field, change", [
    ("sha256", {"cache__sha256": "0" * 64}),
    ("teacher_artifact_id", {"teacher__artifact_id": "t-other"}),
    ("serialization_version", {"serialization__fields": ["title", "brand"]}),
])
def test_trainer_refuses_mismatched_cache(built: Path, tmp_path: Path, monkeypatch, field: str, change: dict):
    cfg = set_keys(Path(shutil.copy(built, tmp_path / "distill.yaml")), **change)
    steps: list = []
    monkeypatch.setattr(distill, "distill_step", lambda *a, **k: steps.append(1) or 0.0)
    with pytest.raises(distill.CacheMismatch, match=field) as err:
        distill.train(cfg, tmp_path / "exp")
    assert err.value.field == field and steps == []
    (run_dir,) = list((tmp_path / "exp").iterdir())
    assert not (run_dir / "candidates").exists()
    assert json.loads((run_dir / "run.json").read_text())["outcome"] == "failed"


def test_unknown_schema_version_raises(built: Path, tmp_path: Path):
    cache_dir = Path(yaml.safe_load(built.read_text())["cache"]["dir"])
    copy = Path(shutil.copytree(cache_dir, tmp_path / "cache"))
    header = json.loads((copy / "MANIFEST.json").read_text())
    (copy / "MANIFEST.json").write_text(json.dumps({**header, "schema_version": "v99"}))
    with pytest.raises(ManifestError, match="v99"):
        teacher_cache.read_cache(copy)
