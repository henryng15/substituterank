"""Run records store a command that reruns as written: `python -m <real module>`, never `python -m __main__`."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"


def test_no_command_recorded_with_dunder_name():
    offenders = [str(p.relative_to(SRC)) for p in SRC.rglob("*.py") if '"-m", __name__' in p.read_text()]
    assert offenders == []


def test_spec_name_is_the_module_under_dash_m():
    probe = "import substituterank.common.run_record as m; print(m.__spec__.name)"
    name = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, check=True).stdout.strip()
    assert name == "substituterank.common.run_record"
