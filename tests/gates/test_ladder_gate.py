"""E03-REQ-36: a full-rung run needs a pilot that improved or a linked error analysis."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.compute.guard import GuardError, check_ladder

pytestmark = pytest.mark.gate


def _pilot(root: Path, run_id: str, **record) -> str:
    (root / run_id).mkdir(parents=True)
    (root / run_id / "run.json").write_text(json.dumps(record))
    return run_id


def test_full_rung_requires_pilot_gain_or_analysis(tmp_path: Path):
    exp = tmp_path / "experiments"
    analysis = tmp_path / "docs" / "b2-pilot-error-analysis.md"
    analysis.parent.mkdir()
    analysis.write_text("why the pilot was negative\n")
    flat = _pilot(exp, "flat", outcome="flat")
    improved = _pilot(exp, "improved", outcome="improved")
    negative = _pilot(exp, "negative", outcome="negative", error_analysis=str(analysis))
    with pytest.raises(GuardError, match="flat"):                            # (a)
        check_ladder({"rung": "full", "pilot_run_id": flat}, exp)
    check_ladder({"rung": "full", "pilot_run_id": improved}, exp)             # (b)
    check_ladder({"rung": "full", "pilot_run_id": negative}, exp)             # (c)
    with pytest.raises(GuardError, match="no pilot_run_id"):                 # (d)
        check_ladder({"rung": "full"}, exp)
    missing = _pilot(exp, "gone", outcome="negative", error_analysis="docs/nowhere.md")
    with pytest.raises(GuardError, match="error_analysis"):
        check_ladder({"rung": "full", "pilot_run_id": missing}, exp)
    check_ladder({"rung": "pilot"}, exp)                                      # only the full rung is gated
