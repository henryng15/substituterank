"""E05-REQ-20 … E05-REQ-29: the deterministic evaluator (CT-08)."""

from __future__ import annotations

import json

import pytest

from substituterank.constraints.evaluator import (
    ConstraintState,
    check_constraint,
    evaluate,
    record_evaluation_run,
)
from substituterank.constraints.product_rules import extract_product
from substituterank.constraints.query_rules import parse_query
from tests.unit.constraints.conftest import CASES, tiny_products

pytestmark = pytest.mark.unit
Q, P, ROWS = CASES["queries"], CASES["products"], CASES["rows"]
S, V, U = "satisfied", "violated", "unknown"


def _rows(name):
    if name in ROWS:
        return ROWS[name]
    product = P[name] if name in P else tiny_products()[name]
    return extract_product(product)


def _states(query, name):
    return [c["state"] for c in evaluate(parse_query(Q[query]), _rows(name), product_id=name)["constraints"]]


def _con(attribute, operator, value):
    return {"attribute": attribute, "operator": operator, "value": value, "hard": True}


def _row(attribute, value):
    return {"attribute": attribute, "value": value, "evidence_field": "title", "evidence_span": [0, 1]}


def test_worked_example_all_satisfied():
    assert _states("Q-LAPTOP", "L-699") == [S, S, S, S]


def test_failing_value_is_violated():
    assert _states("Q-CABLE", "P002") == [V]
    assert _states("Q-CASE", "C-RING") == [V]


def test_missing_evidence_is_unknown():
    for query, name, attribute in [("Q-CABLE", "K-NOWATT", "power_w"), ("Q-LAPTOP", "L-ESCI", "price_usd"),
                                   ("Q-CASE", "C-PLAIN", "feature:ring")]:
        result = evaluate(parse_query(Q[query]), _rows(name))
        (check,) = [c for c in result["constraints"] if c["attribute"] == attribute]
        assert check["state"] == U
        assert check["product_value"] is None and check["evidence_field"] is None


@pytest.mark.fixture
def test_price_always_unknown_on_esci():
    products = tiny_products()
    assert len(products) == 7
    for product in products.values():
        assert check_constraint(_con("price_usd", "<", 800), extract_product(product))["state"] == U


def test_every_operator():
    ops = [">=", ">", "<=", "<", "=", "!="]
    got_100 = [check_constraint(_con("power_w", op, 100), [_row("power_w", 100.0)])["state"] for op in ops]
    got_65 = [check_constraint(_con("power_w", op, 100), [_row("power_w", 65.0)])["state"] for op in ops]
    assert got_100 == [S, V, S, V, S, V]
    assert got_65 == [V, V, S, S, V, S]
    target = _con("connector", "in", ["USB-C", "Lightning"])
    assert check_constraint(target, [_row("connector", "USB-C")])["state"] == S
    assert check_constraint(target, [_row("connector", "USB-A")])["state"] == V
    compat = _con("compatible_with", "compatible_with", "iPhone 15")
    rows_a = [_row("compatible_with", "iPhone 15"), _row("compatible_with", "iPhone 15 Pro")]
    assert check_constraint(compat, rows_a)["state"] == S
    assert check_constraint(compat, [_row("compatible_with", "iPhone 14")])["state"] == U
    assert check_constraint(compat, [])["state"] == U


def test_three_lowercase_states_only():
    seen = set()
    for query, name in [("Q-LAPTOP", "L-699"), ("Q-LAPTOP", "L-ESCI"), ("Q-CABLE", "P002")]:
        result = evaluate(parse_query(Q[query]), _rows(name))
        seen |= {json.loads(json.dumps(c["state"])) for c in result["constraints"]}
    assert seen == {S, V, U}
    assert {s.value for s in ConstraintState} == {S, V, U}
    with pytest.raises(ValueError):
        ConstraintState("maybe")


def _candidates():
    return [(parse_query(Q["Q-LAPTOP"]), "L-ESCI"), (parse_query(Q["Q-COMPOUND"]), "P001"),
            (parse_query(Q["Q-COMPOUND"]), "P002")]


def test_eligible_means_no_violated():
    got = [evaluate(parsed, _rows(name))["eligible"] for parsed, name in _candidates()]
    assert got == [True, True, False]


def test_state_counts():
    got = []
    for parsed, name in _candidates():
        r = evaluate(parsed, _rows(name))
        got.append((r["n_satisfied"], r["n_unknown"], r["n_violated"]))
    assert got == [(3, 1, 0), (2, 0, 0), (1, 0, 1)]


def test_neural_probs_never_overwrite_state():
    probs = {"satisfied": 0.1, "violated": 0.8, "unknown": 0.1}
    result = evaluate(parse_query(Q["Q-LAPTOP"]), _rows("L-699"), neural_probs={"ram_gb": probs})
    (ram,) = [c for c in result["constraints"] if c["attribute"] == "ram_gb"]
    assert ram["state"] == S and ram["neural_constraint_probs"] == probs
    others = [c for c in result["constraints"] if c["attribute"] != "ram_gb"]
    assert all(c["neural_constraint_probs"] is None for c in others)


def test_repeatable_result():
    parsed = parse_query(Q["Q-COMPOUND"])

    def run():
        return json.dumps([evaluate(parsed, _rows(n), product_id=n) for n in ["P001", "P002", "K-NOWATT"]],
                          sort_keys=True).encode()

    assert run() == run()


@pytest.mark.fixture
def test_unknown_rate_per_attribute(tmp_path):
    parsed = parse_query(Q["Q-CABLE"])
    results = [evaluate(parsed, _rows(n), product_id=n) for n in ["P001", "P002", "K-NOWATT"]]
    run_dir = record_evaluation_run(results, experiments_root=tmp_path, repo=tmp_path)
    metrics = json.loads((run_dir / "metrics.json").read_text())
    assert metrics["unknown_rate"]["power_w"] == 0.333333
    assert (run_dir / "run.json").exists()


@pytest.mark.parametrize("value,state", [(0.0381, "satisfied"), (0.038, "satisfied"), (0.05, "violated"),
                                         (45.72, "unknown"), (0.0035, "unknown")])
def test_exact_length_far_from_the_target_is_unknown(value, state):
    got = check_constraint({"attribute": "length_m", "operator": "=", "value": 0.0381},
                           [{"attribute": "length_m", "value": value}])
    assert got["state"] == state
