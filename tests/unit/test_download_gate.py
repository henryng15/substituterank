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


def test_ba0_needs_download_and_compute_approval(tmp_path: Path, capsys):
    """E02-REQ-87: B-A0 stops before any network call or step without either approval."""
    from substituterank.evaluation import b_a0

    cfg = yaml.safe_load((REPO_ROOT / "configs" / "b_a0.yaml").read_text())
    cfg["models_dir"] = str(tmp_path / "models")
    path = tmp_path / "b_a0.yaml"
    cfg["compute"]["approved_by"] = "owner"
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(DownloadNotApproved, match="ms-marco-MiniLM-L-12-v2.*downloads.approved_by"):
        b_a0.train(path, tmp_path / "experiments")
    cfg["compute"]["approved_by"], cfg["downloads"]["approved_by"] = None, "owner"
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(b_a0.ComputeNotApproved, match="compute.approved_by"):
        b_a0.train(path, tmp_path / "experiments")
    assert b_a0.main(["train", "--config", str(path), "--experiments", str(tmp_path / "exp")]) == 2
    assert "compute.approved_by" in capsys.readouterr().err
    assert not (tmp_path / "models").exists() and not (tmp_path / "experiments").exists()
    assert not (tmp_path / "exp").exists()
