"""The E05 SearchPipeline stages `extract`, `verify` and `rank_and_explain` (CT-14; E05-REQ-30 … REQ-37, AD-20).

`extract` is the CT-06 rule parse. `verify` attaches the CT-08 result (story 1's evaluator decides every state,
INV-12, INV-13) and the `soft_score_adjustment` to each candidate. `rank_and_explain` orders eligible
all-Satisfied candidates first, then eligible ones with an Unknown (INV-14), then, under `demote`, the Violated
ones; `filter` moves those to the excluded list. Preferences only adjust scores (INV-15). An unparsed query
keeps the reranked order (FP-3). `explain` fills each candidate's `explanation` from its CT-08 checks with fixed
templates (AD-11; built by E07 story 1, SC-E05-3).

`select_extractor` picks the query extractor with the higher validation span F1 (E05-REQ-79); a neural extractor
that fails to load, or whose parse fails, gives way to the rule extractor (`fallback`, E05-REQ-80).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from substituterank.constraints.evaluator import S, U, V, check_constraint, evaluate
from substituterank.constraints.query_rules import extract_query_rules, parse_query
from substituterank.constraints.schema import FEATURE_PREFIX, attribute_spec, load_registry

POLICIES = ("filter", "demote")
UNKNOWN_POLICIES = ("below_satisfied", "keep")  # INV-14 is the default; `keep` leaves the reranked order
QUERY_UNPARSED = "query_unparsed"
BOUND = {">=": "minimum", ">": "minimum", "<=": "maximum", "<": "maximum"}
HOLDS = {">=": "≥", ">": ">", "<=": "≤", "<": "<", "=": "=", "!=": "≠", "in": "in", "compatible_with": "fits"}
FAILS = {">=": "<", ">": "≤", "<=": ">", "<": "≥", "=": "≠", "!=": "=", "in": "not in"}


def _text(value: Any, unit: str) -> str:
    if isinstance(value, list):
        return "/".join(_text(v, unit) for v in value)
    if isinstance(value, bool):
        return "yes" if value else "no"
    return f"{value:g}{unit}" if isinstance(value, int | float) else str(value)


def explain(checks: list[dict[str, Any]], registry: dict[str, Any] | None = None) -> str:
    """Template text from CT-08 checks: the Violated ones when any (why it fails), else every check in query order,
    e.g. "Fails the minimum-power requirement (65W < 100W)"; no free text and no model output (AD-11)."""
    registry = registry or load_registry()
    if not checks:
        return "No hard constraints to check"

    def line(c: dict[str, Any]) -> str:
        spec, op = attribute_spec(registry, c["attribute"]), c["operator"]
        noun = c["attribute"].removeprefix(FEATURE_PREFIX)
        noun = (noun.rsplit("_", 1)[0] if spec["type"] == "number" else noun).replace("_", " ")
        name = (f"{BOUND[op]}-{noun}" if op in BOUND else f"no-{noun}" if c["target_value"] is False else noun)
        if c["state"] == U:
            return f"No evidence for the {name} requirement"
        unit = spec.get("unit", "")
        verb, sign = ("Fails", FAILS.get(op, "fails")) if c["state"] == V else ("Meets", HOLDS[op])
        values = f"{_text(c['product_value'], unit)} {sign} {_text(c['target_value'], unit)}"
        return f"{verb} the {name} requirement ({values})"

    return "; ".join(line(c) for c in ([c for c in checks if c["state"] == V] or checks))


class ConstraintStage:
    """`rows` maps product_id to its CT-07 attribute rows, or is a function that returns that map for a list of
    product IDs (read per request, so the whole store need not sit in memory); a product without rows gets Unknown
    states (AD-4)."""

    def __init__(self, rows: Mapping[str, list[dict[str, Any]]] | Callable[[list[str]], Mapping[str, list[dict]]], *, policy: str = "filter", soft_weight: float = 0.05,
                 extractor: Callable[[str], dict[str, Any]] = extract_query_rules,
                 registry: dict[str, Any] | None = None, fallback: Callable[[str], dict[str, Any]] | None = None,
                 selection: dict[str, Any] | None = None, unknown_policy: str = "below_satisfied"):
        if unknown_policy not in UNKNOWN_POLICIES:
            raise ValueError(f"unknown_policy {unknown_policy!r} is not one of {', '.join(UNKNOWN_POLICIES)}")
        if policy not in POLICIES:
            raise ValueError(f"violation_policy {policy!r} is not one of {', '.join(POLICIES)}")
        self.rows, self.policy, self.soft_weight = rows, policy, float(soft_weight)
        self.extractor, self.registry = extractor, registry or load_registry()
        self.fallback, self.selection, self.unknown_policy = fallback, selection, unknown_policy

    def extract(self, query: str) -> dict[str, Any]:
        parsed = parse_query(query, self.extractor, self.registry)
        if parsed["parse_status"] == "failed" and self.fallback is not None:
            return {**parse_query(query, self.fallback, self.registry), "fallback_from": parsed["extractor"]}
        return parsed

    def soft_adjustment(self, preferences: list[dict[str, Any]], rows: list[dict[str, Any]]) -> float:
        """+weight per Satisfied preference, -weight per Violated one, 0 for Unknown; never a removal."""
        states = [check_constraint(p, rows, registry=self.registry)["state"] for p in preferences]
        return self.soft_weight * (states.count(S) - states.count(V))

    def verify(self, parsed: dict[str, Any], items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Each item (`product_id`, `score`, ...) gains CT-08 `constraints`, `eligible`, `soft_score_adjustment`."""
        out, rows_of = [], self.rows([it["product_id"] for it in items]) if callable(self.rows) else self.rows
        for it in items:
            rows = list(rows_of.get(it["product_id"], []))
            result = evaluate(parsed, rows, it["product_id"], registry=self.registry)
            out.append({**it, "constraints": result["constraints"], "eligible": result["eligible"],
                        "soft_score_adjustment": self.soft_adjustment(parsed["preferences"], rows)})
        return out

    def rank_and_explain(self, parsed: dict[str, Any], items: list[dict[str, Any]], policy: str | None = None,
                         head: int | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """(results, excluded). Within a tier the first `head` items (the reranked top, one score scale) sort by
        adjusted score, ties by key (CT-14); the rest keep their incoming order below them."""
        policy = policy or self.policy
        if policy not in POLICIES:
            raise ValueError(f"violation_policy {policy!r} is not one of {', '.join(POLICIES)}")
        items = [{**it, "explanation": explain(it["constraints"], self.registry)} for it in items]
        if parsed["parse_status"] != "parsed":
            return list(items), []
        head = len(items) if head is None else head

        def key(pair: tuple[int, dict[str, Any]]) -> tuple:
            i, it = pair
            below = self.unknown_policy == "below_satisfied" and any(c["state"] == U for c in it["constraints"])
            tier = 2 if not it["eligible"] else int(below)
            if i >= head:
                return tier, 1, i
            adjusted = it["score"] + it["soft_score_adjustment"]
            return tier, 0, -adjusted, it.get("product_locale", "us"), it["product_id"]

        ordered = [it for _, it in sorted(enumerate(items), key=key)]
        if policy == "filter":
            return [it for it in ordered if it["eligible"]], [it for it in ordered if not it["eligible"]]
        return ordered, []



def select_extractor(validation_f1: Mapping[str, float], load_neural: Callable[[], Callable[[str], dict[str, Any]]]
                     ) -> tuple[Callable[[str], dict[str, Any]], dict[str, Any]]:
    """(query extractor, selection record). Neural only when its validation span F1 is strictly higher; a neural
    load error serves the rules and is recorded. Pass the rules as the stage `fallback` for call-time errors."""
    selected = "neural" if validation_f1.get("neural", -1.0) > validation_f1["rules"] else "rules"
    selection = {"selected": selected, "served": selected, "validation_span_f1": dict(validation_f1),
                 "load_error": None}
    if selected == "rules":
        return extract_query_rules, selection
    try:
        return load_neural(), selection
    except Exception as exc:  # noqa: BLE001 - any load failure serves the rules (E05-REQ-80)
        selection.update(served="rules", load_error=repr(exc))
        return extract_query_rules, selection
