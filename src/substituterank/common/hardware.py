"""S0 hardware probe (E01-REQ-17 … E01-REQ-19).

Usage: python -m substituterank.common.hardware [--experiments experiments] [--print-only]
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any


def _cpu_model() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def _ram_gb() -> float | None:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return round(int(line.split()[1]) / 1024**2, 1)
    except OSError:
        pass
    return None


def host_facts(path: Path = Path(".")) -> dict[str, Any]:
    return {
        "cpu_model": _cpu_model(),
        "logical_cpus": os.cpu_count(),
        "ram_gb": _ram_gb(),
        "free_disk_gb": round(shutil.disk_usage(path).free / 1024**3, 1),
        "os": platform.system(),
        "kernel": platform.release(),
        "python_version": platform.python_version(),
    }


def probe(host_facts: Callable[[], dict[str, Any]] = host_facts,
          which: Callable[[str], str | None] = shutil.which,
          run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> dict[str, Any]:
    record = dict(host_facts())
    record["wsl"] = "microsoft" in str(record.get("kernel", "")).lower()
    nvidia_smi = which("nvidia-smi")
    record["gpu"], record["gpu_passthrough"] = None, "no GPU visible"
    if nvidia_smi:
        result = run([nvidia_smi, "--query-gpu=name,memory.total", "--format=csv,noheader"],
                     capture_output=True, text=True, check=False)
        line = result.stdout.strip().splitlines()[0] if result.returncode == 0 and result.stdout.strip() else ""
        if line:
            name, memory = (part.strip() for part in line.split(",", 1))
            record["gpu"] = {"name": name, "vram_mib": int(memory.split()[0])}
            record["gpu_passthrough"] = "visible"
    return record


def main(argv: list[str] | None = None, which: Callable[[str], str | None] = shutil.which) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiments", default="experiments")
    parser.add_argument("--seed", type=int, default=13)
    parser.add_argument("--print-only", action="store_true", help="print the probe without a run record")
    args = parser.parse_args(argv)
    record = probe(which=which)
    print(json.dumps(record, indent=2))
    if args.print_only:
        return 0
    from substituterank.common.run_record import RunContext

    ctx = RunContext.start(experiments_root=Path(args.experiments), capability="data",
                           name="hardware-probe", seed=args.seed, config={"seed": args.seed},
                           config_file=None, command=[sys.executable, "-m", __spec__.name, *(argv or [])],
                           hardware=record)
    ctx.log(f"gpu_passthrough={record['gpu_passthrough']}")
    run_dir = ctx.finish(outcome="success", metrics={"hardware": record})
    print(f"run record: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
