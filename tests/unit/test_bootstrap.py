"""E02-REQ-44 … REQ-47: paired bootstrap over whole queries."""

from __future__ import annotations

import pytest

from substituterank.evaluation.bootstrap import paired_bootstrap, resample_query_ids
from tests import metrics_3q as fx

pytestmark = pytest.mark.unit
approx = lambda v: pytest.approx(v, abs=5e-7)  # noqa: E731


def _ndcg(run: str) -> dict[str, float]:
    return {q: m["ndcg@10"] for q, m in fx.evaluate(run)["per_query"].items()}


def _settings() -> dict:
    cfg = fx.config()
    return {"n_resamples": cfg["n_resamples"], "seed": cfg["bootstrap_seed"]}


@pytest.mark.fixture
def test_paired_bootstrap_known_inputs():
    out = paired_bootstrap(_ndcg("perfect"), _ndcg("reversed"), **_settings())
    assert out["delta"] == approx(0.450211)
    assert 0.306574 - 1e-6 <= out["ci95_low"] <= 0.450211 <= out["ci95_high"] <= 0.544060 + 1e-6
    assert out["ci_excludes_zero"] is True
    same = paired_bootstrap(_ndcg("perfect"), _ndcg("perfect"), **_settings())
    assert (same["ci95_low"], same["ci95_high"]) == (0.0, 0.0)
    const = paired_bootstrap({"q1": 0.9, "q2": 0.8, "q3": 0.7}, {"q1": 0.7, "q2": 0.6, "q3": 0.5}, **_settings())
    assert (const["ci95_low"], const["ci95_high"]) == (approx(0.2), approx(0.2))
    draws = resample_query_ids(["q1", "q2", "q3"], 1000, 7)
    assert draws.shape == (1000, 3) and set(draws.ravel()) <= {"q1", "q2", "q3"}


def test_resample_settings_recorded_and_deterministic():
    a, b = {"q1": 0.9, "q2": 0.2, "q3": 0.5, "q4": 0.4}, {"q1": 0.3, "q2": 0.6, "q3": 0.5, "q4": 0.1}
    first, again = (paired_bootstrap(a, b, n_resamples=1000, seed=7) for _ in range(2))
    other = paired_bootstrap(a, b, n_resamples=1000, seed=8)
    assert (first["ci95_low"], first["ci95_high"]) == (again["ci95_low"], again["ci95_high"])
    assert (first["ci95_low"], first["ci95_high"]) != (other["ci95_low"], other["ci95_high"])
    assert (first["n_resamples"], first["seed"], first["paired"]) == (1000, 7, True)
    assert other["seed"] == 8


def test_unpaired_queries_raise():
    with pytest.raises(ValueError, match="q3"):
        paired_bootstrap({"q1": 1, "q2": 1, "q3": 1}, {"q1": 1, "q2": 1}, n_resamples=10, seed=7)


@pytest.mark.fixture
def test_per_system_intervals_recorded():
    out = paired_bootstrap(_ndcg("perfect"), _ndcg("reversed"), **_settings())
    assert out["ci95_a"] == [approx(1.0), approx(1.0)]
    assert out["ci95_b"][0] <= out["mean_b"] <= out["ci95_b"][1]
    assert {"ci95_low", "ci95_high", "ci95_a", "ci95_b"} <= set(out)
