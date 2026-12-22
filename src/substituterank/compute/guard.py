"""RunPod spend and safety gates (E03 story 3.2, BUILD_PLAN.md §3.1, D-022, D-024).

Plain functions, no network: the launch guard (E03-REQ-29, 30), the key source (31), the
secret-leak scan (32), the SHA-256 file checks (34, 37), the ladder gate (36) and the
cost-field gate (39).
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from substituterank.common.budget import hours
from substituterank.common.config import load_config
from substituterank.data_processing.raw_loader import sha256_file

REPO_ROOT = Path(__file__).resolve().parents[3]
KEY_VAR = "RUNPOD_API_KEY"
COST_FIELDS = ["gpu_type", "pod_hours", "hourly_price_usd", "cost_usd", "pre_estimate_usd",
               "pod_terminated", "volume_deleted"]
PASSING_OUTCOMES = {"improved"}


class GuardError(RuntimeError):
    """A pod launch, record or file check is refused. The message names the reason."""


# --- credentials (E03-REQ-31) -------------------------------------------------------------

def reject_key_fields(config: Any, where: str = "config") -> None:
    """A config may never hold an API key: refuse any `api_key` field at any depth."""
    if isinstance(config, dict):
        for key, value in config.items():
            if str(key).lower() == "api_key":
                raise GuardError(f"{where} holds an `api_key` field; the key comes only from {KEY_VAR}")
            reject_key_fields(value, where)
    elif isinstance(config, list):
        for item in config:
            reject_key_fields(item, where)


def _env_file_value(env_file: Path, name: str) -> str | None:
    if not env_file.is_file():
        return None
    for line in env_file.read_text().splitlines():
        line = line.strip().removeprefix("export ").strip()
        if line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() == name:
            return value.strip().strip("'\"") or None
    return None


def load_runpod_key(env_file: Path | None = None) -> str:
    """The key from the env var, else from the git-ignored `.env`. It is put into the
    environment so `run_record` redaction covers it. Never print the return value."""
    key = os.environ.get(KEY_VAR) or _env_file_value(env_file or REPO_ROOT / ".env", KEY_VAR)
    if not key:
        raise GuardError(f"{KEY_VAR} not set (env var or git-ignored .env)")
    os.environ[KEY_VAR] = key
    return key


def load_runpod_config(path: str | Path) -> dict[str, Any]:
    config = load_config(path)
    reject_key_fields(config, str(path))
    return config


# --- launch guard (E03-REQ-29, E03-REQ-30) ------------------------------------------------

def seconds_per_step_from(pilot_run: str | Path | None) -> float:
    """Measured seconds/step from a pilot run folder or its run.json."""
    if not pilot_run:
        raise GuardError("no pre-estimate: name a pilot run with a measured seconds_per_step")
    path = Path(pilot_run)
    path = path / "run.json" if path.is_dir() else path
    if not path.is_file():
        raise GuardError(f"no pre-estimate: pilot run record {path} not found")
    value = json.loads(path.read_text()).get("seconds_per_step")
    if not isinstance(value, int | float) or value <= 0:
        raise GuardError(f"no pre-estimate: {path} has no measured seconds_per_step")
    return float(value)


TIMEOUT_MARGIN = 1.5   # the launcher's default hard timeout: 1.5 x the estimated compute hours


def worst_case_usd(seconds_per_step: float, steps: int, hourly_usd: float, setup_usd: float,
                   timeout_hours: float | None = None) -> float:
    """The spend if the job runs to its timeout (an approved `timeout_hours`, else 1.5 x the estimate): the figure
    an owner approves before a launch."""
    return (float(timeout_hours) if timeout_hours else TIMEOUT_MARGIN * hours(steps, seconds_per_step)) \
        * hourly_usd + setup_usd


def pre_estimate_usd(seconds_per_step: float, steps: int, hourly_usd: float, setup_usd: float) -> float:
    """BUILD_PLAN.md §3.1 item 2: steps × s/step ÷ 3600 × hourly price + setup overhead."""
    return hours(steps, seconds_per_step) * hourly_usd + setup_usd


def ledger_path(config: dict[str, Any]) -> Path:
    path = Path(config.get("ledger") or "experiments/runpod-spend.jsonl")
    return path if path.is_absolute() else REPO_ROOT / path


def spent_usd(ledger: Path) -> float:
    if not ledger.is_file():
        return 0.0
    return sum(float(json.loads(line)["cost_usd"]) for line in ledger.read_text().splitlines() if line.strip())


def append_spend(ledger: Path, entry: dict[str, Any]) -> None:
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")


def check_owner_gate(config: dict[str, Any]) -> tuple[float, float]:
    """E03-REQ-29 (INV-24): the account (O-13) and both caps (O-14) must be recorded."""
    if not (config.get("runpod") or {}).get("account_confirmed"):
        raise GuardError("RunPod account not confirmed (O-13): set runpod.account_confirmed")
    caps = config.get("caps") or {}
    for name in ("per_run_usd", "project_usd"):
        if not isinstance(caps.get(name), int | float) or caps[name] <= 0:
            raise GuardError(f"spend cap caps.{name} not set (O-14)")
    return float(caps["per_run_usd"]), float(caps["project_usd"])


def check_launch(config: dict[str, Any], *, seconds_per_step: float | None, steps: int,
                 hourly_usd: float, ledger: Path | None = None, timeout_hours: float | None = None) -> float:
    """Refuse unless the account and caps are set and the pre-estimate fits the per-run cap
    and the remaining project cap. Returns the unrounded estimate in USD."""
    per_run, project = check_owner_gate(config)
    if not seconds_per_step or seconds_per_step <= 0:
        raise GuardError("no pre-estimate: a measured seconds_per_step is required")
    if steps <= 0:
        raise GuardError("no pre-estimate: steps must be positive")
    setup = float((config.get("caps") or {}).get("setup_overhead_usd") or 0.0)
    estimate = pre_estimate_usd(seconds_per_step, steps, hourly_usd, setup)
    if estimate > per_run:
        raise GuardError(f"pre-estimate ${estimate:.4f} exceeds the per-run cap ${per_run:.2f} (O-14)")
    remaining = project - spent_usd(ledger or ledger_path(config))
    if estimate > remaining:
        raise GuardError(f"pre-estimate ${estimate:.4f} exceeds the remaining project cap ${remaining:.2f} (O-14)")
    # The pod's life is clamped to the per-run cap; it must still cover the job's timeout (its explicit,
    # owner-approved `timeout_hours`, else 1.5 x the estimate), or the pod would be stopped before the job can end
    # and the spend is lost (b4-pool-b3, 2026-12-22).
    pod_hours = (per_run - setup) / hourly_usd
    needed = min(float(timeout_hours), TIMEOUT_MARGIN * hours(steps, seconds_per_step)) if timeout_hours \
        else TIMEOUT_MARGIN * hours(steps, seconds_per_step)
    if pod_hours < needed:
        raise GuardError(f"per-run cap ${per_run:.2f} buys {pod_hours:.3f} h of pod time, below the job's timeout "
                         f"margin ({needed:.3f} h); raise the cap, cut the steps or set an approved "
                         "timeout_hours (O-14)")
    return estimate


# --- secret-leak gate (E03-REQ-32) --------------------------------------------------------

def find_secret(paths: Iterable[Path], secret: str) -> list[Path]:
    """Files under `paths` whose bytes contain the secret text."""
    needle = secret.encode()
    hits: list[Path] = []
    for root in paths:
        files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
        hits += [f for f in files if needle in f.read_bytes()]
    return hits


def check_no_secret(paths: Iterable[Path], secret: str) -> None:
    if len(secret) < 6:
        raise GuardError("secret too short to scan for")
    hits = find_secret(paths, secret)
    if hits:
        raise GuardError("RunPod key text found in: " + ", ".join(str(p) for p in hits))


# --- SHA-256 checks (E03-REQ-34 upload, E03-REQ-37 pull-back) -----------------------------

def verify_files(files: list[dict[str, Any]], root: Path) -> None:
    """Each `{name, sha256}` entry must match the file `root/name`. Names the first mismatch."""
    for entry in files:
        path = root / entry["name"]
        if not path.is_file():
            raise GuardError(f"hash check: {entry['name']} is missing")
        if sha256_file(path) != entry["sha256"]:
            raise GuardError(f"hash check: {entry['name']} differs from its recorded SHA-256")


def check_manifest_hashes(manifest: Path, root: Path | None = None) -> None:
    """Verify a manifest's `files[]` (CT-09 MANIFEST.json, or the runner's upload manifest).
    `root` defaults to the manifest's folder."""
    verify_files(json.loads(manifest.read_text())["files"], root or manifest.parent)


# --- ladder gate (E03-REQ-36) -------------------------------------------------------------

def check_ladder(train: dict[str, Any], experiments_root: Path) -> None:
    """A `full` rung needs `pilot_run_id` naming a pilot with outcome `improved` or an
    existing `error_analysis` path in its run.json. Other rungs pass."""
    if train.get("rung") != "full":
        return
    pilot_id = train.get("pilot_run_id")
    if not pilot_id:
        raise GuardError("full rung refused: no pilot_run_id named (TRAINING_PLAN §8.1)")
    run_json = Path(experiments_root) / pilot_id / "run.json"
    if not run_json.is_file():
        raise GuardError(f"full rung refused: pilot run {pilot_id} has no run.json")
    record = json.loads(run_json.read_text())
    if record.get("outcome") in PASSING_OUTCOMES:
        return
    analysis = record.get("error_analysis")
    if analysis and any(p.exists() for p in (Path(analysis), run_json.parent / analysis, REPO_ROOT / analysis)):
        return
    raise GuardError(f"full rung refused: pilot {pilot_id} outcome {record.get('outcome')!r} "
                     "and no linked error_analysis")


# --- cost-field gate (E03-REQ-39) ---------------------------------------------------------

def check_runpod_record(record: dict[str, Any] | Path) -> None:
    """A RunPod run record needs every `compute` cost field, with the pod terminated and
    every volume deleted."""
    if isinstance(record, Path):
        record = json.loads(record.read_text())
    compute = record.get("compute") or {}
    for name in COST_FIELDS:
        if compute.get(name) is None:
            raise GuardError(f"RunPod run record lacks compute.{name}")
    for name in ("pod_terminated", "volume_deleted"):
        if compute[name] is not True:
            raise GuardError(f"RunPod run record has compute.{name} = {compute[name]!r}")
