"""Protocols P-A … P-E and the CT-12 per-query writer (E02-REQ-28 … REQ-34, REQ-43)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import pandas as pd

from substituterank.common.config import canonical_json
from substituterank.evaluation.classification import classification_metrics, task3_metrics
from substituterank.evaluation.constraint_metrics import constraint_metrics, span_f1_by_side
from substituterank.retrieval.fusion import RetrievalUnavailable  # FP-7, raised by SearchPipeline

# rank_fn(query_id, candidate product IDs) -> [{"product_id", "score", ...}]
RankFn = Callable[[str, list[str]], list[dict[str, Any]]]


def judged_lists(judgments: pd.DataFrame, query_ids: Iterable[str], version: str = "small_version",
                 product_ids: set[str] | None = None) -> dict[str, dict[str, str]]:
    """{query_id: {product_id: label}} for US rows of one ESCI version, optionally restricted to products."""
    rows = judgments[(judgments[version] == 1) & (judgments["product_locale"] == "us")
                     & judgments["query_id"].isin(list(query_ids))]
    if product_ids is not None:
        rows = rows[rows["product_id"].isin(product_ids)]
    out: dict[str, dict[str, str]] = {str(q): {} for q in query_ids}
    for q, p, label in rows[["query_id", "product_id", "esci_label"]].itertuples(index=False):
        out[str(q)][p] = label
    return out


def run_ranking(protocol: str, system_id: str, candidates: dict[str, list[str]], rank_fn: RankFn,
                restrict: bool = False) -> list[dict[str, Any]]:
    """One CT-12 line per query; `rank` is the system's output order; `restrict` drops non-candidates."""
    lines = []
    for q, cands in candidates.items():
        line = {"query_id": q, "system_id": system_id, "protocol": protocol, "ranked": [], "degraded": []}
        try:
            items = rank_fn(q, cands)
            if restrict:
                allowed = set(cands)
                items = [it for it in items if it["product_id"] in allowed]
            line["ranked"] = [{**it, "rank": i + 1} for i, it in enumerate(items)]
        except RetrievalUnavailable:
            line.update(failed=True, degraded=[RetrievalUnavailable.code])
        lines.append(line)
    return lines


def run_pa(judged: dict[str, dict[str, str]], system_id: str, rank_fn: RankFn) -> list[dict[str, Any]]:
    """P-A: rank only the judged products of each query (reduced version, US)."""
    return run_ranking("P-A", system_id, {q: sorted(j) for q, j in judged.items()}, rank_fn, restrict=True)


def run_pb(query_ids: list[str], catalog_keys: list[str], system_id: str, rank_fn: RankFn,
           index_ids: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """P-B: retrieval over the whole CT-03 catalog; returns lines and header fields."""
    keys = sorted(catalog_keys)
    header = {"index_ids": list(index_ids),
              "catalog_sha256": hashlib.sha256(canonical_json(keys).encode()).hexdigest()}
    return run_ranking("P-B", system_id, {q: keys for q in query_ids}, rank_fn), header


def run_pe(judgments: pd.DataFrame, unseen_query_ids: list[str], unseen_product_ids: set[str],
           system_id: str, rank_fn: RankFn) -> tuple[list[dict[str, Any]], dict[str, dict[str, str]]]:
    """P-E: `test_unseen_product` queries over their judged products in `unseen_product_ids`."""
    judged = judged_lists(judgments, unseen_query_ids, product_ids=set(unseen_product_ids))
    lines = run_ranking("P-E", system_id, {q: sorted(j) for q, j in judged.items()}, rank_fn, restrict=True)
    return lines, judged


def run_pc(pairs: pd.DataFrame, predict: Callable[[pd.DataFrame], list[str]]) -> dict[str, Any]:
    """P-C: ESCI classes on the judged US pairs of the large version."""
    rows = pairs[(pairs["large_version"] == 1) & (pairs["product_locale"] == "us")]
    gold, pred = list(rows["esci_label"]), list(predict(rows))
    m = classification_metrics(gold, pred)
    t3 = task3_metrics(gold, pred)
    return {**m, "task3_macro_f1": t3["macro_f1"], "task3_micro_f1": t3["micro_f1"], "task3": t3}


def load_challenge_gold(freeze_manifest: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """P-D gold comes only from a CT-16 freeze manifest; returns items and header fields."""
    path = Path(freeze_manifest)
    if not path.is_file():
        raise FileNotFoundError(f"P-D needs a CT-16 freeze manifest; none at {path}")
    manifest = json.loads(path.read_text())
    items_path = path.parent / manifest.get("items_file", "items.jsonl")
    if hashlib.sha256(items_path.read_bytes()).hexdigest() != manifest["sha256"]:
        raise ValueError(f"{items_path} does not match the CT-16 freeze hash {manifest['sha256']}")
    items = [json.loads(line) for line in items_path.read_text().splitlines() if line.strip()]
    return items, {"challenge_freeze_sha256": manifest["sha256"], "challenge_version": manifest["version"]}


def pd_results(items: list[dict[str, Any]], system: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Join gold candidates with system output; rank is the system's `rank`, else the candidate order.

    A candidate the system does not show (filtered) is left out; `states` None means no state reported."""
    out = []
    for item in items:
        for rank, cand in enumerate(item["candidates"], start=1):
            sys_out = system[item["item_id"]].get(cand["product_id"])
            if sys_out is None:
                continue
            gold = [s["state"] for s in cand["gold_states"]]
            out.append({"query_id": item["item_id"], "product_id": cand["product_id"],
                        "rank": sys_out.get("rank", rank),
                        "gold_states": gold, "system_states": list(sys_out.get("states") or [None] * len(gold)),
                        "eligible": bool(sys_out["eligible"]),
                        "types": {s.get("constraint_type", item["constraint_type"]) for s in cand["gold_states"]}})
    return out


def run_pd(freeze_manifest: Path, system: dict[str, dict[str, Any]], k: int,
           spans: dict[str, tuple[set, set]] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """P-D metrics and header fields (freeze hash)."""
    items, header = load_challenge_gold(freeze_manifest)
    metrics = constraint_metrics(pd_results(items, system), k)
    metrics["span_f1"] = span_f1_by_side(spans or {})
    return metrics, header


def per_query_path(run_dir: Path, protocol: str, split: str) -> Path:
    return Path(run_dir) / "per_query" / f"{protocol}-{split}.jsonl"


def write_per_query(path: Path, lines: list[dict[str, Any]]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(ln, sort_keys=True) + "\n" for ln in lines))
    return path


def read_per_query(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
