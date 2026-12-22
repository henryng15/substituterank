"""P-D constraint metrics (E02-REQ-21 … REQ-25): violation, false eligibility, Unknown detection, span F1."""

from __future__ import annotations

from typing import Any

CONSTRAINT_TYPES = ["numeric", "categorical", "negation", "compatibility", "compound", "unit", "missing"]


def _rate(num: int, den: int) -> float | None:
    return num / den if den else None


def _summary(results: list[dict[str, Any]]) -> dict[str, Any]:
    violated = [any(s == "violated" for s in r["gold_states"]) for r in results]
    eligible = [r["eligible"] for r in results]
    pairs = [(g, s) for r in results for g, s in zip(r["gold_states"], r["system_states"])]
    gold_unknown = [s for g, s in pairs if g == "unknown"]
    n_false = sum(e and v for e, v in zip(eligible, violated))
    n_detected = sum(s == "unknown" for s in gold_unknown)
    return {"n_results": len(results), "n_violated": sum(violated),
            "violation_rate": _rate(sum(violated), len(results)),
            "n_eligible": sum(eligible), "n_false_eligible": n_false,
            "false_eligibility_rate": _rate(n_false, sum(eligible)),
            "n_gold_unknown": len(gold_unknown), "n_detected_unknown": n_detected,
            "unknown_detection_rate": _rate(n_detected, len(gold_unknown))}


def constraint_metrics(results: list[dict[str, Any]], k: int) -> dict[str, Any]:
    """`results`: one dict per shown result with `rank`, `gold_states`, `system_states`, `eligible`, `types`."""
    top = [r for r in results if r["rank"] <= k]
    out = _summary(top)
    out["k"] = k
    out["per_type"] = {t: _summary([r for r in top if t in r["types"]]) for t in CONSTRAINT_TYPES}
    return out


def span_f1(gold: set[tuple], pred: set[tuple]) -> dict[str, Any]:
    """Exact (attribute, start, end) matches, per attribute."""
    out = {}
    for attr in sorted({s[0] for s in gold | pred}):
        g = {s for s in gold if s[0] == attr}
        p = {s for s in pred if s[0] == attr}
        tp = len(g & p)
        precision, recall = (tp / len(p) if p else 0.0), (tp / len(g) if g else 0.0)
        out[attr] = {"precision": precision, "recall": recall, "n_gold": len(g), "n_pred": len(p),
                     "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0}
    return out


def span_f1_by_side(sides: dict[str, tuple[set, set]]) -> dict[str, Any]:
    """`sides`: {"query": (gold, pred), "product": (gold, pred)}, each scored separately."""
    return {side: span_f1(gold, pred) for side, (gold, pred) in sides.items()}
