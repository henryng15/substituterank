"""ESCI classification metrics (E02-REQ-18 … REQ-20): Task 2 E/S/C/I and Task 3 S-vs-not-S."""

from __future__ import annotations

from typing import Any

ESCI = ["E", "S", "C", "I"]


def _safe(num: float, den: float) -> float:
    return num / den if den else 0.0


def classification_metrics(gold: list[str], pred: list[str], labels: list[str] = ESCI) -> dict[str, Any]:
    """Per-class P/R/F1, Macro-F1, Micro-F1 and the confusion matrix (rows gold, columns predicted)."""
    if len(gold) != len(pred):
        raise ValueError(f"gold has {len(gold)} items, predicted {len(pred)}")
    confusion = [[sum(g == a and p == b for g, p in zip(gold, pred)) for b in labels] for a in labels]
    per_class = {}
    for i, label in enumerate(labels):
        tp = confusion[i][i]
        precision = _safe(tp, sum(row[i] for row in confusion))
        recall = _safe(tp, sum(confusion[i]))
        per_class[label] = {"precision": precision, "recall": recall,
                            "f1": _safe(2 * precision * recall, precision + recall)}
    return {"labels": list(labels), "per_class": per_class, "confusion_matrix": confusion,
            "macro_f1": sum(c["f1"] for c in per_class.values()) / len(labels),
            "micro_f1": _safe(sum(confusion[i][i] for i in range(len(labels))), len(gold)),
            "n_pairs": len(gold)}


def task3_metrics(gold: list[str], pred: list[str]) -> dict[str, Any]:
    """S vs not-S: E, C and I map to not_S."""
    to_s = lambda labels: ["S" if x == "S" else "not_S" for x in labels]  # noqa: E731
    return classification_metrics(to_s(gold), to_s(pred), ["S", "not_S"])
