"""E06-REQ-35, REQ-36 (INV-24): the distillation pod jobs launch only with approval and a pre-estimate inside
the caps, and a pod run record needs every cost field. The E03 story 3.2 guard enforces both."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.compute.guard import GuardError, check_runpod_record
from tests.conftest import REPO_ROOT
from tests.gates.test_runpod_guard import FakeGql, FakeSsh, _launch, _pilot, _setup

pytestmark = pytest.mark.gate

JOBS = [REPO_ROOT / "configs" / "jobs" / "teacher-cache.yaml", REPO_ROOT / "configs" / "jobs" / "student-ce.yaml"]


@pytest.mark.parametrize("job_file", JOBS, ids=lambda p: p.stem)
def test_pod_launch_requires_approval_and_cap(tmp_path: Path, monkeypatch, job_file: Path):
    repo, cfg_path, _ = _setup(tmp_path, monkeypatch)
    shipped = yaml.safe_load(job_file.read_text())
    shipped["pilot_run"] = None  # the no-pre-estimate case; a shipped job may already name its measured smoke
    base_cfg = yaml.safe_load(cfg_path.read_text())
    gql = FakeGql()
    cases = [(lambda c, j: None, "pre-estimate"),                                    # as shipped
             (lambda c, j: (j.update(pilot_run=str(_pilot(tmp_path))), c["runpod"].pop("account_confirmed")),
              "O-13"),                                                                # no approval record
             (lambda c, j: (j.update(pilot_run=str(_pilot(tmp_path))), c["caps"].update(per_run_usd=None)), "O-14"),
             (lambda c, j: (j.update(pilot_run=str(_pilot(tmp_path))), c["caps"].update(per_run_usd=0.01)),
              "per-run cap")]                                                         # estimate above the cap
    for change, match in cases:
        c, j = json.loads(json.dumps(base_cfg)), json.loads(json.dumps(shipped))
        change(c, j)
        (tmp_path / "c.yaml").write_text(yaml.safe_dump(c))
        (tmp_path / "j.yaml").write_text(yaml.safe_dump(j))
        with pytest.raises(GuardError, match=match):
            _launch(tmp_path, repo, tmp_path / "c.yaml", tmp_path / "j.yaml", gql, FakeSsh())
    assert gql.calls == []


def test_pod_cost_record_fields():
    compute = {"provider": "runpod", "gpu_type": "NVIDIA RTX A5000", "pod_hours": 0.5, "hourly_price_usd": 0.16,
               "cost_usd": 0.08, "pre_estimate_usd": 1.2, "pod_terminated": True, "volume_deleted": True}
    check_runpod_record({"compute": compute})
    missing = {k: v for k, v in compute.items() if k != "volume_deleted"}
    with pytest.raises(GuardError, match="volume_deleted"):
        check_runpod_record({"compute": missing})
