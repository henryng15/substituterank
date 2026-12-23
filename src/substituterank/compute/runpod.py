"""Minimal RunPod pod runner (E03 story 3.2, BUILD_PLAN.md §3.1, D-022, D-024).

  uv run python -m substituterank.compute.runpod launch --job configs/jobs/<job>.yaml [--dry-run]
  uv run python -m substituterank.compute.runpod status
  uv run python -m substituterank.compute.runpod terminate-all --yes

`launch`: guard check → on-demand community pod with the cheapest listed 16-24 GB GPU →
wait for SSH → upload the code tarball and the job's files (SHA-256 checked on the pod) →
run the job command under a hard timeout → pull back the outputs (SHA-256 checked) →
terminate the pod in `finally` → append the actual cost to the spend ledger → write the run
record with the cost fields. The key is sent only in the API header and never printed.

Job config (YAML):
  name: b2-full                       # run name
  pilot_run: experiments/<pilot-run-id>   # measured seconds_per_step (E03-REQ-30)
  approved_by: null                   # optional; a job that declares it launches only once the owner fills it
                                      # in after reviewing the --dry-run estimate (E04-REQ-27, INV-24)
  steps: 3125                         # planned optimizer steps
  seed: 13
  timeout_hours: null                 # null: 1.5 × the compute estimate; always clamped to the per-run cap
  upload: [configs/b2.yaml, data/processed/examples.parquet]   # repo-relative files
  command: "bash scripts/pod_b2.sh"   # runs in runpod.remote_dir with SR_UPLOAD_MANIFEST set
  outputs: [experiments, models]      # remote_dir-relative paths pulled into experiments/<run-id>/pod/
"""

from __future__ import annotations

import argparse
import copy
import json
import shlex
import signal
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

from substituterank.common.config import load_config
from substituterank.common.run_record import RunContext
from substituterank.compute.guard import (
    REPO_ROOT,
    TIMEOUT_MARGIN,
    GuardError,
    append_spend,
    check_launch,
    check_no_secret,
    check_owner_gate,
    ledger_path,
    load_runpod_config,
    load_runpod_key,
    reject_key_fields,
    seconds_per_step_from,
    spent_usd,
    worst_case_usd,
    verify_files,
)
from substituterank.data_processing.raw_loader import sha256_file

POD_FIELDS = "id name desiredStatus costPerHr runtime { uptimeInSeconds ports { ip isIpPublic privatePort publicPort type } }"
CODE_TAR = "code.tar.gz"
UPLOAD_MANIFEST = "upload_manifest.json"


class RunPodError(RuntimeError):
    """The RunPod API returned an error."""


# --- GraphQL ------------------------------------------------------------------------------

class Enum(str):
    """A GraphQL enum value, written without quotes."""


def literal(value: Any) -> str:
    if isinstance(value, Enum):
        return str(value)
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k}: {literal(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(literal(v) for v in value) + "]"
    return json.dumps(value)


class GraphQL:
    """POST a query to the RunPod GraphQL API with `Authorization: Bearer <key>`."""

    def __init__(self, key: str, endpoint: str = "https://api.runpod.io/graphql") -> None:
        self._key, self.endpoint = key, endpoint

    def __repr__(self) -> str:
        return f"GraphQL({self.endpoint}, key=<elided>)"

    def __call__(self, query: str) -> dict[str, Any]:
        request = urllib.request.Request(
            self.endpoint, data=json.dumps({"query": query}).encode(), method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self._key}",
                     "User-Agent": "substituterank-runner/0.1"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body = json.loads(response.read())
        except urllib.error.HTTPError as error:
            raise RunPodError(f"RunPod API HTTP {error.code}") from None
        if body.get("errors"):
            raise RunPodError("; ".join(e.get("message", "?") for e in body["errors"]))
        return body["data"]


class RunPodApi:
    def __init__(self, gql: Callable[[str], dict[str, Any]]) -> None:
        self.gql = gql

    def deploy(self, spec: dict[str, Any]) -> dict[str, Any]:
        data = self.gql(f"mutation {{ podFindAndDeployOnDemand(input: {literal(spec)}) {{ id costPerHr machineId }} }}")
        if not data.get("podFindAndDeployOnDemand"):
            raise RunPodError("podFindAndDeployOnDemand returned no pod")
        return data["podFindAndDeployOnDemand"]

    def pod(self, pod_id: str) -> dict[str, Any] | None:
        return self.gql(f"query {{ pod(input: {{podId: {json.dumps(pod_id)}}}) {{ {POD_FIELDS} }} }}").get("pod")

    def terminate(self, pod_id: str) -> None:
        self.gql(f"mutation {{ podTerminate(input: {{podId: {json.dumps(pod_id)}}}) }}")

    def myself(self) -> dict[str, Any]:
        return self.gql("query { myself { clientBalance currentSpendPerHr "
                        "pods { id name desiredStatus costPerHr } } }")["myself"]


# --- SSH ----------------------------------------------------------------------------------

class Executor(Protocol):
    def run(self, command: str, timeout: float) -> tuple[int, str]: ...
    def put(self, local: Path, remote: str, timeout: float) -> None: ...
    def get(self, remote: str, local: Path, timeout: float) -> None: ...


class Ssh:
    """ssh/scp as root to the pod's public SSH port. Pods are throwaway, so host keys are not kept."""

    def __init__(self, host: str, port: int, key_file: Path) -> None:
        self.host, self.port = host, str(port)
        self.opts = ["-i", str(key_file), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no",
                     "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
                     "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=30",
                     # one multiplexed connection: many fresh handshakes got "connection reset" on a pod
                     "-o", "ControlMaster=auto", "-o", "ControlPath=~/.ssh/sr-%C", "-o", "ControlPersist=600"]

    def run(self, command: str, timeout: float) -> tuple[int, str]:
        done = subprocess.run(["ssh", *self.opts, "-p", self.port, f"root@{self.host}", command],
                              capture_output=True, text=True, timeout=timeout, check=False)
        return done.returncode, done.stdout + done.stderr

    def _scp(self, source: str, target: str, timeout: float, attempts: int = 4) -> None:
        for attempt in range(attempts):  # transient resets are retried; a copy is idempotent
            done = subprocess.run(["scp", "-r", *self.opts, "-P", self.port, source, target],
                                  capture_output=True, text=True, timeout=timeout, check=False)
            if done.returncode == 0:
                return
            time.sleep(5 * 2 ** attempt)
        raise RunPodError(f"scp {source} failed: {done.stderr.strip()[-300:]}")

    def put(self, local: Path, remote: str, timeout: float) -> None:
        self._scp(str(local), f"root@{self.host}:{remote}", timeout)

    def get(self, remote: str, local: Path, timeout: float) -> None:
        self._scp(f"root@{self.host}:{remote}", str(local), timeout)


def ssh_endpoint(pod: dict[str, Any] | None) -> tuple[str, int] | None:
    for port in ((pod or {}).get("runtime") or {}).get("ports") or []:
        if port.get("privatePort") == 22 and port.get("isIpPublic") and port.get("type") == "tcp":
            return port["ip"], int(port["publicPort"])
    return None


def wait_for_ssh(api: RunPodApi, pod_id: str, connect: Callable[[str, int], Executor], wait_seconds: float,
                 clock: Callable[[], float], sleep: Callable[[float], None]) -> Executor:
    deadline = clock() + wait_seconds
    while True:
        endpoint = ssh_endpoint(api.pod(pod_id))
        if endpoint:
            executor = connect(*endpoint)
            try:
                if executor.run("true", timeout=30)[0] == 0:
                    return executor
            except subprocess.TimeoutExpired:
                pass
        if clock() > deadline:
            raise RunPodError(f"SSH not reachable within {wait_seconds:.0f} s")
        sleep(10)


# --- files --------------------------------------------------------------------------------

def code_tarball(repo: Path, dest: Path) -> Path:
    """Tracked and untracked-not-ignored files, minus experiments/, data/ and any .env file."""
    listed = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                            cwd=repo, capture_output=True, text=True, check=True).stdout.split("\0")
    names = sorted(n for n in listed if n and (repo / n).is_file() and not n.startswith(("experiments/", "data/"))
                   and not PurePosixPath(n).name.startswith(".env"))
    with tarfile.open(dest, "w:gz") as tar:
        for name in names:
            tar.add(repo / name, arcname=name)
    return dest


def _safe_rel(path: str) -> str:
    rel = PurePosixPath(path.rstrip("/"))
    if rel.is_absolute() or ".." in rel.parts or not rel.parts:
        raise GuardError(f"job path {path!r} must be repo-relative without '..'")
    return str(rel)


def remote_hashes(executor: Executor, remote_dir: str, paths: list[str], timeout: float) -> list[dict[str, str]]:
    quoted = " ".join(shlex.quote(p) for p in paths)
    code, out = executor.run(f"cd {shlex.quote(remote_dir)} && find {quoted} -type f -exec sha256sum {{}} +", timeout)
    if code != 0:
        raise RunPodError(f"remote hash listing failed: {out.strip()[-300:]}")
    entries = []
    for line in out.splitlines():
        digest, _, name = line.partition("  ")
        if len(digest) == 64 and name:
            entries.append({"name": name.removeprefix("./"), "sha256": digest})
    return entries


# --- launch -------------------------------------------------------------------------------

def load_job(path: Path) -> dict[str, Any]:
    job = load_config(path)
    reject_key_fields(job, str(path))
    for name in ("name", "steps", "command", "outputs"):
        if not job.get(name):
            raise GuardError(f"job config {path} lacks `{name}`")
    job["upload"] = [_safe_rel(p) for p in job.get("upload") or []]
    job["outputs"] = [_safe_rel(p) for p in job["outputs"]]
    return job


def job_bounds(config: dict[str, Any], job: dict[str, Any]) -> dict[str, Any]:
    """The config with the job's owner-approved bounds: `max_usd` lowers the per-run cap (never raises it) and
    `gpus` keeps only the named GPU ids of configs/runpod.yaml, so an approval lives in the committed job file."""
    config = copy.deepcopy(config)
    if job.get("max_usd") is not None:
        if config["caps"].get("per_run_usd") is None:
            raise GuardError("caps.per_run_usd is unset: the owner sets the caps first (O-14)")
        bound, cap = float(job["max_usd"]), float(config["caps"]["per_run_usd"])
        if bound > cap:
            raise GuardError(f"job max_usd ${bound:.2f} is above the per-run cap ${cap:.2f} (O-14)")
        config["caps"]["per_run_usd"] = bound
    if job.get("gpus"):
        listed = [g["id"] for g in config["runpod"]["gpus"]]
        unknown = [g for g in job["gpus"] if g not in listed]
        if unknown:
            raise GuardError(f"job gpus {unknown} are not in configs/runpod.yaml runpod.gpus")
        config["runpod"]["gpus"] = [g for g in config["runpod"]["gpus"] if g["id"] in job["gpus"]]
    return config


def plan(config: dict[str, Any], job: dict[str, Any], ledger: Path) -> list[tuple[dict[str, Any], float]]:
    """(gpu, estimate) for every listed GPU that passes the launch guard, cheapest first."""
    config = job_bounds(config, job)
    check_owner_gate(config)
    sps = seconds_per_step_from(job.get("pilot_run"))
    ok, refused = [], []
    for gpu in config["runpod"]["gpus"]:
        try:
            ok.append((gpu, check_launch(config, seconds_per_step=sps, steps=int(job["steps"]),
                                         hourly_usd=float(gpu["hourly_usd"]), ledger=ledger,
                                         timeout_hours=job.get("timeout_hours"))))
        except GuardError as error:
            refused.append(error)
    if not ok:
        raise refused[0]
    return ok


def _deploy(api: RunPodApi, candidates: list[tuple[dict[str, Any], float]], rp: dict[str, Any], record: dict[str, Any],
            public_key: str, ctx: RunContext, clock: Callable[[], float]) -> tuple[Any, ...]:
    """One pass over the allowed GPUs, cheapest first: (pod_id, gpu, estimate, hourly, t0), pod_id None if no stock."""
    for gpu, estimate in candidates:
        spec = {"cloudType": Enum(gpu.get("cloud") or rp.get("cloud_type", "COMMUNITY")), "gpuCount": 1, "volumeInGb": 0,
                "containerDiskInGb": int(rp.get("container_disk_gb", 40)), "minVcpuCount": int(rp.get("min_vcpu", 2)),
                "minMemoryInGb": int(rp.get("min_memory_gb", 15)),
                "gpuTypeId": gpu["id"], "name": record["run_id"], "imageName": rp["image"], "dockerArgs": "",
                "ports": "22/tcp", "supportPublicIp": True, "startSsh": True,
                "env": [{"key": "PUBLIC_KEY", "value": public_key}]}
        try:
            pod = api.deploy(spec)
        except RunPodError as error:
            ctx.log(f"deploy {gpu['id']} refused: {error}")
            continue
        hourly = float(pod.get("costPerHr") or gpu["hourly_usd"])
        ctx.log(f"pod {pod['id']} on {gpu['id']} at ${hourly}/h; pre-estimate ${estimate:.4f}")
        return pod["id"], gpu, estimate, hourly, clock()
    return None, None, None, None, None


def _sigterm(*_: Any) -> None:
    raise KeyboardInterrupt("SIGTERM")


def launch(job_path: Path, config_path: Path, *, api: RunPodApi, connect: Callable[[str, int], Executor] | None = None,
           experiments_root: Path | None = None, repo: Path = REPO_ROOT, secret: str | None = None,
           clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep,
           retries: int = 0, retry_wait_seconds: float = 600) -> Path:
    """Run one job on one pod. Returns the run folder. Raises after teardown if any step failed.
    `retries`: extra passes over the GPU list, `retry_wait_seconds` apart, when no listed GPU is in stock."""
    config, job = load_runpod_config(config_path), load_job(job_path)
    if "approved_by" in job and not job["approved_by"]:
        raise GuardError(f"owner approval missing: {job_path} declares approved_by but it is empty; the owner fills "
                         "it in after reviewing the --dry-run pre-estimate (E04-REQ-27, INV-24)")
    ledger = ledger_path(config)
    candidates = plan(config, job, ledger)
    config = job_bounds(config, job)   # the job's max_usd and gpus also bound the timeout and the self-destruct
    rp, caps = config["runpod"], config["caps"]
    public_key_file = Path(rp["ssh_public_key"]).expanduser()
    if not public_key_file.is_file():
        raise GuardError(f"SSH public key {public_key_file} not found")
    public_key = public_key_file.read_text().strip()
    private_key = Path(rp["ssh_private_key"]).expanduser()
    connect = connect or (lambda host, port: Ssh(host, port, private_key))
    remote = rp.get("remote_dir", "/workspace/sr")
    sps = seconds_per_step_from(job["pilot_run"])

    ctx = RunContext.start(experiments_root=experiments_root or REPO_ROOT / "experiments", capability="compute",
                           name=f"runpod-{job['name']}", seed=int(job.get("seed", 13)),
                           config={"runpod": config, "job": job}, config_file=str(job_path), tracker="none", repo=repo)
    run_dir, record = ctx.run_dir, ctx.record
    (run_dir / "upload").mkdir(parents=True)
    files = [(code_tarball(repo, run_dir / "upload" / CODE_TAR), CODE_TAR)] + [(repo / p, p) for p in job["upload"]]
    uploads = [{"name": name, "sha256": sha256_file(local)} for local, name in files]
    (run_dir / "upload" / UPLOAD_MANIFEST).write_text(json.dumps({"files": uploads}, indent=2))
    record.update(uploads=uploads, pulled_files=[], job_returncode=None, failure=None,
                  seconds_per_step=sps, pilot_run=job["pilot_run"])

    pod_id = gpu = estimate = hourly = t0 = None
    failure: BaseException | None = None
    old_handler = signal.signal(signal.SIGTERM, _sigterm)
    try:
        for attempt in range(retries + 1):
            if attempt:
                ctx.log(f"no listed GPU in stock, retry {attempt}/{retries} in {retry_wait_seconds:.0f} s")
                sleep(retry_wait_seconds)
            pod_id, gpu, estimate, hourly, t0 = _deploy(api, candidates, rp, record, public_key, ctx, clock)
            if pod_id is not None:
                break
        if pod_id is None:
            raise RunPodError("no listed GPU could be deployed")
        if hourly > float(gpu["hourly_usd"]):   # actual price above the list price: re-check both caps
            estimate = check_launch(config, seconds_per_step=sps, steps=int(job["steps"]), hourly_usd=hourly,
                                    ledger=ledger, timeout_hours=job.get("timeout_hours"))

        compute_hours = int(job["steps"]) * sps / 3600
        cap_hours = (float(caps["per_run_usd"]) - float(caps.get("setup_overhead_usd") or 0)) / hourly
        timeout_h = min(float(job.get("timeout_hours") or TIMEOUT_MARGIN * compute_hours), cap_hours)
        record["timeout_hours"] = round(timeout_h, 4)

        executor = wait_for_ssh(api, pod_id, connect, float(rp.get("ssh_wait_seconds", 900)), clock, sleep)
        ctx.log("ssh reachable")
        # Second line of defence if this process dies: the pod removes itself at the money bound.
        life_s = int(min(cap_hours, timeout_h + 2.0) * 3600)
        record["self_destruct_seconds"] = life_s
        # runpodctl on the pod has no API key, and the account key never goes to a pod: stop the container instead.
        executor.run(f"nohup sh -c 'sleep {life_s}; kill -TERM 1; sleep 30; kill -KILL 1' >/dev/null 2>&1 &",
                     timeout=30)
        ctx.log(f"self-destruct armed: container stops itself after {life_s} s")
        executor.run(f"mkdir -p {shlex.quote(remote)}", timeout=60)
        executor.put(files[0][0], f"{remote}/{CODE_TAR}", timeout=600)
        executor.run(f"cd {shlex.quote(remote)} && tar xzf {CODE_TAR}", timeout=300)
        for local, name in files[1:]:
            executor.run(f"mkdir -p {shlex.quote(str(PurePosixPath(remote, name).parent))}", timeout=60)
            executor.put(local, f"{remote}/{name}", timeout=1800)
        executor.put(run_dir / "upload" / UPLOAD_MANIFEST, f"{remote}/{UPLOAD_MANIFEST}", timeout=60)
        on_pod = {e["name"]: e["sha256"] for e in remote_hashes(executor, remote, [n for _, n in files], 600)}
        for entry in uploads:   # E03-REQ-34 at the runner: stop before the job runs
            if on_pod.get(entry["name"]) != entry["sha256"]:
                raise GuardError(f"upload hash check: {entry['name']} differs on the pod")
        ctx.log("uploads verified")

        script = f"cd {shlex.quote(remote)} && export SR_UPLOAD_MANIFEST={remote}/{UPLOAD_MANIFEST} && {job['command']}"
        try:
            code, out = executor.run(f"bash -lc {shlex.quote(script)}", timeout=timeout_h * 3600)
        except subprocess.TimeoutExpired:
            code, out = None, f"job hit the hard timeout of {timeout_h:.3f} h"
            failure = TimeoutError(out)
        (run_dir / "job.log").write_text(out)
        record["job_returncode"] = code
        if code not in (0, None):
            failure = RuntimeError(f"job command exited with {code}")
        ctx.log(f"job finished: returncode {code}")

        listed = remote_hashes(executor, remote, job["outputs"], 600)   # pull back, also after a failed job
        (run_dir / "pod").mkdir()
        for out_path in job["outputs"]:
            (run_dir / "pod" / out_path).parent.mkdir(parents=True, exist_ok=True)
            executor.get(f"{remote}/{out_path}", run_dir / "pod" / out_path, timeout=1800)
        verify_files(listed, run_dir / "pod")
        record["pulled_files"] = listed
        ctx.log(f"pulled back {len(listed)} files, hashes verified")
    except BaseException as error:  # noqa: BLE001 - recorded, then re-raised after teardown
        failure = failure or error
    finally:
        terminated = _teardown(api, pod_id, record["run_id"], ctx, sleep)
        signal.signal(signal.SIGTERM, old_handler)
        (run_dir / "upload" / CODE_TAR).unlink(missing_ok=True)   # keep only its hash; never commit code tarballs
        if not terminated:
            failure = failure or RuntimeError("pod may still be billing: run terminate-all --yes")
        pod_hours = (clock() - t0) / 3600 if t0 is not None else 0.0
        cost = round(pod_hours * hourly, 4) if hourly else 0.0
        if pod_id is not None:
            append_spend(ledger, {"run_id": record["run_id"], "pod_id": pod_id, "gpu_type": gpu["id"],
                                  "pod_hours": round(pod_hours, 4), "hourly_price_usd": hourly, "cost_usd": cost})
        record["compute"] = {
            "provider": "runpod", "pod_id": pod_id, "gpu_type": gpu["id"] if pod_id else None,
            "pod_hours": round(pod_hours, 4), "hourly_price_usd": hourly, "cost_usd": cost,
            "pre_estimate_usd": round(estimate, 2) if estimate is not None else None,
            "pod_terminated": terminated, "volume_deleted": True, "network_volume": None,
            "note": "container disk only; no network volume is created, so volume_deleted is true by construction",
        }
        if failure is not None:
            record["failure"] = f"{type(failure).__name__}: {failure}"
        ctx.finish(outcome="failed" if failure is not None or not terminated else "success")
        if secret:
            check_no_secret([run_dir], secret)
    if failure is not None:
        raise failure
    return run_dir


def _teardown(api: RunPodApi, pod_id: str | None, run_name: str, ctx: RunContext,
              sleep: Callable[[float], None]) -> bool:
    """Terminate the pod (or any pod carrying this run's name) and confirm it is gone."""
    for attempt in range(3):
        try:
            pods = api.myself()["pods"] or []
            targets = [p["id"] for p in pods if p["id"] == pod_id or p.get("name") == run_name]
            if not targets:
                ctx.log("teardown: no pod left for this run")
                return True
            for target in targets:
                api.terminate(target)
                ctx.log(f"terminated pod {target}")
        except Exception as error:  # noqa: BLE001 - retry, then report loudly
            ctx.log(f"teardown attempt {attempt + 1} failed: {error}")
        sleep(5)
    print("!! POD MAY STILL BE BILLING: run `python -m substituterank.compute.runpod terminate-all --yes`",
          file=sys.stderr)
    return False


# --- CLI ----------------------------------------------------------------------------------

def main(argv: list[str] | None = None, api: RunPodApi | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=REPO_ROOT / "configs" / "runpod.yaml")
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("launch", help="run one job on one pod")
    run.add_argument("--job", type=Path, required=True)
    run.add_argument("--experiments", type=Path, default=REPO_ROOT / "experiments")
    run.add_argument("--dry-run", action="store_true", help="guard check and estimate only; no API call")
    run.add_argument("--retries", type=int, default=0, help="extra passes over the GPU list when none is in stock")
    run.add_argument("--retry-wait", type=float, default=600, help="seconds between those passes")
    sub.add_parser("status", help="balance, spend and pods (read-only)")
    kill = sub.add_parser("terminate-all", help="emergency: terminate every pod on the account")
    kill.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)
    config = load_runpod_config(args.config)

    if args.cmd == "launch" and args.dry_run:
        job = load_job(args.job)
        bounded = job_bounds(config, job)
        sps = seconds_per_step_from(job.get("pilot_run"))
        setup = float(bounded["caps"].get("setup_overhead_usd") or 0)
        for gpu, estimate in plan(config, job, ledger_path(config)):
            worst = min(worst_case_usd(sps, int(job["steps"]), float(gpu["hourly_usd"]), setup, job.get("timeout_hours")),
                        float(bounded["caps"]["per_run_usd"]))   # the launch clamps the timeout to the per-run cap
            print(f"allowed: {gpu['id']} at ${gpu['hourly_usd']}/h, pre-estimate ${estimate:.4f}, "
                  f"worst case ${worst:.4f} at the timeout")
        if "approved_by" in job and not job["approved_by"]:
            print("approval: missing; launch is refused until the owner sets approved_by in the job")
        return 0
    key = load_runpod_key()
    api = api or RunPodApi(GraphQL(key, config["runpod"].get("endpoint", "https://api.runpod.io/graphql")))
    if args.cmd == "launch":
        run_dir = launch(args.job, args.config, api=api, experiments_root=args.experiments, secret=key,
                         retries=args.retries, retry_wait_seconds=args.retry_wait)
        print(f"run record: {run_dir / 'run.json'}")
    elif args.cmd == "status":
        me = api.myself()
        spent = spent_usd(ledger_path(config))
        print(f"balance ${me['clientBalance']}, spend/h ${me['currentSpendPerHr']}, "
              f"ledger spent ${spent:.4f} of ${config['caps']['project_usd']} project cap")
        for pod in me["pods"] or []:
            print(f"pod {pod['id']} {pod.get('name')} {pod.get('desiredStatus')} ${pod.get('costPerHr')}/h")
    else:
        if not args.yes:
            print("refusing without --yes", file=sys.stderr)
            return 2
        for pod in api.myself()["pods"] or []:
            api.terminate(pod["id"])
            print(f"terminated {pod['id']}")
        left = api.myself()["pods"] or []
        print(f"pods left: {len(left)}")
        return 0 if not left else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
