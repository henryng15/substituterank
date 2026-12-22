"""E06-REQ-65 (SC-9): the cascade loads a learned router only after a recorded threshold-router shortfall."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.inference.pipeline import cascade_settings
from substituterank.ranking.router import RouterRefused, check_router

pytestmark = pytest.mark.gate

LEARNED = {"router": "learned", "signal": "entropy", "threshold": 1.0}


def test_learned_router_needs_shortfall(tmp_path: Path):
    for cfg in (LEARNED, {**LEARNED, "shortfall_report": str(tmp_path / "missing.json")}):
        with pytest.raises(RouterRefused, match="needs a recorded threshold-router shortfall"):
            cascade_settings(cfg, None)                  # the pipeline's startup path
    clean = tmp_path / "select.json"
    clean.write_text(json.dumps({"threshold_shortfall": None}))   # a select run that met the target
    with pytest.raises(RouterRefused, match="needs a recorded threshold-router shortfall"):
        check_router({**LEARNED, "shortfall_report": str(clean)})
    short = tmp_path / "short.json"
    short.write_text(json.dumps({"threshold_shortfall": {"retention": {"gap": 0.05}}}))
    with pytest.raises(RouterRefused, match="unsupported"):  # gate passed; the learned router itself is not built
        check_router({**LEARNED, "shortfall_report": str(short)})
    check_router({"router": "threshold", "signal": "margin", "threshold": 0.1})
