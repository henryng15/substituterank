"""CT-11 run records (E01-REQ-11 … E01-REQ-16).

Each command writes `experiments/<run_id>/` with `run.json`, `config.resolved.yaml`,
`log.txt` and `metrics.json`. `run.json` is the source of truth; a tracker only mirrors it.
"""

from __future__ import annotations

import json
import os
import platform
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

import yaml

from substituterank.common.config import config_sha256
from substituterank.common.tracking import TrackingAdapter

SCHEMA_VERSION = 1

CT11_FIELDS = [
    "schema_version", "run_id", "capability", "command", "git_commit", "git_dirty",
    "config_file", "config_sha256", "seed", "split_manifest_sha256", "raw_manifest_sha256",
    "base_checkpoint_revision", "hardware", "library_versions", "started_at", "ended_at",
    "wall_seconds", "seconds_per_step", "curves_file", "selected_checkpoint", "selection_reason",
    "validation_metrics", "per_query_outputs", "evidence_label", "outcome",
]
NON_NULL_FIELDS = ["schema_version", "run_id", "capability", "command", "git_dirty",
                   "config_sha256", "seed", "started_at", "outcome"]
SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD)", re.I)
REPO_ROOT = Path(__file__).resolve().parents[3]
LIBRARIES = ["numpy", "pandas", "pyarrow", "pyyaml", "torch", "transformers", "faiss-cpu", "mlflow"]


class RunRecordError(ValueError):
    """A run record is missing a required CT-11 field."""


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_run_id(capability: str, name: str, seed: int, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    slug = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")
    return f"{now:%Y%m%d-%H%M%S}-{capability}-{slug}-s{seed}"


def _reserve_run_id(root: Path, capability: str, name: str, seed: int) -> str:
    """Create the run folder at start. A taken ID waits for the next second, so the ID format stays."""
    root.mkdir(parents=True, exist_ok=True)
    while True:
        run_id = make_run_id(capability, name, seed)
        try:
            (root / run_id).mkdir()
            return run_id
        except FileExistsError:
            time.sleep(0.1)


def git_state(repo: Path) -> tuple[str | None, bool]:
    """(commit SHA or None, dirty). A repository without commits is dirty by definition."""
    head = subprocess.run(["git", "rev-parse", "--verify", "-q", "HEAD"], cwd=repo,
                          capture_output=True, text=True, check=False)
    if head.returncode != 0:
        return None, True
    # Run folders under experiments/ and CT-18 trace folders under benchmarks/traces/ are outputs of earlier or
    # concurrent runs, not code: they do not make the tree dirty.
    status = subprocess.run(["git", "status", "--porcelain", "--", ".", ":(exclude)experiments",
                             ":(exclude)benchmarks/traces"], cwd=repo,
                            capture_output=True, text=True, check=False)
    return head.stdout.strip(), bool(status.stdout.strip())


def library_versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {"python": platform.python_version()}
    for lib in LIBRARIES:
        try:
            versions[lib] = metadata.version(lib)
        except metadata.PackageNotFoundError:
            versions[lib] = None
    return versions


def _secret_values() -> list[str]:
    return [v for k, v in os.environ.items() if SECRET_NAME.search(k) and len(v) >= 6]


def _redact(text: str) -> str:
    """Drop secrets, and write local paths repo-relative (home as `~`) so records name no local folders."""
    for value in _secret_values():
        text = text.replace(value, "[REDACTED]")
    return text.replace(f"{REPO_ROOT}/", "").replace(str(Path.home()), "~")


def write_run_record(run_dir: Path, record: dict[str, Any], resolved_config: dict[str, Any],
                     log_lines: list[str], metrics: dict[str, Any] | None = None) -> Path:
    """Validate and write the run folder. Nothing is written if a field is missing."""
    missing = [f for f in CT11_FIELDS if f not in record]
    missing += [f for f in NON_NULL_FIELDS if f in record and record[f] is None]
    if missing:
        raise RunRecordError(f"run record is missing required field(s): {', '.join(missing)}")
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "config.resolved.yaml").write_text(_redact(yaml.safe_dump(resolved_config, sort_keys=True)))
    (run_dir / "log.txt").write_text(_redact("\n".join(log_lines) + "\n"))
    if metrics is not None:
        (run_dir / "metrics.json").write_text(_redact(json.dumps(metrics, indent=2, sort_keys=True)))
    (run_dir / "run.json").write_text(_redact(json.dumps(record, indent=2)))
    return run_dir


@dataclass
class RunContext:
    """Start a run, collect log lines, then finish to write the CT-11 record."""

    run_dir: Path
    record: dict[str, Any]
    config: dict[str, Any]
    tracker: TrackingAdapter
    log_lines: list[str] = field(default_factory=list)
    _t0: float = field(default_factory=time.monotonic)

    @classmethod
    def start(cls, *, experiments_root: Path, capability: str, name: str, seed: int,
              config: dict[str, Any], config_file: str | None, command: list[str] | None = None,
              tracker: Any = "none", hardware: dict | None = None, repo: Path | None = None,
              raw_manifest_sha256: str | None = None) -> "RunContext":
        run_id = _reserve_run_id(Path(experiments_root), capability, name, seed)
        commit, dirty = git_state(repo or Path.cwd())
        record: dict[str, Any] = {f: None for f in CT11_FIELDS}
        record.update(
            schema_version=SCHEMA_VERSION, run_id=run_id, capability=capability,
            command=command or sys.argv, git_commit=commit, git_dirty=dirty,
            config_file=config_file, config_sha256=config_sha256(config), seed=seed,
            raw_manifest_sha256=raw_manifest_sha256, hardware=hardware,
            library_versions=library_versions(), started_at=_utc_now(), evidence_label="MEASURED",
        )
        return cls(Path(experiments_root) / run_id, record, config, TrackingAdapter.from_spec(tracker))

    def resume(self, run_dir: Path) -> None:
        """Continue in an earlier run's folder and drop the empty one `start` reserved."""
        self.run_dir.rmdir()
        self.run_dir = Path(run_dir)
        self.record["run_id"] = self.run_dir.name

    def log(self, message: str) -> None:
        self.log_lines.append(f"{_utc_now()} {message}")

    def finish(self, *, outcome: str, metrics: dict[str, Any] | None = None) -> Path:
        self.record.update(ended_at=_utc_now(), wall_seconds=round(time.monotonic() - self._t0, 3),
                           outcome=outcome)
        warning = self.tracker.mirror(self.record["run_id"], self.config, metrics or {})
        if warning:
            self.log_lines.append(warning)
        return write_run_record(self.run_dir, self.record, self.config, self.log_lines, metrics)
