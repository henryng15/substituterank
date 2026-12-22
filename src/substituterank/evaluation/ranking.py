"""Ranking and substitution metrics (E02-REQ-01 … REQ-17, BENCHMARK_PLAN §5.2)."""

from __future__ import annotations

from math import log2
from typing import Any

OFFICIAL_GAINS = {"E": 1.0, "S": 0.1, "C": 0.01, "I": 0.0}
MISSING_STATES = "missing_constraint_states"


def order_ranked(items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Score descending, ties by (product_locale, product_id); keep the first of repeats."""
    ordered = sorted(items, key=lambda it: (-float(it["score"]), it.get("product_locale", "us"),
                                            str(it["product_id"])))
    seen: set = set()
    kept = []
    for it in ordered:
        key = (it.get("product_locale", "us"), it["product_id"])
        if key not in seen:
            seen.add(key)
            kept.append(it)
    return kept, len(ordered) - len(kept)


def dcg(gains: list[float]) -> float:
    return sum(g / log2(i + 2) for i, g in enumerate(gains))


def ndcg_at_k(ranked: list[str], judged: dict[str, str], k: int, gains: dict[str, float]) -> float | None:
    """None when the query has no positive gain (excluded from the mean)."""
    ideal = dcg(sorted((gains[label] for label in judged.values()), reverse=True)[:k])
    if ideal == 0:
        return None
    return dcg([gains.get(judged.get(p), 0.0) for p in ranked[:k]]) / ideal


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float | None:
    return len(relevant & set(ranked[:k])) / len(relevant) if relevant else None


def reciprocal_rank(ranked: list[str], relevant: set[str], cutoff: int) -> float | None:
    if not relevant:
        return None
    return next((1 / (i + 1) for i, p in enumerate(ranked[:cutoff]) if p in relevant), 0.0)


def average_precision(ranked: list[str], relevant: set[str]) -> float | None:
    if not relevant:
        return None
    hits, total = 0, 0.0
    for i, p in enumerate(ranked):
        if p in relevant:
            hits += 1
            total += hits / (i + 1)
    return total / len(relevant)


def precision_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return len(relevant & set(ranked[:k])) / k


def suitable_at_k(items: list[dict[str, Any]], judged: dict[str, str], k: int) -> float | None:
    """Share of the top K that is E or S with no Violated hard constraint; None if states are missing."""
    top = items[:k]
    if any(it.get("constraint_states") is None for it in top):
        return None
    ok = sum(judged.get(it["product_id"]) in ("E", "S")
             and not any(_state(s) == "violated" for s in it["constraint_states"]) for it in top)
    return ok / k


def _state(s: Any) -> str:
    return (s.get("state") if isinstance(s, dict) else s).lower()


def query_metrics(items: list[dict[str, Any]], judged: dict[str, str], cfg: dict[str, Any]) -> dict[str, Any]:
    """Every per-query ranking metric; None marks a query excluded from that mean."""
    ordered, dups = order_ranked(items)
    ranked = [it["product_id"] for it in ordered]
    relevant = {p for p, label in judged.items() if label in cfg["relevant_labels"]}
    subs = {p for p, label in judged.items() if label == "S"}
    gains = cfg.get("gains") or OFFICIAL_GAINS
    out: dict[str, Any] = {}
    for k in cfg["ndcg_cutoffs"]:
        out[f"ndcg@{k}"] = ndcg_at_k(ranked, judged, k, gains)
        if cfg.get("substitute_gains"):
            out[f"ndcg_substitute_weighted@{k}"] = ndcg_at_k(ranked, judged, k, cfg["substitute_gains"])
    for k in cfg["recall_cutoffs"]:
        out[f"recall@{k}"] = recall_at_k(ranked, relevant, k)
    out["mrr"] = reciprocal_rank(ranked, relevant, cfg["mrr_cutoff"])
    out["map"] = average_precision(ranked, relevant)
    ks, kt = cfg["substitute_k"], cfg["suitable_k"]
    out[f"substitute_precision@{ks}"] = precision_at_k(ranked, subs, ks)
    out[f"substitute_recall@{ks}"] = recall_at_k(ranked, subs, ks)
    out[f"suitable@{kt}"] = suitable_at_k(ordered, judged, kt)
    return {"metrics": out, "duplicate_ids": dups, "has_relevant": bool(relevant), "has_substitute": bool(subs),
            "null_reasons": {f"suitable@{kt}": MISSING_STATES} if out[f"suitable@{kt}"] is None else {}}


def aggregate(per_query: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Mean of each metric over the queries where it is defined, with exclusion counts."""
    rows = list(per_query.values())
    names = list(rows[0]["metrics"]) if rows else []
    means = {}
    for name in names:
        vals = [r["metrics"][name] for r in rows if r["metrics"][name] is not None]
        means[name] = sum(vals) / len(vals) if vals else None
    suitable = [n for n in names if n.startswith("suitable@")]
    means.update(
        n_queries=len(rows),
        duplicate_ids=sum(r["duplicate_ids"] for r in rows),
        excluded_no_relevant=sum(not r["has_relevant"] for r in rows),
        excluded_no_substitute=sum(not r["has_substitute"] for r in rows),
        suitable_null=sum(r["metrics"][n] is None for r in rows for n in suitable),
    )
    return means


def evaluate_ranking(lines: list[dict[str, Any]], judgments: dict[str, dict[str, str]], cfg: dict[str, Any],
                     sources: dict[str, str] | None = None) -> dict[str, Any]:
    """Score CT-12 lines against the judged labels; breakdowns by `source` and `category`."""
    per_query = {ln["query_id"]: query_metrics(ln["ranked"], judgments.get(ln["query_id"], {}), cfg)
                 for ln in lines}
    metrics = aggregate(per_query)
    metrics["n_failed"] = sum(bool(ln.get("failed")) for ln in lines)  # FP-7: kept in n_queries, scored 0
    metrics["relevant_labels"] = list(cfg["relevant_labels"])
    breakdowns: dict[str, Any] = {}
    if sources:
        breakdowns["source"] = _breakdown(per_query, {q: sources.get(q) for q in per_query})
    if any("category" in ln for ln in lines):
        breakdowns["category"] = _breakdown(per_query, {ln["query_id"]: ln.get("category") for ln in lines})
    if breakdowns:
        metrics["breakdowns"] = breakdowns
    return {"metrics": metrics, "per_query": {q: r["metrics"] for q, r in per_query.items()}}


def _breakdown(per_query: dict[str, Any], bucket_of: dict[str, Any]) -> dict[str, Any]:
    buckets: dict[str, dict] = {}
    for q, r in per_query.items():
        buckets.setdefault(str(bucket_of[q]), {})[q] = r
    out = {}
    for b, rows in sorted(buckets.items()):
        agg = aggregate(rows)
        out[b] = {"n": agg.pop("n_queries"), **{k: v for k, v in agg.items() if "@" in k or k in ("mrr", "map")}}
    return out
