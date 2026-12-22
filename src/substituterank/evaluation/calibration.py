"""Expected calibration error and reliability bins (E02-REQ-26)."""

from __future__ import annotations

from typing import Any

import numpy as np


def calibration(confidences: list[float], correct: list[int], n_bins: int) -> dict[str, Any]:
    """Equal-width bins (lower, upper]; ECE weights each bin's |accuracy - confidence| by its share."""
    conf = np.asarray(confidences, dtype=float)
    hit = np.asarray(correct, dtype=float)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    idx = np.clip(np.digitize(conf, edges, right=True), 1, n_bins) - 1
    bins, ece = [], 0.0
    for b in range(n_bins):
        mask = idx == b
        n = int(mask.sum())
        acc = float(hit[mask].mean()) if n else None
        mean_conf = float(conf[mask].mean()) if n else None
        if n:
            ece += n / len(conf) * abs(acc - mean_conf)
        bins.append({"lower": float(edges[b]), "upper": float(edges[b + 1]), "n": n,
                     "accuracy": acc, "confidence": mean_conf})
    return {"ece": ece, "n_bins": n_bins, "bins": bins}
