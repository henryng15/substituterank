"""OKR-9 readings for E06 story 2: retention (P-A) and speed-up (P-F) with their D-019 verdicts.

Retention is mean student nDCG@10 ÷ mean teacher nDCG@10 over the same validation queries, with a paired
bootstrap 95% CI of the ratio (E06-REQ-37). Speed-up is teacher p95 ÷ student p95 from two P-F trace summaries
of one hardware record (REQ-38, REQ-39); the traces themselves come from the story 1 harness on the local CPU.
A threshold missing from config gives the verdict `threshold_unset` (REQ-40).
"""

from __future__ import annotations

from typing import Any

import numpy as np

from substituterank.evaluation.bootstrap import resample_query_ids
from substituterank.evaluation.ranking import evaluate_ranking

THRESHOLD_UNSET = "threshold_unset"
HARDWARE_MISMATCH = "hardware_mismatch"


class SpeedupRefused(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


def okr9_thresholds(cfg: dict[str, Any]) -> tuple[float | None, float | None]:
    """(retention_threshold, speedup_threshold) from the `okr9` config section; None where absent."""
    section = cfg.get("okr9") or {}
    return section.get("retention_threshold"), section.get("speedup_threshold")


def verdict(value: float, threshold: float | None) -> str:
    return THRESHOLD_UNSET if threshold is None else "met" if value >= threshold else "not_met"


def per_query_ndcg(lines: list[dict[str, Any]], judged: dict[str, dict[str, str]],
                   eval_cfg: dict[str, Any]) -> dict[str, float]:
    """nDCG@10 of each CT-12 line's query (queries without a defined value are left out)."""
    per_query = evaluate_ranking(lines, judged, eval_cfg)["per_query"]
    return {q: float(m["ndcg@10"]) for q, m in per_query.items() if m.get("ndcg@10") is not None}


def retention(student: dict[str, float], teacher: dict[str, float], *, n_resamples: int, seed: int,
              threshold: float | None) -> dict[str, Any]:
    """Student ÷ teacher mean nDCG@10 and the percentile 95% CI of that ratio over paired query resamples."""
    unmatched = sorted(set(student) ^ set(teacher))
    if unmatched:
        raise ValueError(f"student and teacher are not paired; unmatched queries: {', '.join(unmatched[:5])}")
    qids = sorted(student)
    s, t = np.array([student[q] for q in qids]), np.array([teacher[q] for q in qids])
    if t.mean() <= 0:
        raise ValueError("teacher mean nDCG@10 is 0: retention is undefined")
    index = {q: i for i, q in enumerate(qids)}
    draws = np.vectorize(index.__getitem__)(resample_query_ids(qids, n_resamples, seed))
    ratios = s[draws].mean(1) / np.maximum(t[draws].mean(1), 1e-12)
    low, high = np.percentile(ratios, [2.5, 97.5])
    ratio = float(s.mean() / t.mean())
    return {"ratio": ratio, "ci95_low": float(low), "ci95_high": float(high), "student_ndcg@10": float(s.mean()),
            "teacher_ndcg@10": float(t.mean()), "n_queries": len(qids), "n_resamples": n_resamples, "seed": seed,
            "paired": True, "threshold": threshold, "verdict": verdict(ratio, threshold)}


def speedup(teacher: dict[str, Any], student: dict[str, Any], *, threshold: float | None) -> dict[str, Any]:
    """Teacher p95 ÷ student p95; refused unless both summaries name the same hardware record (AD-22)."""
    if teacher.get("hardware") != student.get("hardware"):
        raise SpeedupRefused(HARDWARE_MISMATCH, f"teacher trace on {teacher.get('hardware')!r}, student trace on "
                                                f"{student.get('hardware')!r}")
    value = float(teacher["p95_ms"]) / float(student["p95_ms"])
    return {"speedup": value, "teacher_p95_ms": float(teacher["p95_ms"]), "student_p95_ms": float(student["p95_ms"]),
            "hardware": teacher["hardware"], "threshold": threshold, "verdict": verdict(value, threshold)}
