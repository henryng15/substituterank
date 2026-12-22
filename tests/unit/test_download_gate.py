"""E02-REQ-66: no BGE download without owner approval (INV-24); sockets are blocked by pytest-socket."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from substituterank.evaluation import run_baselines as rb
from substituterank.retrieval.dense import DownloadNotApproved
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.unit


def test_bge_download_needs_approval(tmp_path: Path, capsys):
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "retrieval.yaml").read_text())
    cfg["models_dir"] = str(tmp_path / "models")
    path = tmp_path / "retrieval.yaml"
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(DownloadNotApproved, match="BAAI/bge-small-en-v1.5.*downloads.approved_by"):
        rb.build_b1(path, tmp_path / "experiments")
    assert rb.main(["build-b1", "--config", str(path), "--experiments", str(tmp_path / "exp")]) == 2
    assert "downloads.approved_by" in capsys.readouterr().err
    assert not (tmp_path / "models").exists() and not (tmp_path / "experiments").exists()
