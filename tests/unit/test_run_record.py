"""E01-REQ-11 … E01-REQ-14: CT-11 run record writer."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from substituterank.common.config import config_sha256
from substituterank.common.run_record import CT11_FIELDS, REPO_ROOT, RunRecordError, git_state, write_run_record
from substituterank.data_processing import s0_profile
from tests.conftest import write_tiny_raw

pytestmark = pytest.mark.unit

TRAINING_ONLY = [
    "base_checkpoint_revision", "seconds_per_step", "curves_file", "selected_checkpoint",
    "selection_reason", "validation_metrics", "per_query_outputs", "split_manifest_sha256",
]


def _run_fixture_profile(tmp_path: Path, extra_config: dict | None = None) -> Path:
    raw = write_tiny_raw(tmp_path / "raw")
    from substituterank.data_processing.download import write_manifest

    write_manifest(raw, approved_by="fixture", source_url="fixture://esci_tiny", source_revision="fixture")
    config = tmp_path / "data.yaml"
    lines = ["seed: 13", "locale: us", f"raw_dir: {raw}"]
    for key, value in (extra_config or {}).items():
        lines.append(f"{key}: {value}")
    config.write_text("\n".join(lines) + "\n")
    s0_profile.main(["--config", str(config), "--experiments", str(tmp_path / "experiments"), "--tracker", "none"])
    (run_dir,) = (tmp_path / "experiments").iterdir()
    return run_dir


def test_writer_emits_ct11_fields(tmp_path: Path):
    run_dir = _run_fixture_profile(tmp_path)
    record = json.loads((run_dir / "run.json").read_text())
    assert set(CT11_FIELDS) <= set(record)
    assert record["schema_version"] == 1
    for key in TRAINING_ONLY:
        assert record[key] is None, key
    resolved = {"seed": 13, "locale": "us", "raw_dir": str(tmp_path / "raw")}
    assert record["config_sha256"] == config_sha256(resolved)
    assert re.fullmatch(r"\d{8}-\d{6}-data-[a-z0-9-]+-s13", record["run_id"])
    assert record["run_id"] == run_dir.name
    assert record["raw_manifest_sha256"] is not None


def _minimal_record(**overrides) -> dict:
    record = {field: None for field in CT11_FIELDS}
    record.update(
        schema_version=1, run_id="20261221-000000-data-x-s13", capability="data",
        command=["x"], git_dirty=True, config_sha256="0" * 64, seed=13,
        started_at="2026-12-21T00:00:00Z", ended_at="2026-12-21T00:00:01Z",
        wall_seconds=1.0, evidence_label="MEASURED", outcome="success",
    )
    record.update(overrides)
    return record


def test_writer_rejects_missing_seed(tmp_path: Path):
    record = _minimal_record()
    del record["seed"]
    with pytest.raises(RunRecordError, match="seed"):
        write_run_record(tmp_path / "run", record, resolved_config={}, log_lines=[])
    assert not (tmp_path / "run" / "run.json").exists()


def test_writer_handles_repo_without_commits(tmp_path: Path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    commit, dirty = git_state(tmp_path)
    assert commit is None
    assert dirty is True


def test_untracked_run_folders_do_not_dirty_the_tree(tmp_path: Path):
    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / "code.py").write_text("x = 1\n")
    git("add", "code.py")
    git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "init")
    (tmp_path / "experiments" / "run-1").mkdir(parents=True)
    (tmp_path / "experiments" / "run-1" / "run.json").write_text("{}")
    assert git_state(tmp_path)[1] is False  # a concurrent run's output folder
    (tmp_path / "benchmarks" / "traces" / "run-1").mkdir(parents=True)
    (tmp_path / "benchmarks" / "traces" / "run-1" / "trace.jsonl").write_text("{}\n")
    assert git_state(tmp_path)[1] is False  # an earlier P-F variant's CT-18 trace folder
    (tmp_path / "code.py").write_text("x = 2\n")
    assert git_state(tmp_path)[1] is True   # a code change still counts


def test_secret_never_written(tmp_path: Path, monkeypatch):
    secret = "rp_test_SECRET123"
    monkeypatch.setenv("RUNPOD_API_KEY", secret)
    run_dir = tmp_path / "run"
    record = _minimal_record(command=["train", f"--key={secret}"])
    write_run_record(run_dir, record, resolved_config={"token": secret}, log_lines=[f"using {secret}"])
    for name in ("run.json", "config.resolved.yaml", "log.txt"):
        assert secret not in (run_dir / name).read_text(), name
    profile_dir = _run_fixture_profile(tmp_path / "p")
    for name in ("run.json", "config.resolved.yaml", "log.txt"):
        assert secret not in (profile_dir / name).read_text(), name


def test_local_paths_never_written(tmp_path: Path):
    run_dir = tmp_path / "run"
    record = _minimal_record(command=[f"{REPO_ROOT}/.venv/bin/python", "-m", "x", f"{Path.home()}/data/f"])
    write_run_record(run_dir, record, resolved_config={}, log_lines=[f"wrote {REPO_ROOT}/experiments/r"])
    text = (run_dir / "run.json").read_text() + (run_dir / "log.txt").read_text()
    assert str(REPO_ROOT) not in text and str(Path.home()) not in text
    assert '".venv/bin/python"' in text and '"~/data/f"' in text and "wrote experiments/r" in text
