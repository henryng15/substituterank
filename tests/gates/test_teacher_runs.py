"""E04-REQ-28, 30, 31, 32, 37, 49: the real B4 run folders (gate, needs_data, slow); each skips until its runs exist.
`check_freeze_record` is shared with tests/integration/test_teacher_report.py."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.common.config import load_config
from substituterank.compute.guard import GuardError, check_runpod_record, find_secret, load_runpod_key
from substituterank.evaluation.teacher_report import serving_version
from substituterank.models.multitask_ranker import teacher_mismatch
from substituterank.retrieval.manifests import read_manifest, sha256_file
from substituterank.training.teacher_selection import CHOICE_KEYS, check_selection_reason
from tests.conftest import REPO_ROOT

pytestmark = [pytest.mark.gate, pytest.mark.needs_data, pytest.mark.slow]

EXP = REPO_ROOT / "experiments"
CFG = REPO_ROOT / "configs" / "b4_eval.yaml"


def _records(pattern: str) -> list[tuple[Path, dict]]:
    return [(p.parent, json.loads(p.read_text())) for p in sorted(EXP.glob(f"{pattern}/run.json"))]


def _pod_runs() -> list[tuple[Path, dict]]:
    runs = _records("*-compute-runpod-teacher-*")
    if not runs:
        pytest.skip("no teacher pod run yet")
    return runs


def check_freeze_record(record: dict, models_dir: Path, cfg: dict) -> None:
    art = models_dir / record["artifact_id"]
    assert record["manifest_sha256"] == sha256_file(art / "MANIFEST.json")
    check_selection_reason(record["selection_reason"])
    manifest = read_manifest(art)
    assert teacher_mismatch(art, manifest, serving_version(cfg, manifest)) is None   # AD-9


def test_b4_ladder_order():
    full = [r for _, r in _records("**/*-reranker-teacher-*") if r.get("rung") == "full" and r["outcome"] != "failed"]
    if not full:
        pytest.skip("no full teacher run yet")
    teacher = [r for _, r in _records("**/*-reranker-teacher-*") if r.get("rung")]
    for f in full:
        stage = [r for r in teacher if r["heads"] == f["heads"]]
        first = {rung: min((r["started_at"] for r in stage if r["rung"] == rung), default=None)
                 for rung in ("smoke", "pilot")}
        assert None not in first.values(), f"stage {f['heads']} lacks a smoke or pilot record"
        assert first["smoke"] < first["pilot"] < f["started_at"]


def test_b4_pod_records_have_cost_fields():
    for _, record in _pod_runs():
        check_runpod_record(record)   # every cost field non-null, pod terminated, volume deleted


def test_b4_pods_shut_down_and_results_pulled():
    for run, record in _pod_runs():
        assert record["compute"]["pod_terminated"] is True and record["compute"]["volume_deleted"] is True
        assert (run / "run.json").is_file()
        if record["outcome"] == "success" and "-compute-runpod-teacher-cache-" not in run.name:
            inner = [p.parent for p in (run / "pod" / "experiments").glob("*-reranker-teacher-*/run.json")
                     if json.loads(p.read_text()).get("selected_checkpoint")]
            assert inner, f"{run.name}: no teacher run with a selected checkpoint was pulled back"
            for r in inner:
                rec = json.loads((r / "run.json").read_text())
                assert (r / "MANIFEST.json").is_file() or (
                    run / "pod" / "models" / rec["model_artifact_id"] / "MANIFEST.json").is_file()


def test_runpod_key_absent_from_outputs():
    try:
        key = load_runpod_key()
    except GuardError:
        pytest.skip("RUNPOD_API_KEY is not available here")
    roots = [run for run, _ in _pod_runs()] + [REPO_ROOT / "docs"]
    assert find_secret(roots, key) == []


def test_b4_choices_cite_validation_only():
    full = [r for _, r in _records("**/*-reranker-teacher-*") if r.get("rung") == "full" and r["outcome"] != "failed"]
    if not full:
        pytest.skip("no full teacher run yet")
    for f in full:
        choices = (f.get("plan") or {}).get("choices") or {}
        assert set(CHOICE_KEYS) <= set(choices)
        for entry in choices.values():
            check_selection_reason(entry["reason"])
        check_selection_reason(f["selection_reason"])   # the checkpoint
    for _, pool in _records("**/*-eval-b4-pool-validation-*"):
        check_selection_reason(pool["selection_reason"])  # rerank_k
    ledger = EXP / "frozen-openings.jsonl"   # INV-3: test splits open once, in S6, after the B4 runs
    openings = [json.loads(x) for x in ledger.read_text().splitlines() if x.strip()] if ledger.is_file() else []
    last = max(f["ended_at"] for f in full)[:19]
    assert not [o for o in openings if o["time"][:19] <= last] and not any(f.get("frozen_openings") for f in full)


def test_b4_freeze_record_complete():
    frozen = _records("*-reranker-b4-freeze-*")
    if not frozen:
        pytest.skip("B4 not frozen yet (teacher_report freeze)")
    cfg = load_config(CFG)
    check_freeze_record(frozen[-1][1], REPO_ROOT / "models", cfg)
