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


def _macro_f1(conf: np.ndarray) -> np.ndarray:
    """Macro-F1 of confusion matrices (..., L, L), rows gold, columns predicted; 0 where undefined."""
    tp = np.diagonal(conf, axis1=-2, axis2=-1)
    p = np.divide(tp, conf.sum(-2), out=np.zeros_like(tp, dtype=float), where=conf.sum(-2) > 0)
    r = np.divide(tp, conf.sum(-1), out=np.zeros_like(tp, dtype=float), where=conf.sum(-1) > 0)
    f1 = np.divide(2 * p * r, p + r, out=np.zeros_like(p), where=(p + r) > 0)
    return f1.mean(-1)


def paired_f1_bootstrap(gold: dict[str, list[str]], pred_a: dict[str, list[str]], pred_b: dict[str, list[str]],
                        labels: list[str], *, n_resamples: int, seed: int) -> dict[str, Any]:
    """Percentile 95% CI of Macro-F1(a) - Macro-F1(b) over whole-query resamples (pairs stay with their query).

    Same draws as `paired_bootstrap` for the same seed and query IDs; keys as `paired_bootstrap`."""
    unmatched = sorted(set(gold) ^ set(pred_a) | set(gold) ^ set(pred_b))
    if unmatched:
        raise ValueError(f"systems are not paired; unmatched queries: {', '.join(map(str, unmatched[:5]))}")
    qids, index, n = sorted(gold), {lab: i for i, lab in enumerate(labels)}, len(labels)

    def counts(pred: dict[str, list[str]]) -> np.ndarray:  # (queries, L*L) confusion counts per query
        out = np.zeros((len(qids), n * n))
        for row, q in enumerate(qids):
            for g, p in zip(gold[q], pred[q], strict=True):
                out[row, index[g] * n + index[p]] += 1
        return out

    ca, cb = counts(pred_a), counts(pred_b)
    draws = np.random.default_rng(seed).integers(0, len(qids), (n_resamples, len(qids)))
    weights = np.stack([np.bincount(d, minlength=len(qids)) for d in draws]).astype(float)
    fa, fb = (_macro_f1((weights @ c).reshape(-1, n, n)) for c in (ca, cb))
    low, high = _ci(fa - fb)
    mean_a, mean_b = (float(_macro_f1(c.sum(0).reshape(n, n))) for c in (ca, cb))
    return {"n_queries": len(qids), "mean_a": mean_a, "mean_b": mean_b, "delta": mean_a - mean_b,
            "ci95_low": low, "ci95_high": high, "ci95_a": _ci(fa), "ci95_b": _ci(fb),
            "ci_excludes_zero": bool(low > 0 or high < 0), "n_resamples": n_resamples, "seed": seed, "paired": True}
