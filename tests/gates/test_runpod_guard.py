"""E03-REQ-29, 30, 33, 34, 37, 38, 39: RunPod launch guard and pod runner, with a fake
GraphQL client and a fake ssh executor (the socket stays blocked)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from substituterank.compute import runpod
from substituterank.compute.guard import (
    GuardError,
    check_launch,
    check_manifest_hashes,
    check_runpod_record,
    pre_estimate_usd,
    seconds_per_step_from,
    worst_case_usd,
)

pytestmark = pytest.mark.gate
KEY = "rp_test_FAKE0000"


def _cfg(**over) -> dict:
    cfg = {"runpod": {"account_confirmed": "D-022"},
           "caps": {"per_run_usd": 0.50, "project_usd": 5.00, "setup_overhead_usd": 0.25}}
    for path, value in over.items():
        section, key = path.split(".")
        if value is ...:
            cfg[section].pop(key, None)
        else:
            cfg[section][key] = value
    return cfg


def _pilot(tmp_path: Path, sps=0.40) -> Path:
    run = tmp_path / "experiments" / "pilot"
    run.mkdir(parents=True, exist_ok=True)
    (run / "run.json").write_text(json.dumps({"seconds_per_step": sps, "outcome": "improved"}))
    return run


def test_launch_refused_without_account_or_caps(tmp_path: Path):
    for cfg, code in [(_cfg(**{"runpod.account_confirmed": ...}), "O-13"),
                      (_cfg(**{"caps.per_run_usd": None}), "O-14"),
                      (_cfg(**{"caps.project_usd": None}), "O-14")]:
        with pytest.raises(GuardError, match=code):
            check_launch(cfg, seconds_per_step=0.4, steps=3125, hourly_usd=0.5, ledger=tmp_path / "l.jsonl")


def test_pre_estimate_against_caps(tmp_path: Path):
    sps = seconds_per_step_from(_pilot(tmp_path))
    assert pre_estimate_usd(sps, 3125, 0.50, 0.25) == pytest.approx(0.4236, abs=1e-4)
    assert worst_case_usd(sps, 3125, 0.50, 0.25) == pytest.approx(1.5 * 0.1736 + 0.25, abs=1e-3)   # 1.5 x timeout
    assert worst_case_usd(sps, 3125, 0.50, 0.25, timeout_hours=0.2) == pytest.approx(0.35)          # approved one
    ledger = tmp_path / "spend.jsonl"
    kwargs = {"seconds_per_step": sps, "steps": 3125, "hourly_usd": 0.50, "ledger": ledger}
    with pytest.raises(GuardError, match="per-run cap"):                                   # (a)
        check_launch(_cfg(**{"caps.per_run_usd": 0.40}), **kwargs)
    ledger.write_text(json.dumps({"cost_usd": 4.70}) + "\n")                                # (b) 5.00 - 4.70 = 0.30
    with pytest.raises(GuardError, match="remaining project cap"):
        check_launch(_cfg(), **kwargs)
    ledger.unlink()
    estimate = check_launch(_cfg(**{"caps.per_run_usd": 0.55}), **kwargs)                   # (c)
    assert round(estimate, 2) == 0.42
    with pytest.raises(GuardError, match="timeout margin"):                                 # (e) 0.42 fits 0.50, but
        check_launch(_cfg(), **kwargs)                       # (0.50 - 0.25) / 0.50 = 0.50 h < 1.5 x 0.347 h = 0.52 h
    assert check_launch(_cfg(), **kwargs, timeout_hours=0.50) == pytest.approx(estimate)  # (f) an approved, shorter
    with pytest.raises(GuardError, match="timeout margin"):                               # timeout fits the 0.50 h
        check_launch(_cfg(), **kwargs, timeout_hours=0.51)
    with pytest.raises(GuardError, match="pre-estimate"):                                   # (d)
        seconds_per_step_from(None)
    with pytest.raises(GuardError, match="pre-estimate"):
        check_launch(_cfg(), seconds_per_step=None, steps=3125, hourly_usd=0.5, ledger=ledger)


def test_upload_manifest_mismatch_names_file(tmp_path: Path):
    """E03-REQ-34: the trainer-side check of the runner's upload manifest."""
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs" / "b2.yaml").write_text("seed: 13\n")
    from substituterank.data_processing.raw_loader import sha256_file
    manifest = tmp_path / "upload_manifest.json"
    manifest.write_text(json.dumps({"files": [{"name": "configs/b2.yaml",
                                               "sha256": sha256_file(tmp_path / "configs" / "b2.yaml")}]}))
    check_manifest_hashes(manifest)
    (tmp_path / "configs" / "b2.yaml").write_text("seed: 14\n")
    with pytest.raises(GuardError, match="configs/b2.yaml"):
        check_manifest_hashes(manifest)


# --- the runner ---------------------------------------------------------------------------

class FakeGql:
    def __init__(self, deploy_failures: int = 0, price: float = 0.50, stuck: bool = False) -> None:
        self.calls: list[str] = []
        self.pods: dict[str, dict] = {}
        self.deploy_failures, self.price, self.stuck = deploy_failures, price, stuck

    def __call__(self, query: str) -> dict:
        self.calls.append(query)
        if "podFindAndDeployOnDemand" in query:
            if self.deploy_failures:
                self.deploy_failures -= 1
                raise runpod.RunPodError("There are no longer any instances available")
            name = re.search(r'name: "([^"]+)"', query).group(1)
            self.pods["pod1"] = {"id": "pod1", "name": name, "desiredStatus": "RUNNING", "costPerHr": self.price}
            return {"podFindAndDeployOnDemand": {"id": "pod1", "costPerHr": self.price, "machineId": "m1"}}
        if "podTerminate" in query:
            if not self.stuck:
                self.pods.pop(re.search(r'podId: "([^"]+)"', query).group(1), None)
            return {"podTerminate": None}
        if "pod(input" in query:
            ports = [{"ip": "203.0.113.5", "isIpPublic": True, "privatePort": 22, "publicPort": 2222, "type": "tcp"}]
            return {"pod": {"id": "pod1", "runtime": {"uptimeInSeconds": 5, "ports": ports}}}
        if "myself" in query:
            return {"myself": {"clientBalance": 10.0, "currentSpendPerHr": 0, "pods": list(self.pods.values())}}
        raise AssertionError(query)

    def names(self) -> list[str]:
        return [re.search(r"(podFindAndDeployOnDemand|podTerminate|pod\(input|myself)", q).group(1) for q in self.calls]


class FakeSsh:
    """Runs pod commands with local bash in a temp 'pod' folder; put/get copy files."""

    def __init__(self, corrupt_put: str | None = None, corrupt_get: bool = False, interrupt: bool = False) -> None:
        self.corrupt_put, self.corrupt_get, self.interrupt = corrupt_put, corrupt_get, interrupt
        self.commands: list[str] = []

    def __call__(self, host: str, port: int) -> FakeSsh:
        assert (host, port) == ("203.0.113.5", 2222)
        return self

    def run(self, command: str, timeout: float) -> tuple[int, str]:
        self.commands.append(command)
        if self.interrupt and "SR_UPLOAD_MANIFEST" in command:
            raise KeyboardInterrupt
        if "kill -TERM 1" in command:  # the pod self-destruct timer: recorded, never run locally
            return 0, ""
        done = subprocess.run(["bash", "-c", command.replace("bash -lc ", "bash -c ", 1)],
                              capture_output=True, text=True, timeout=timeout, check=False)
        return done.returncode, done.stdout + done.stderr

    def put(self, local: Path, remote: str, timeout: float) -> None:
        shutil.copy(local, remote)
        if self.corrupt_put and remote.endswith(self.corrupt_put):
            Path(remote).write_bytes(Path(remote).read_bytes() + b"x")

    def get(self, remote: str, local: Path, timeout: float) -> None:
        if Path(remote).is_dir():
            shutil.copytree(remote, local)
        else:
            shutil.copy(remote, local)
        if self.corrupt_get:
            victim = next(p for p in sorted(local.rglob("*")) if p.is_file()) if local.is_dir() else local
            victim.write_bytes(victim.read_bytes() + b"x")


JOB_OK = ("mkdir -p experiments/r1/checkpoints && python3 -c \"import os; print(os.environ['SR_UPLOAD_MANIFEST'])\" "
          "&& cp configs/b2.yaml experiments/r1/run.json && echo ck > experiments/r1/checkpoints/a.bin")


def _setup(tmp_path: Path, monkeypatch, command: str = JOB_OK, **job_over) -> tuple[Path, Path, Path]:
    monkeypatch.setenv("RUNPOD_API_KEY", KEY)
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "configs").mkdir()
    (repo / "data").mkdir()
    (repo / "src" / "a.py").write_text("print('hi')\n")
    (repo / "configs" / "b2.yaml").write_text("seed: 13\n")
    (repo / "data" / "examples.parquet").write_bytes(b"PAR1fake")
    (repo / ".env").write_text(f"RUNPOD_API_KEY={KEY}\n")        # must never reach the pod
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (tmp_path / "key.pub").write_text("ssh-ed25519 AAAAfake test\n")
    pod_dir = tmp_path / "podfs" / "workspace" / "sr"
    cfg = {"runpod": {"account_confirmed": "D-022", "cloud_type": "COMMUNITY", "image": "runpod/pytorch:test",
                      "container_disk_gb": 20, "ssh_public_key": str(tmp_path / "key.pub"),
                      "ssh_private_key": str(tmp_path / "key"), "ssh_wait_seconds": 5, "remote_dir": str(pod_dir),
                      "gpus": [{"id": "NVIDIA RTX A5000", "hourly_usd": 0.50},
                               {"id": "NVIDIA GeForce RTX 3090", "hourly_usd": 0.50}]},
           "caps": {"per_run_usd": 4, "project_usd": 10, "setup_overhead_usd": 0.25},
           "ledger": str(tmp_path / "experiments" / "runpod-spend.jsonl")}
    cfg_path = tmp_path / "runpod.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg))
    job = {"name": "b2-full", "pilot_run": str(_pilot(tmp_path)), "steps": 3125, "seed": 13,
           "upload": ["configs/b2.yaml", "data/examples.parquet"], "command": command,
           "outputs": ["experiments"], **job_over}
    job_path = tmp_path / "job.yaml"
    job_path.write_text(yaml.safe_dump(job))
    return repo, cfg_path, job_path


def _launch(tmp_path, repo, cfg_path, job_path, gql, ssh):
    return runpod.launch(job_path, cfg_path, api=runpod.RunPodApi(gql), connect=ssh, repo=repo,
                         experiments_root=tmp_path / "experiments", secret=KEY, sleep=lambda s: None)


def _only_run(tmp_path: Path) -> dict:
    (run_dir,) = [p for p in (tmp_path / "experiments").iterdir() if p.name != "pilot" and p.is_dir()]
    return json.loads((run_dir / "run.json").read_text())


def _ledger(tmp_path: Path) -> list[dict]:
    return [json.loads(x) for x in (tmp_path / "experiments" / "runpod-spend.jsonl").read_text().splitlines()]


def test_runner_happy_path_records_cost_teardown_and_ledger(tmp_path: Path, monkeypatch):
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch)
    gql, ssh = FakeGql(deploy_failures=1), FakeSsh()
    run_dir = _launch(tmp_path, repo, cfg_path, job_path, gql, ssh)
    record = json.loads((run_dir / "run.json").read_text())
    check_runpod_record(record)
    compute = record["compute"]
    assert record["outcome"] == "success" and compute["gpu_type"] == "NVIDIA GeForce RTX 3090"   # A5000 had no stock
    assert compute["pre_estimate_usd"] == 0.42 and compute["hourly_price_usd"] == 0.50
    assert compute["pod_terminated"] is True and compute["volume_deleted"] is True
    assert record["timeout_hours"] == pytest.approx(1.5 * 3125 * 0.40 / 3600, abs=1e-4)
    armed = [c for c in ssh.commands if "kill -TERM 1" in c]
    assert len(armed) == 1 and f"sleep {record['self_destruct_seconds']};" in armed[0]
    deploy = next(q for q in gql.calls if "podFindAndDeployOnDemand" in q)
    for part in ["cloudType: COMMUNITY", 'ports: "22/tcp"', 'key: "PUBLIC_KEY"', "volumeInGb: 0", "supportPublicIp: true"]:
        assert part in deploy
    assert "networkVolumeId" not in deploy and KEY not in deploy
    assert gql.names()[-2:] == ["podTerminate", "myself"] and not gql.pods
    (entry,) = _ledger(tmp_path)
    assert entry["cost_usd"] == compute["cost_usd"] and entry["pod_id"] == "pod1"
    pulled = {e["name"] for e in record["pulled_files"]}
    assert pulled == {"experiments/r1/run.json", "experiments/r1/checkpoints/a.bin"}
    assert (run_dir / "pod" / "experiments" / "r1" / "checkpoints" / "a.bin").read_text() == "ck\n"
    pod_dir = tmp_path / "podfs" / "workspace" / "sr"
    assert (pod_dir / "src" / "a.py").exists() and not (pod_dir / ".env").exists()
    assert {u["name"] for u in record["uploads"]} == {"code.tar.gz", "configs/b2.yaml", "data/examples.parquet"}
    assert all(KEY.encode() not in p.read_bytes() for p in run_dir.rglob("*") if p.is_file())


@pytest.mark.parametrize("mode", ["exit", "interrupt"])
def test_pod_terminated_on_job_failure_and_ctrl_c(tmp_path: Path, monkeypatch, mode):
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch, command=f"{JOB_OK} && exit 3")
    gql = FakeGql()
    expected = KeyboardInterrupt if mode == "interrupt" else RuntimeError
    with pytest.raises(expected):
        _launch(tmp_path, repo, cfg_path, job_path, gql, FakeSsh(interrupt=mode == "interrupt"))
    assert "podTerminate" in gql.names() and not gql.pods
    record = _only_run(tmp_path)
    assert record["outcome"] == "failed" and record["compute"]["pod_terminated"] is True
    assert len(_ledger(tmp_path)) == 1


def test_hard_timeout_kills_job_then_tears_down(tmp_path: Path, monkeypatch):
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch, command="mkdir -p experiments/r1 && sleep 5",
                                      timeout_hours=0.3 / 3600)
    gql = FakeGql()
    with pytest.raises(TimeoutError, match="hard timeout"):
        _launch(tmp_path, repo, cfg_path, job_path, gql, FakeSsh())
    record = _only_run(tmp_path)
    assert record["job_returncode"] is None and record["compute"]["pod_terminated"] is True and not gql.pods


def test_timeout_clamped_to_per_run_cap(tmp_path: Path, monkeypatch):
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch, timeout_hours=100)
    _launch(tmp_path, repo, cfg_path, job_path, FakeGql(), FakeSsh())
    assert _only_run(tmp_path)["timeout_hours"] == pytest.approx((4 - 0.25) / 0.50)


def test_upload_hash_mismatch_stops_before_job(tmp_path: Path, monkeypatch):
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch)
    gql = FakeGql()
    with pytest.raises(GuardError, match="data/examples.parquet"):
        _launch(tmp_path, repo, cfg_path, job_path, gql, FakeSsh(corrupt_put="data/examples.parquet"))
    assert not (tmp_path / "podfs" / "workspace" / "sr" / "experiments").exists()   # job never ran
    assert not gql.pods and _only_run(tmp_path)["compute"]["pod_terminated"] is True


def test_pull_back_hash_mismatch_fails_but_tears_down(tmp_path: Path, monkeypatch):
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch)
    gql = FakeGql()
    with pytest.raises(GuardError, match="hash check"):
        _launch(tmp_path, repo, cfg_path, job_path, gql, FakeSsh(corrupt_get=True))
    assert not gql.pods and _only_run(tmp_path)["outcome"] == "failed"


def test_stuck_pod_reports_not_terminated(tmp_path: Path, monkeypatch, capsys):
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch)
    with pytest.raises(RuntimeError, match="billing"):
        _launch(tmp_path, repo, cfg_path, job_path, FakeGql(stuck=True), FakeSsh())
    record = _only_run(tmp_path)
    assert record["compute"]["pod_terminated"] is False and record["outcome"] == "failed"
    with pytest.raises(GuardError, match="pod_terminated"):
        check_runpod_record(record)
    assert "terminate-all" in capsys.readouterr().err


def test_refusals_make_no_api_call(tmp_path: Path, monkeypatch):
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch)
    cfg = yaml.safe_load(cfg_path.read_text())
    gql = FakeGql()
    for change, match in [(lambda c, j: c["runpod"].pop("account_confirmed"), "O-13"),
                          (lambda c, j: c["caps"].update(per_run_usd=None), "O-14"),
                          (lambda c, j: c["caps"].update(per_run_usd=0.30), "per-run cap"),
                          (lambda c, j: j.pop("pilot_run"), "pre-estimate"),
                          (lambda c, j: c["runpod"].update(api_key="x"), "api_key")]:
            c, j = json.loads(json.dumps(cfg)), yaml.safe_load(job_path.read_text())
            change(c, j)
            (tmp_path / "c.yaml").write_text(yaml.safe_dump(c))
            (tmp_path / "j.yaml").write_text(yaml.safe_dump(j))
            with pytest.raises(GuardError, match=match):
                _launch(tmp_path, repo, tmp_path / "c.yaml", tmp_path / "j.yaml", gql, FakeSsh())
    assert gql.calls == []


def test_dry_run_worst_case_never_exceeds_the_cap(tmp_path: Path, monkeypatch, capsys):
    """The printed worst case is clamped to the per-run cap, as the launch clamps the pod's timeout."""
    import re

    _, cfg_path, job_path = _setup(tmp_path, monkeypatch)
    job = yaml.safe_load(job_path.read_text())
    job["timeout_hours"] = 50.0
    job_path.write_text(yaml.safe_dump(job))
    assert runpod.main(["--config", str(cfg_path), "launch", "--job", str(job_path), "--dry-run"],
                       api=runpod.RunPodApi(FakeGql())) == 0
    worst = [float(x) for x in re.findall(r"worst case \$([0-9.]+)", capsys.readouterr().out)]
    cap = float(yaml.safe_load(cfg_path.read_text())["caps"]["per_run_usd"])
    assert worst and max(worst) == pytest.approx(cap)


def test_cli_status_and_terminate_all(tmp_path: Path, monkeypatch, capsys):
    _, cfg_path, job_path = _setup(tmp_path, monkeypatch)
    gql = FakeGql()
    gql.pods["p9"] = {"id": "p9", "name": "stray", "desiredStatus": "RUNNING", "costPerHr": 0.16}
    api = runpod.RunPodApi(gql)
    assert runpod.main(["--config", str(cfg_path), "launch", "--job", str(job_path), "--dry-run"], api=api) == 0
    assert gql.calls == [] and "pre-estimate $0.4236" in capsys.readouterr().out
    assert runpod.main(["--config", str(cfg_path), "status"], api=api) == 0
    assert "p9" in capsys.readouterr().out and gql.pods
    assert runpod.main(["--config", str(cfg_path), "terminate-all"], api=api) == 2 and gql.pods
    assert runpod.main(["--config", str(cfg_path), "terminate-all", "--yes"], api=api) == 0 and not gql.pods
    assert KEY not in capsys.readouterr().out


def test_job_bounds_lower_the_cap_and_restrict_gpus(tmp_path: Path, monkeypatch):
    """A job's owner-approved `max_usd` replaces a higher per-run cap, and `gpus` keeps only the named GPU."""
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch, max_usd=1.00, gpus=["NVIDIA GeForce RTX 3090"])
    gql = FakeGql()
    _launch(tmp_path, repo, cfg_path, job_path, gql, FakeSsh())
    record = _only_run(tmp_path)
    assert record["compute"]["gpu_type"] == "NVIDIA GeForce RTX 3090"
    assert record["timeout_hours"] == pytest.approx(1.5 * 3125 * 0.40 / 3600, abs=1e-4)
    assert record["self_destruct_seconds"] <= int((1.00 - 0.25) / 0.50 * 3600)
    deploys = [q for q in gql.calls if "podFindAndDeployOnDemand" in q]
    assert len(deploys) == 1 and "RTX 3090" in deploys[0]


@pytest.mark.parametrize("over, match", [({"max_usd": 5.0}, "above the per-run cap"),
                                         ({"gpus": ["NVIDIA H100"]}, "not in configs"),
                                         ({"max_usd": 0.50}, "timeout margin")])
def test_job_bounds_refused_before_any_api_call(tmp_path: Path, monkeypatch, over, match):
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch, **over)
    gql = FakeGql()
    with pytest.raises(GuardError, match=match):
        _launch(tmp_path, repo, cfg_path, job_path, gql, FakeSsh())
    assert gql.calls == []


def test_no_stock_retries_inside_one_run(tmp_path: Path, monkeypatch):
    """--retries: a pass where no GPU deploys waits, then tries again in the same run folder; nothing is deleted."""
    repo, cfg_path, job_path = _setup(tmp_path, monkeypatch)
    waits: list[float] = []
    run_dir = runpod.launch(job_path, cfg_path, api=runpod.RunPodApi(FakeGql(deploy_failures=3)), connect=FakeSsh(),
                            repo=repo, experiments_root=tmp_path / "experiments", secret=KEY, sleep=waits.append,
                            retries=2, retry_wait_seconds=600)
    assert json.loads((run_dir / "run.json").read_text())["outcome"] == "success"
    assert 600 in waits and "no listed GPU in stock, retry 1/2" in (run_dir / "log.txt").read_text()
    with pytest.raises(runpod.RunPodError, match="no listed GPU could be deployed"):
        runpod.launch(job_path, cfg_path, api=runpod.RunPodApi(FakeGql(deploy_failures=9)), connect=FakeSsh(),
                      repo=repo, experiments_root=tmp_path / "experiments-2", secret=KEY, sleep=lambda s: None,
                      retries=1, retry_wait_seconds=600)
