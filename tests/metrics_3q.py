"""Loaders for the hand-made 3-query fixture `tests/fixtures/metrics_3q/` (story 2.1)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from substituterank.common.config import load_config
from substituterank.evaluation.ranking import evaluate_ranking

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "metrics_3q"
PD_TINY = FIXTURE / "pd_tiny"
# E02-REQ-18 pairs and E02-REQ-26 calibration inputs.
GOLD = ["E", "E", "E", "S", "C", "I"]
PRED = ["E", "E", "S", "S", "I", "I"]
CONFIDENCES = [0.85, 0.85, 0.65, 0.65]
CORRECT = [1, 0, 1, 1]


def config(**overrides: Any) -> dict[str, Any]:
    return {**load_config(FIXTURE / "config.yaml"), **overrides}


def judgments_frame() -> pd.DataFrame:
    return pd.read_csv(FIXTURE / "judgments.csv")


def judged() -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for q, p, label in judgments_frame()[["query_id", "product_id", "esci_label"]].itertuples(index=False):
        out.setdefault(q, {})[p] = label
    return out


def sources() -> dict[str, str]:
    return dict(judgments_frame().groupby("query_id")["source"].first())


def ranked(run: str) -> dict[str, list[dict[str, Any]]]:
    """{query_id: ranked items}; a list in runs.json means descending scores n..1."""
    spec = json.loads((FIXTURE / "runs.json").read_text())[run]
    out = {}
    for q, items in spec.items():
        if isinstance(items, dict):
            out[q] = [{"product_id": p, "score": s, "product_locale": "us"} for p, s in items.items()]
        else:
            out[q] = [{"product_id": p, "score": float(len(items) - i), "product_locale": "us"}
                      for i, p in enumerate(items)]
    return out


def lines(run: str, system_id: str = "B0", protocol: str = "P-A") -> list[dict[str, Any]]:
    return [{"query_id": q, "system_id": system_id, "protocol": protocol, "degraded": [],
             "ranked": [{**it, "rank": i + 1} for i, it in enumerate(items)]}
            for q, items in ranked(run).items()]


def ranker(run: str):
    """A stub rank_fn that replays one fixture run."""
    table = ranked(run)
    return lambda q, candidates: table[q]


def evaluate(run: str, **overrides: Any) -> dict[str, Any]:
    return evaluate_ranking(lines(run), judged(), config(**overrides), sources())
