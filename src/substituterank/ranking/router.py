"""E06 B8 router (BENCHMARK_PLAN §4): uncertainty signals of the calibrated student and the threshold rule that sends
a query to the teacher (E06-REQ-52, REQ-53, REQ-65).

Signals (epic Assumption): `entropy` is the mean ESCI-head entropy (nats) over the student's top 10 pairs; `margin`
is the student score at rank 1 minus rank 2; `disagreement` is the normalized Kendall distance between the student
order and the retrieval order of the reranked head. Entropy and disagreement route above the threshold, margin
below it. A learned router is never built here: it waits on a recorded threshold-router shortfall (SC-9).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

SIGNALS = ("entropy", "margin", "disagreement")
ROUTE_ABOVE = {"entropy": True, "margin": False, "disagreement": True}
ENTROPY_TOP = 10


class RouterRefused(ValueError):
    """The router config cannot be served; raised at pipeline startup."""


def softmax(logits: Any, temperature: float = 1.0) -> np.ndarray:
    z = np.asarray(logits, dtype=np.float64) / temperature
    e = np.exp(z - z.max(-1, keepdims=True))
    return e / e.sum(-1, keepdims=True)


def entropy(probs: Any) -> float:
    """Mean entropy (nats) of the rows of `probs`."""
    p = np.asarray(probs, dtype=np.float64)
    return float(np.mean(-(p * np.log(np.clip(p, 1e-300, None))).sum(-1)))


def margin(scores: list[float]) -> float:
    """Top-1 minus top-2 score; a single candidate has no runner-up (0)."""
    top = sorted(scores, reverse=True)[:2] + [0.0]
    return float(top[0] - top[1])


def disagreement(order: list[Any], reference: list[Any]) -> float:
    """Normalized Kendall distance: discordant pairs ÷ all pairs (0 = same order, 1 = reversed)."""
    pos = {key: i for i, key in enumerate(reference)}
    r = [pos[key] for key in order]
    n = len(r)
    if n < 2:
        return 0.0
    return sum(r[i] > r[j] for i in range(n) for j in range(i + 1, n)) / (n * (n - 1) / 2)


def signals(probs_top: Any, scores: list[float], order: list[Any], retrieval_order: list[Any]) -> dict[str, float]:
    """All three signals of one query: `probs_top` are the student's top-10 pair distributions in student order."""
    return {"entropy": entropy(probs_top), "margin": margin(scores),
            "disagreement": disagreement(order, retrieval_order)}


def routes(values: dict[str, float], signal: str, threshold: float) -> bool:
    """True when the configured signal is past its threshold (E06-REQ-53)."""
    v = values[signal]
    return v > threshold if ROUTE_ABOVE[signal] else v < threshold


def check_router(cfg: dict[str, Any]) -> None:
    """A threshold router needs a known signal and a threshold; a learned router needs a recorded shortfall
    (E06-REQ-65) and is not built in E06 (parked), so it is refused either way."""
    router = cfg.get("router", "threshold")
    if router == "learned":
        report = Path(cfg["shortfall_report"]) if cfg.get("shortfall_report") else None
        shortfall = report and report.is_file() and json.loads(report.read_text()).get("threshold_shortfall")
        if not shortfall:
            raise RouterRefused("a learned router needs a recorded threshold-router shortfall (E06-REQ-65, SC-9); "
                                "rerank.cascade.shortfall_report names none")
        raise RouterRefused("unsupported: the learned router is parked until its own story is opened")
    if router != "threshold":
        raise RouterRefused(f"rerank.cascade.router {router!r} is not one of threshold, learned")
    if cfg.get("signal") not in SIGNALS or cfg.get("threshold") is None:
        raise RouterRefused(f"rerank.cascade needs a signal in {list(SIGNALS)} and a threshold; got "
                            f"{cfg.get('signal')!r}, {cfg.get('threshold')!r}")
