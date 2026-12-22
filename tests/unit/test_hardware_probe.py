"""E01-REQ-17 … E01-REQ-19: S0 hardware probe. Host values below are fake test inputs."""

from __future__ import annotations

import subprocess

import pytest

from substituterank.common import hardware

pytestmark = pytest.mark.unit

FAKE_HOST = {
    "cpu_model": "AMD Ryzen 7 5800H",
    "logical_cpus": 16,
    "ram_gb": 19.0,
    "free_disk_gb": 827.0,
    "os": "Linux",
    "kernel": "6.18.58.1-microsoft-standard-WSL2",
    "python_version": "3.13.13",
}


def test_probe_records_host_fields():
    record = hardware.probe(host_facts=lambda: dict(FAKE_HOST), which=lambda _: None)
    for key, value in FAKE_HOST.items():
        assert record[key] == value, key


def test_probe_records_visible_gpu():
    def fake_run(cmd, **kwargs):
        assert cmd[:2] == ["/usr/bin/nvidia-smi", "--query-gpu=name,memory.total"]
        return subprocess.CompletedProcess(cmd, 0, stdout="NVIDIA GeForce RTX 3060, 12288 MiB\n", stderr="")

    record = hardware.probe(
        host_facts=lambda: dict(FAKE_HOST), which=lambda _: "/usr/bin/nvidia-smi", run=fake_run
    )
    assert record["gpu"] == {"name": "NVIDIA GeForce RTX 3060", "vram_mib": 12288}
    assert record["gpu_passthrough"] == "visible"


def test_probe_without_nvidia_smi(capsys):
    record = hardware.probe(host_facts=lambda: dict(FAKE_HOST), which=lambda _: None)
    assert record["gpu"] is None
    assert record["gpu_passthrough"] == "no GPU visible"
    assert hardware.main(["--print-only"], which=lambda _: None) == 0
    assert "no GPU visible" in capsys.readouterr().out
