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


def test_missing_tolerance_key_fails(s1_workspace: Path, tmp_path: Path, capsys):
    """E02-REQ-84."""
    from substituterank.evaluation import run_baselines as rb

    with pytest.raises(rb.GateError, match=r"reproducibility\.b1_tolerance"):
        rb.b1_tolerance({"n_resamples": 10})
    import yaml

    cfg = yaml.safe_load(s1_workspace.read_text())
    ev = yaml.safe_load(Path(cfg["evaluation_config"]).read_text())
    ev.pop("reproducibility", None)  # the key is set in the repo config (D-024); this case needs it absent
    (tmp_path / "evaluation.yaml").write_text(yaml.safe_dump(ev))
    cfg["evaluation_config"] = str(tmp_path / "evaluation.yaml")
    config = tmp_path / "retrieval.yaml"
    config.write_text(yaml.safe_dump(cfg))
    rc = rb.main(["gate", "--config", str(config), "--workdir", str(tmp_path / "gate"),
                  "--experiments", str(tmp_path / "exp"), "--tracker", "none"])
    assert rc != 0 and "reproducibility.b1_tolerance" in capsys.readouterr().err


def test_fixture_s1_gate_reproduces_and_proposes(s1_workspace: Path, s1_bench: Path, tmp_path: Path):
    """E02-REQ-82, REQ-83, REQ-85 on the fixture: rebuild from raw, compare, propose evidence rows."""
    import yaml

    from substituterank.evaluation import run_baselines as rb
    from tests.s1_fixture import check_proposal

    cfg = yaml.safe_load(s1_workspace.read_text())
    model = shutil.copytree(cfg["dense"]["model_dir"], tmp_path / "model")   # the gate must not write into it
    cfg["dense"]["model_dir"] = str(model)
    original_manifest = Path(model) / "MANIFEST.json"
    manifest = json.loads(original_manifest.read_text())
    original_manifest.write_text(json.dumps({**manifest, "run_id": "written-by-the-original-build"}))
    original_bytes = original_manifest.read_bytes()
    ev = yaml.safe_load(Path(cfg["evaluation_config"]).read_text())
    ev["reproducibility"] = {"b1_tolerance": 1e-6}
    (tmp_path / "evaluation.yaml").write_text(yaml.safe_dump(ev))
    cfg["evaluation_config"] = str(tmp_path / "evaluation.yaml")
    (tmp_path / "retrieval.yaml").write_text(yaml.safe_dump(cfg))
    exp = tmp_path / "experiments"
    shutil.copytree(s1_bench.parent, exp)
    assert rb.gate(tmp_path / "retrieval.yaml", tmp_path / "gate", exp) == 0
    assert original_manifest.read_bytes() == original_bytes
    (gate_run,) = exp.glob("*-eval-s1-reproducibility-gate-s13")
    check_proposal(gate_run / "evidence_proposal.json")


def test_partial_gate_does_not_shadow_the_full_gate(s1_workspace: Path, s1_bench: Path, tmp_path: Path):
    """A B0-only rerun is recorded under its own name and proposes no evidence rows."""
    from substituterank.evaluation import run_baselines as rb

    exp = tmp_path / "experiments"
    shutil.copytree(s1_bench.parent, exp)
    assert rb.gate(s1_workspace, tmp_path / "gate", exp, only=["b0"]) == 0
    assert not list(exp.glob("*-eval-s1-reproducibility-gate-s13"))
    (run,) = exp.glob("*-eval-s1-reproducibility-gate-b0-s13")
    metrics = json.loads((run / "metrics.json").read_text())
    assert metrics["only"] == ["b0"] and metrics["evidence_proposal"] is None


@pytest.mark.needs_data
@pytest.mark.slow
def test_b0_rerun_exact(tmp_path: Path, monkeypatch):
    """E02-REQ-82: preprocess, split, B0 build and evaluation rerun from data/raw match byte for byte."""
    from substituterank.evaluation import run_baselines as rb

    monkeypatch.chdir(REPO_ROOT)
    if not (REPO_ROOT / "indexes" / "b0-bm25" / "MANIFEST.json").exists():
        pytest.skip("B0 not built yet")
    assert rb.gate(Path("configs/retrieval.yaml"), tmp_path / "gate", Path("experiments"), only=["b0"]) == 0


@pytest.mark.needs_data
@pytest.mark.slow
def test_b1_rerun_within_tolerance(tmp_path: Path, monkeypatch):
    """E02-REQ-83: B1 re-encoding and evaluation within reproducibility.b1_tolerance."""
    from substituterank.evaluation import run_baselines as rb

    monkeypatch.chdir(REPO_ROOT)
    if not (REPO_ROOT / "indexes" / "b1-bge-small-flatip" / "MANIFEST.json").exists():
        pytest.skip("B1 not built yet")
    assert rb.gate(Path("configs/retrieval.yaml"), tmp_path / "gate", Path("experiments"), only=["b1"]) == 0
