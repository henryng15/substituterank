"""E04-REQ-27 … REQ-29, REQ-32: teacher pod runs through the E03 story 3.2 guard, with the fake RunPod client and
fake ssh of tests/gates/test_runpod_guard.py (no network). Caps, prices and step times are test inputs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.compute import runpod
from substituterank.compute.guard import GuardError, check_launch, pre_estimate_usd, seconds_per_step_from
from substituterank.training import train_reranker as tr
from tests.conftest import REPO_ROOT
from tests.gates.test_runpod_guard import FakeGql, FakeSsh, _launch, _pilot, _setup
from tests.teacher_fixture import teacher_config

pytestmark = pytest.mark.unit

TEACHER_JOBS = [REPO_ROOT / "configs" / "jobs" / f"{n}.yaml"
                for n in ("teacher-pilots", "teacher-full", "teacher-b5", "b4-pool-b3")]


def _teacher_job(tmp_path: Path, job_path: Path, **over) -> Path:
    """The fake-repo job with the teacher job's gate fields: approved_by, pilot_run, 3,125 steps."""
    job = yaml.safe_load(job_path.read_text())
    job.update({"name": "teacher-pilots", "approved_by": "owner-fixture", "steps": 3125,
                "pilot_run": str(_pilot(tmp_path, sps=0.8)), **over})
    out = tmp_path / "teacher-job.yaml"
    out.write_text(yaml.safe_dump(job))
    return out


def _caps(cfg_path: Path, **caps) -> Path:
    cfg = yaml.safe_load(cfg_path.read_text())
    cfg["caps"].update(setup_overhead_usd=0.10, **caps)
    for gpu in cfg["runpod"]["gpus"]:
        gpu["hourly_usd"] = 0.50
    cfg_path.write_text(yaml.safe_dump(cfg))
    return cfg_path


def _deploys(gql: FakeGql) -> int:
    return sum("podFindAndDeployOnDemand" in q for q in gql.calls)


@pytest.mark.parametrize("job_file", TEACHER_JOBS, ids=lambda p: p.stem)
def test_teacher_pod_run_refused_without_gates(tmp_path: Path, monkeypatch, job_file: Path):
    shipped = yaml.safe_load(job_file.read_text())
    assert "approved_by" in shipped   # every teacher job declares the gate; the value is set only on approval
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch)
    gql = FakeGql()
    cases = [(lambda c, j: j.update(approved_by=None), "owner approval"),                    # (a)
             (lambda c, j: j.pop("pilot_run"), "pre-estimate"),                              # (b)
             (lambda c, j: c["caps"].update(per_run_usd=0.40), "per-run cap"),               # (c) 0.4472 > 0.40
             (lambda c, j: c["runpod"].pop("account_confirmed"), "O-13")]                    # (d)
    for change, match in cases:
        c = yaml.safe_load(_caps(cfg_path, per_run_usd=1.00).read_text())
        j = yaml.safe_load(_teacher_job(tmp_path, job_path).read_text())
        change(c, j)
        (tmp_path / "c.yaml").write_text(yaml.safe_dump(c))
        (tmp_path / "j.yaml").write_text(yaml.safe_dump(j))
        with pytest.raises(GuardError, match=match):
            _launch(tmp_path, repo, tmp_path / "c.yaml", tmp_path / "j.yaml", gql, FakeSsh())
    assert gql.calls == []


def test_teacher_pod_run_allowed_with_all_gates(tmp_path: Path, monkeypatch):
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch)
    gql = FakeGql()
    run_dir = _launch(tmp_path, repo, _caps(cfg_path, per_run_usd=1.00), _teacher_job(tmp_path, job_path), gql,
                      FakeSsh())
    record = json.loads((run_dir / "run.json").read_text())
    assert _deploys(gql) == 1 and record["outcome"] == "success"
    assert record["compute"]["pre_estimate_usd"] == 0.45


def test_full_run_needs_pilot_gain_or_explanation(tmp_path: Path):
    exp = tmp_path / "experiments"
    (exp / "flat-pilot").mkdir(parents=True)
    (exp / "flat-pilot" / "run.json").write_text(json.dumps({"outcome": "flat", "seconds_per_step": 0.4}))
    for pilot, match in [(None, "no pilot_run_id"), ("flat-pilot", "outcome 'flat'")]:     # (a), (b)
        cfg = teacher_config(tmp_path / f"t-{pilot}", rung="full", pilot_run_id=pilot)
        with pytest.raises(GuardError, match=match):
            tr.train(cfg, exp)
    assert sorted(p.name for p in exp.iterdir()) == ["flat-pilot"]   # refused before any run folder


def test_full_run_allowed_after_pilot_gain(tmp_path: Path):
    exp = tmp_path / "experiments"
    (exp / "pilot").mkdir(parents=True)
    (exp / "pilot" / "run.json").write_text(json.dumps({"outcome": "improved", "seconds_per_step": 0.4}))
    run_dir = tr.train(teacher_config(tmp_path, rung="full", pilot_run_id="pilot", epochs=1), exp)
    assert json.loads((run_dir / "run.json").read_text())["rung"] == "full"


def test_cost_estimate_from_measured_step_time(tmp_path: Path):
    sps = seconds_per_step_from(_pilot(tmp_path, sps=0.8))
    assert pre_estimate_usd(sps, 3125, 0.50, 0.10) == pytest.approx(0.4472, abs=1e-4)
    cfg = {"runpod": {"account_confirmed": "D-022"}, "caps": {"per_run_usd": 1.0, "project_usd": 10.0,
                                                               "setup_overhead_usd": 0.10}}
    estimate = check_launch(cfg, seconds_per_step=sps, steps=3125, hourly_usd=0.50, ledger=tmp_path / "l.jsonl")
    assert round(estimate, 2) == 0.45


def test_estimate_needs_measured_step_time(tmp_path: Path, monkeypatch):
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch)
    run = tmp_path / "no-sps"
    run.mkdir()
    (run / "run.json").write_text(json.dumps({"outcome": "improved"}))
    with pytest.raises(GuardError, match="seconds_per_step"):
        seconds_per_step_from(run)
    gql = FakeGql()
    with pytest.raises(GuardError, match="pre-estimate"):
        _launch(tmp_path, repo, _caps(cfg_path, per_run_usd=1.00), _teacher_job(tmp_path, job_path, pilot_run=str(run)),
                gql, FakeSsh())
    assert gql.calls == []


def test_runpod_key_never_written(tmp_path: Path, monkeypatch):
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch)
    secret = "rp_fixture_SECRET_123"
    monkeypatch.setenv("RUNPOD_API_KEY", secret)
    (repo / ".env").write_text(f"RUNPOD_API_KEY={secret}\n")
    run_dir = runpod.launch(_teacher_job(tmp_path, job_path), _caps(cfg_path, per_run_usd=1.00),
                            api=runpod.RunPodApi(FakeGql()), connect=FakeSsh(), repo=repo,
                            experiments_root=tmp_path / "experiments", secret=secret, sleep=lambda s: None)
    written = [run_dir / n for n in ("log.txt", "config.resolved.yaml", "run.json", "job.log")]
    assert all(p.is_file() for p in written)
    assert all(secret.encode() not in p.read_bytes() for p in run_dir.rglob("*") if p.is_file())
    assert "api_key" not in (run_dir / "config.resolved.yaml").read_text()
