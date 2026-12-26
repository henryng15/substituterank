"""Deterministic constraint evaluator (CT-08, E05-REQ-20 … E05-REQ-29, INV-12, INV-13).

A missing attribute row is Unknown, never Satisfied. Conflicting scalar rows (two different
values for one attribute) are also Unknown. List attributes (`enum_set`, `entity_list`)
take the union of their rows. Neural probabilities ride in a separate field.
"""

from __future__ import annotations

import math
import operator
from enum import StrEnum
from pathlib import Path
from typing import Any

from substituterank.common.run_record import RunContext
from substituterank.constraints.schema import LIST_TYPES, attribute_spec, load_registry


class ConstraintState(StrEnum):
    SATISFIED = "satisfied"
    VIOLATED = "violated"
    UNKNOWN = "unknown"


S, V, U = ConstraintState.SATISFIED, ConstraintState.VIOLATED, ConstraintState.UNKNOWN
NUMERIC_OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt}
OPERATORS = {*NUMERIC_OPS, "=", "!=", "in", "compatible_with"}


def _key(value: Any) -> Any:
    return value.casefold() if isinstance(value, str) else value


def _equal(a: Any, b: Any) -> bool:
    if isinstance(a, float | int) and isinstance(b, float | int) and not isinstance(a, bool):
        return math.isclose(a, b, rel_tol=0.02, abs_tol=1e-9)  # "38 mm" and "1.5 in" survive unit rounding
    return _key(a) == _key(b)


def _compare_list(op: str, values: list, target: Any) -> ConstraintState:
    present = {_key(v) for v in values}
    if op == "in":
        return S if present & {_key(t) for t in target} else V
    if op == "=":
        return S if _key(target) in present else V
    if op == "!=":
        return V if _key(target) in present else S
    if op == "compatible_with":  # a list without the target is no evidence of incompatibility
        return S if _key(target) in present else U
    return U


def _compare_scalar(op: str, kind: str, value: Any, target: Any) -> ConstraintState:
    if op in NUMERIC_OPS:
        if kind != "number":
            return U
        return S if NUMERIC_OPS[op](value, target) or (op in (">=", "<=") and _equal(value, target)) else V
    if op == "=":
        return S if _equal(value, target) else V
    if op == "!=":
        return V if _equal(value, target) else S
    if op == "in":
        return S if any(_equal(value, t) for t in target) else V
    return U


def check_constraint(constraint: dict[str, Any], rows: list[dict[str, Any]], neural_probs: dict | None = None,
                     registry: dict[str, Any] | None = None) -> dict[str, Any]:
    """CT-08 check of one hard constraint against one product's CT-07 rows."""
    op, attribute, target = constraint["operator"], constraint["attribute"], constraint["value"]
    if op not in OPERATORS:
        raise ValueError(f"unknown operator {op!r}")
    kind = attribute_spec(registry or load_registry(), attribute)["type"]
    matching = [r for r in rows if r["attribute"] == attribute]
    distinct: list[Any] = []
    for r in matching:
        if not any(_equal(r["value"], d) for d in distinct):
            distinct.append(r["value"])
    value: Any = None
    if not matching:
        state = U
    elif kind in LIST_TYPES:
        value = distinct
        state = _compare_list(op, distinct, target)
    elif len(distinct) > 1:
        state = U
    else:
        value = distinct[0]
        state = _compare_scalar(op, kind, value, target)
        # One length from a listing may measure something else (a 50 yard spool of 1.5 in ribbon).
        if state == V and attribute == "length_m" and op == "=" and target and not 0.5 <= value / target <= 2:
            state = U
    first = matching[0] if value is not None else None
    return {"attribute": attribute, "operator": op, "target_value": target, "product_value": value,
            "state": state, "evidence_field": first and first.get("evidence_field"),
            "evidence_span": first and first.get("evidence_span"), "neural_constraint_probs": neural_probs}


def evaluate(parsed: dict[str, Any], rows: list[dict[str, Any]], product_id: str | None = None,
             neural_probs: dict[str, dict] | None = None, registry: dict[str, Any] | None = None) -> dict[str, Any]:
    """CT-08 candidate result: per-constraint checks, `eligible` and state counts."""
    neural_probs = neural_probs or {}
    checks = [check_constraint(c, rows, neural_probs.get(c["attribute"]), registry)
              for c in parsed["constraints"] if c.get("hard", True)]
    counts = {state: sum(c["state"] == state for c in checks) for state in ConstraintState}
    return {"product_id": product_id, "constraints": checks, "eligible": counts[V] == 0,
            "n_satisfied": counts[S], "n_unknown": counts[U], "n_violated": counts[V]}


def unknown_rates(results: list[dict[str, Any]]) -> dict[str, float]:
    """Share of checks per attribute that read Unknown, rounded to six decimals."""
    totals: dict[str, list[int]] = {}
    for result in results:
        for check in result["constraints"]:
            t = totals.setdefault(check["attribute"], [0, 0])
            t[0] += check["state"] == U
            t[1] += 1
    return {a: round(u / n, 6) for a, (u, n) in sorted(totals.items())}


def record_evaluation_run(results: list[dict[str, Any]], *, experiments_root: Path, seed: int = 0,
                          config: dict[str, Any] | None = None, repo: Path | None = None) -> Path:
    """Write a CT-11 run folder whose metrics hold the per-attribute Unknown rate."""
    registry = load_registry()
    config = config or {"schema_version": registry["schema_version"]}
    ctx = RunContext.start(experiments_root=Path(experiments_root), capability="constraints",
                           name="evaluate", seed=seed, config=config, config_file=None, repo=repo)
    ctx.record["evidence_label"] = "IMPLEMENTED_UNVERIFIED"
    states = {state.value: sum(r[f"n_{state.value}"] for r in results) for state in ConstraintState}
    return ctx.finish(outcome="success", metrics={"n_candidates": len(results), "n_checks": states,
                                                  "unknown_rate": unknown_rates(results)})
