"""E04 story 2 selection rules for the B4 teacher: pure functions, no I/O (INV-2, TRAINING_PLAN §1.3, §5.4).

Validation-only inputs (E04-REQ-37), the imbalance choice (REQ-35), focal loss last (REQ-36), the `rerank_k`
sweep (REQ-40), one seed set (REQ-41), the single-seed limitation (REQ-42), the selection reason (REQ-38),
plan choices (REQ-37), the shortfall error analysis (REQ-44) and the kept result rows (REQ-48).
Story 3 (B5): the constraint-head config rules (REQ-54), the (λ₁, λ₂) choice (REQ-58) and the single- vs
multi-task ablation's shared candidate and seed set (REQ-60).
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from substituterank.evaluation.gates import NON_VALIDATION_SPLITS
from substituterank.evaluation.report import ReportError

RERANK_K_SWEEP = (10, 20, 50, 100)                       # CT-15
CLASS_WEIGHTING = ("inverse_frequency", "sqrt_inverse_frequency")
BASELINE_OPTION = "ce"
REASON_METRICS = {"ndcg@10", "ndcg@20", "map", "macro_f1", "micro_f1", "recall@100"}
# Plan choices (E04-REQ-37) and the config key each one sets; checkpoint and rerank_k are chosen in the runs.
CHOICE_KEYS = {"lr": "train.lr", "max_seq_len": "model.max_seq_len", "batch_size": "train.batch_size",
               "epochs": "train.epochs", "imbalance": "loss.imbalance", "lambda_1": "loss.lambda_1",
               "lambda_2": "loss.lambda_2", "heads": "heads", "serialization_fields": "serialization.fields"}


class SelectionError(ValueError):
    """A selection input or plan breaks a validation-only or ordering rule; nothing is chosen."""


def validation_only(metrics: dict[str, Any]) -> Any:
    """The `validation` entry of metrics keyed by split; any other split key refuses the call (INV-2)."""
    other = sorted(set(metrics) - {"validation"})
    if other or "validation" not in metrics:
        raise SelectionError(f"selection reads validation metrics only, got split key(s) {other or list(metrics)} "
                             "(INV-2, E04-REQ-37)")
    return metrics["validation"]


def _ci(c: dict[str, Any]) -> str:
    return f"[{c['ci95_low']:.4f}, {c['ci95_high']:.4f}]"


def choose_imbalance(comparisons: dict[str, dict[str, dict[str, Any]]]) -> dict[str, Any]:
    """Plain CE unless an option's paired 95% CI of validation Macro-F1 minus CE lies wholly above zero (REQ-35);
    of several such options the higher point estimate wins. `comparisons`: {split: {option: paired CI}}."""
    cmp = validation_only(comparisons)
    above = {o: c for o, c in cmp.items() if c["ci95_low"] > 0}
    cis = ", ".join(f"{o} {_ci(c)}" for o, c in sorted(cmp.items()))
    if not above:
        return {"imbalance": BASELINE_OPTION, "candidates": cmp,
                "selection_reason": f"plain cross-entropy kept: no paired 95% CI of validation P-C macro_f1 minus "
                                    f"ce lies wholly above zero ({cis})"}
    best = max(sorted(above), key=lambda o: above[o]["delta"])
    return {"imbalance": best, "candidates": cmp,
            "selection_reason": f"{best}: paired 95% CI of validation P-C macro_f1 minus ce {_ci(above[best])} lies "
                                f"wholly above zero, highest delta {above[best]['delta']:.4f} ({cis})"}


def check_focal_plan(options: list[str], results: dict[str, Any]) -> None:
    """Focal loss runs only after class weighting and balanced sampling have validation results (REQ-36).
    Options earlier in `options` count as run before the focal entry; `results` maps option -> metrics."""
    have = {o for o, r in results.items() if r}
    for option in options:
        if option == "focal":
            missing = [name for name, ok in (("class weighting (inverse_frequency or sqrt_inverse_frequency)",
                                              bool(have & set(CLASS_WEIGHTING))),
                                             ("balanced_sampling", "balanced_sampling" in have)) if not ok]
            if missing:
                raise SelectionError(f"focal loss refused: no validation result yet for {' and '.join(missing)} "
                                     "(E04-REQ-36, TRAINING_PLAN §1.3)")
        have.add(option)


def check_rerank_grid(grid: list[int]) -> list[int]:
    bad = [k for k in grid if k not in RERANK_K_SWEEP]
    if not grid or bad:
        raise SelectionError(f"rerank_k grid {grid}: K must be one of 10, 20, 50, 100 (CT-15, E04-REQ-40)")
    return sorted(int(k) for k in grid)


def choose_rerank_k(values: dict[str, dict[int, float | None]]) -> dict[str, Any]:
    """`rerank_k` with the best validation P-B nDCG@10; ties keep the smaller K (REQ-40)."""
    v = validation_only(values)
    grid = check_rerank_grid(list(v))
    best = max(grid, key=lambda k: (v[k] or 0.0, -k))
    return {"rerank_k": best, "validation_metrics": {f"rerank_k={k}": v[k] for k in grid},
            "selection_reason": f"max validation P-B ndcg@10 over rerank_k {grid} (rerank_k={best}, "
                                f"{v[best] or 0.0:.6f})"}


def check_one_seed_set(seeds: dict[str, list[int]]) -> list[int]:
    """Every compared teacher configuration trains on one shared seed set (REQ-41); returns it."""
    sets = {name: sorted(set(s)) for name, s in seeds.items()}
    if len({tuple(s) for s in sets.values()}) > 1:
        raise SelectionError(f"compared teacher configs differ in seed set: {sets} (E04-REQ-41)")
    return next(iter(sets.values()), [])


def seed_limitations(seeds: list[int]) -> list[str]:
    """The single-seed statement when fewer than three seeds ran (REQ-42, BENCHMARK_PLAN §6)."""
    if len(set(seeds)) >= 3:
        return []
    return [f"single-seed limitation: the teacher runs used seed(s) {sorted(set(seeds))}; fewer than 3 seeds ran, "
            "so the CIs cover query sampling only, not seed variance (E04-REQ-42)"]


def check_selection_reason(reason: str | None) -> None:
    """A selection reason names `validation` and a metric, and no other split (REQ-38, INV-2)."""
    words = set(re.findall(r"[\w@]+", (reason or "").lower()))
    bad = sorted(NON_VALIDATION_SPLITS & words)
    if not reason or "validation" not in words or bad or not words & REASON_METRICS:
        raise SelectionError(f"selection_reason {reason!r} must name the validation metric and value behind the "
                             f"choice{f' and no other split ({bad})' if bad else ''} (E04-REQ-38)")


def _get(cfg: dict[str, Any], dotted: str) -> Any:
    for part in dotted.split("."):
        cfg = cfg[part]
    return cfg


def check_choices(cfg: dict[str, Any], choices: dict[str, Any] | None) -> None:
    """A full-rung run states every REQ-37 choice with its config value and a validation reason."""
    choices = choices or {}
    for name, dotted in CHOICE_KEYS.items():
        entry = choices.get(name) or {}
        if entry.get("value") != _get(cfg, dotted):
            raise SelectionError(f"choice {name}: value {entry.get('value')!r} differs from {dotted} "
                                 f"{_get(cfg, dotted)!r} (E04-REQ-37)")
        try:
            check_selection_reason(entry.get("reason"))
        except SelectionError as exc:
            raise SelectionError(f"choice {name}: {exc}") from None


def check_shortfall(report: dict[str, Any]) -> None:
    """B4 not above fused retrieval on validation nDCG@10 needs an error analysis by category and source (REQ-44)."""
    short = [c for c in report.get("comparisons") or [] if c["systems"] == ["B4", "RRF"]
             and c["metric"] == "ndcg@10" and c["paired_ci"]["ci95_low"] <= 0]
    analysis = report.get("error_analysis") or {}
    if short and not (analysis.get("by_category") and analysis.get("by_source_bucket")):
        raise ReportError(f"B4 vs RRF validation ndcg@10 CI {_ci(short[0]['paired_ci'])} does not lie above zero: "
                          "the report needs an error analysis by product category and query source bucket "
                          "(E04-REQ-44)")


def result_rows(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per teacher run, flat, negative and failed ones included, linked to its run record (REQ-48)."""
    keys = ("system_id", "run_id", "run_record", "per_query_path", "outcome", "seed", "heads", "imbalance",
            "lambda_1", "lambda_2", "serialization_fields")
    return [{k: r.get(k) for k in keys} for r in runs]


def check_head2_config(cfg: dict[str, Any]) -> None:
    """A constraint-head run names the E05 hand-off (REQ-54, REQ-55), trains Head 2 (λ₁ > 0) and, alone, keeps
    its last step: Head 2 has no validation gold, only the challenge set grades it (REQ-61)."""
    if "constraint" not in cfg["heads"]:
        return
    spec = cfg.get("constraint_labels") or {}
    missing = [k for k in ("producer_run", "schema_version", "sha256", "split_manifest_sha256") if not spec.get(k)]
    if missing:
        raise SelectionError(f"constraint head: constraint_labels.{', '.join(missing)} not set (the E05 hand-off "
                             "run and its hashes, E04-REQ-54, REQ-55)")
    if float(cfg["loss"]["lambda_1"]) <= 0:
        raise SelectionError("constraint head with loss.lambda_1 <= 0: L_constraint would get no weight")
    if cfg["heads"] == ["constraint"] and cfg["selection"]["enabled"]:
        raise SelectionError("the constraint head alone has no validation ranking or ESCI metric: set "
                             "selection.enabled false (last step kept; E04-REQ-61)")


def choose_lambdas(values: dict[str, dict[tuple[float, float], float | None]], metric: str) -> dict[str, Any]:
    """(λ₁, λ₂) with the best validation `metric`; ties keep the smaller pair. Records every searched point and
    the metric name (REQ-58). `values`: {split: {(λ₁, λ₂): value}}."""
    v = validation_only(values)
    if not v:
        raise SelectionError("no (lambda_1, lambda_2) point to choose from")
    grid = sorted(v)
    best = max(grid, key=lambda p: v[p] if v[p] is not None else float("-inf"))
    return {"lambda_1": best[0], "lambda_2": best[1], "metric": metric,
            "grid": [{"lambda_1": a, "lambda_2": b, metric: v[(a, b)]} for a, b in grid],
            "selection_reason": f"max validation P-A {metric} over {len(grid)} (lambda_1, lambda_2) points "
                                f"(lambda_1={best[0]}, lambda_2={best[1]}, {v[best] or 0.0:.6f})"}


def candidate_sha256(lines: list[dict[str, Any]]) -> str:
    """SHA-256 of the sorted (query_id, product_id) candidates of CT-12 lines."""
    pairs = sorted(f"{ln['query_id']}\t{it['product_id']}" for ln in lines for it in ln["ranked"])
    return hashlib.sha256("\n".join(pairs).encode()).hexdigest()


def check_ablation(rows: list[dict[str, Any]]) -> list[int]:
    """Single- vs multi-task rows share one candidate set and one seed set (REQ-60); returns the seed set."""
    by_hash: dict[str, list[str]] = {}
    for r in rows:
        by_hash.setdefault(r["candidate_sha256"], []).append(r["system_id"])
    if len(by_hash) > 1:
        raise ReportError(f"ablation rows differ in candidate set: {sorted(by_hash.values())} (E04-REQ-60)")
    return check_one_seed_set({r["system_id"]: r["seeds"] for r in rows})
