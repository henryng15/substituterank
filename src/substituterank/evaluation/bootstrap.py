"""Paired bootstrap over whole queries (INV-1, E02-REQ-44 … REQ-47) and the multi-seed summary."""

from __future__ import annotations

import statistics
from typing import Any

import numpy as np


def resample_query_ids(query_ids: list[str], n_resamples: int, seed: int) -> np.ndarray:
    """Each row is one resample of whole query IDs, drawn with replacement."""
    rng = np.random.default_rng(seed)
    return np.asarray(query_ids, dtype=object)[rng.integers(0, len(query_ids), (n_resamples, len(query_ids)))]


def _ci(values: np.ndarray) -> list[float]:
    low, high = np.percentile(values, [2.5, 97.5])
    return [float(low), float(high)]


def paired_bootstrap(a: dict[str, float], b: dict[str, float], *, n_resamples: int, seed: int) -> dict[str, Any]:
    """Percentile 95% CI of mean(a - b); D-019 reads 'CI excludes 0' from `ci95_low`/`ci95_high`."""
    unmatched = sorted(set(a) ^ set(b))
    if unmatched:
        raise ValueError(f"systems are not paired; unmatched queries: {', '.join(map(str, unmatched))}")
    qids = sorted(a)
    draws = resample_query_ids(qids, n_resamples, seed)
    va = np.vectorize(a.__getitem__, otypes=[float])(draws).mean(axis=1)
    vb = np.vectorize(b.__getitem__, otypes=[float])(draws).mean(axis=1)
    low, high = _ci(va - vb)
    return {"n_queries": len(qids), "mean_a": float(np.mean([a[q] for q in qids])),
            "mean_b": float(np.mean([b[q] for q in qids])),
            "delta": float(np.mean([a[q] - b[q] for q in qids])), "ci95_low": low, "ci95_high": high,
            "ci95_a": _ci(va), "ci95_b": _ci(vb), "ci_excludes_zero": bool(low > 0 or high < 0),
            "n_resamples": n_resamples, "seed": seed, "paired": True}


def seed_summary(values: list[float]) -> dict[str, Any]:
    """Per-seed values, mean and sample standard deviation (None below two seeds)."""
    return {"values": list(values), "n_seeds": len(values), "mean": statistics.fmean(values),
            "sd": statistics.stdev(values) if len(values) > 1 else None}
