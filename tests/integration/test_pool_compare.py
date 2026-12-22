"""pool_compare: paired P-B comparisons of stored runs across candidate pools (2026-12-22 B0 + B3 request)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from substituterank.evaluation import pool_compare as pc
from substituterank.evaluation.report import ReportError

pytestmark = [pytest.mark.integration, pytest.mark.fixture]


def _runs(s1_bench: Path, root: Path) -> dict[str, str]:
    """Copies of the fixture's B1 and B0 runs under `root`, the experiments root provenance checks read."""
    out = {}
    for s in ("B1", "B0"):
        src = next(s1_bench.parent.glob(f"*-eval-{s.lower()}-validation-s13"))
        if not (root / src.name).exists():
            shutil.copytree(src, root / src.name)
        out[s] = str(root / src.name)
    return out


def _cfg(s1_workspace: Path, tmp_path: Path, runs: dict[str, str], **extra) -> Path:
    base = yaml.safe_load(s1_workspace.read_text())
    cfg = {"name": "pool-test", "seed": 13, "data_config": base["data_config"],
           "evaluation_config": base["evaluation_config"], "question": "fixture", "label_sets": {"es": ["E", "S"]},
           "runs": runs, "pairs": [["B1", "B0"]], "limitations": ["fixture"], **extra}
    path = tmp_path / "pool.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path


def test_pool_compare_matches_the_benchmark_deltas(s1_workspace: Path, s1_bench: Path, tmp_path: Path):
    run = pc.compare(_cfg(s1_workspace, tmp_path, _runs(s1_bench, tmp_path / "experiments")), tmp_path / "experiments")
    mine = json.loads((run / "metrics.json").read_text())["P-B/es"]["comparisons"]
    bench = json.loads((s1_bench / "metrics.json").read_text())["P-B/es"]["comparisons"]
    assert {c["metric"]: c["delta"] for c in mine} == pytest.approx({c["metric"]: c["delta"] for c in bench})
    record = json.loads((run / "run.json").read_text())
    assert set(record["runtime"]) == {"B1", "B0"} and record["splits_read"] == ["validation"]
    assert all(r["wall_seconds"] is not None for r in record["runtime"].values())


def test_pool_compare_refuses_another_query_set(s1_workspace: Path, s1_bench: Path, tmp_path: Path):
    runs = _runs(s1_bench, tmp_path / "experiments")
    short = tmp_path / "short"
    (short / "per_query").mkdir(parents=True)
    src = Path(runs["B0"])
    (short / "run.json").write_text((src / "run.json").read_text())
    lines = (src / "per_query" / "P-B-validation.jsonl").read_text().splitlines()
    (short / "per_query" / "P-B-validation.jsonl").write_text("\n".join(lines[:-1]) + "\n")
    with pytest.raises(ReportError, match="different query sets"):
        pc.compare(_cfg(s1_workspace, tmp_path, {**runs, "B0": str(short)}), tmp_path / "experiments")


def test_pool_compare_refuses_test_and_unset_runs(s1_workspace: Path, s1_bench: Path, tmp_path: Path):
    exp = tmp_path / "experiments"
    with pytest.raises(ReportError, match="validation only"):
        pc.compare(_cfg(s1_workspace, tmp_path, _runs(s1_bench, exp), split="test"), exp)
    with pytest.raises(ReportError, match="not set"):
        pc.compare(_cfg(s1_workspace, tmp_path, {**_runs(s1_bench, exp), "B0": None}), exp)
