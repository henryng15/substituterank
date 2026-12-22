"""E04-REQ-61, REQ-62, REQ-64: the report builder's rules for Head 2 rows (gate, CI-runnable on hand-made rows)."""

from __future__ import annotations

import pytest

from substituterank.evaluation.report import ReportError
from substituterank.evaluation.teacher_report import check_head2_ablation, check_head2_row

pytestmark = pytest.mark.gate

FREEZE_SHA = "c" * 64
WEAK = "data/processed/constraint_training/rules-v0.jsonl"
ROW = {"system_id": "B5", "gold_source": FREEZE_SHA, "accuracy": 0.6, "false_eligibility_rate": 0.1,
       "unknown_detection_rate": 0.5, "ndcg@10": 0.79, "suitable@10": 0.4}


def test_head2_quality_against_challenge_set_accepted():
    check_head2_row(ROW, FREEZE_SHA)
    check_head2_ablation([ROW])


def test_head2_quality_on_weak_labels_rejected():
    with pytest.raises(ReportError, match=f"gold source '{WEAK}'"):
        check_head2_row({**ROW, "gold_source": WEAK}, FREEZE_SHA)


def test_head2_ablation_requires_counter_metrics():
    row = {k: v for k, v in ROW.items() if k != "unknown_detection_rate"}
    with pytest.raises(ReportError, match="unknown_detection_rate"):
        check_head2_ablation([ROW, row])
