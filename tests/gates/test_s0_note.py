"""S0 note gate: E01-REQ-20 … 22 and E01-REQ-31 … 35.

The fixture note runs in CI. The real note at docs/environment/s0-feasibility.md runs the
same checks under `needs_data`.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.data_processing import s0_note
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.gate

FIXTURE = REPO_ROOT / "tests" / "fixtures" / "s0_note"
PYPROJECT = REPO_ROOT / "pyproject.toml"
REAL_NOTE = REPO_ROOT / "docs" / "environment" / "s0-feasibility.md"


@pytest.fixture
def note() -> str:
    return (FIXTURE / "s0-feasibility.md").read_text()


def test_python_pin_recorded(note):
    assert s0_note.check_python_pin(note, PYPROJECT) == []
    broken = note.replace("| Python pin | >=3.12,<3.13 |", "| Python pin | 3.11 |")
    assert any("Python pin" in e for e in s0_note.check_python_pin(broken, PYPROJECT))


def test_license_table_complete(note):
    assert s0_note.check_licenses(note) == []
    rows = note.splitlines()
    missing = "\n".join(r for r in rows if not r.startswith("| WDC-PAVE"))
    assert any("WDC-PAVE" in e for e in s0_note.check_licenses(missing))


def test_unconfirmed_license_blocks_download(note):
    assert s0_note.check_unconfirmed_blocks_download(note) == []
    allowed = note.replace("| unconfirmed | blocked |\n| WDC", "| unconfirmed | allowed |\n| WDC", 1)
    errors = s0_note.check_unconfirmed_blocks_download(allowed)
    assert len(errors) == 1 and "MAVE" in errors[0]


def test_pilot_budget_row(note):
    assert s0_note.check_pilot_budget(note) == []
    measured_without_run = note.replace("÷ 3600 | TARGET_ONLY |", "÷ 3600 | 0.4 s |")
    assert s0_note.check_pilot_budget(measured_without_run)


def test_latency_budget_recorded(note):
    assert s0_note.check_latency_budget(note) == []
    confirmed = note.replace("| 200 ms p95 | 20261221-120000-data-hardware-probe-s13 | TARGET_ONLY |",
                             "| 200 ms p95 | 20261221-120000-data-hardware-probe-s13 | owner-confirmed 2026-12-22 |")
    assert s0_note.check_latency_budget(confirmed) == []
    no_hw = note.replace("| 200 ms p95 | 20261221-120000-data-hardware-probe-s13 |", "| 200 ms p95 |  |")
    assert any("hardware" in e for e in s0_note.check_latency_budget(no_hw))


def test_compute_decision_recorded(note):
    assert s0_note.check_compute(note) == []
    assert any("D-013" in e for e in s0_note.check_compute(note.replace("D-013", "D-0XX")))


def test_no_open_decision_blocks_s1(note):
    assert s0_note.check_s1_decisions(note) == []
    open_o9 = note.replace("| O-09 | Local MLflow (D-017) |", "| O-09 | open |")
    errors = s0_note.check_s1_decisions(open_o9)
    assert len(errors) == 1 and "O-09" in errors[0]


def test_every_number_cites_run_id(note):
    experiments = FIXTURE / "experiments"
    assert s0_note.check_run_ids(note, experiments) == []
    missing = note.replace("| 5 | 29,844 | -29,839 | 20261221-120500-data-s0-profile-s13 |",
                           "| 5 | 29,844 | -29,839 |  |")
    errors = s0_note.check_run_ids(missing, experiments)
    assert len(errors) == 1 and "reduced" in errors[0]


@pytest.mark.needs_data
def test_real_note_passes_every_gate():
    if not REAL_NOTE.exists():
        pytest.skip("real S0 note not written yet")
    errors = s0_note.check_all(REAL_NOTE.read_text(), PYPROJECT, REPO_ROOT / "experiments")
    assert errors == []
