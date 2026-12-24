"""The E06 story 3 commands end to end on esci_tiny with a stub student: `sweep` serves through
`SearchPipeline.rerank_cascade` and reproduces the B8 pipeline order (AD-2), writes a P-F config whose quality links
resolve, and `select` joins measured rows into the cascade report, the Pareto choice and the S5 verdict. Each
command refuses clearly while its inputs (student, calibrator, L) are missing."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.evaluation import cascade_report as cr
from substituterank.evaluation.protocols import per_query_path, read_per_query
from substituterank.inference.pipeline import SearchPipeline, SearchRequest
from tests.cascade_fixture import (B4_LISTS, RRF_POOL_RETRIEVAL, RRF_POOLS, SWEEP_STUDENT, StubStudent, chain_config,
                                   pf_report)

pytestmark = [pytest.mark.integration, pytest.mark.fixture]


class StoredTeacher:
    artifact_id = "teacher-stub"

    def __init__(self, scores: dict[str, float]):
        self.scores = scores

    def __call__(self, _q, keys):
        return {k: self.scores[k[1]] for k in keys}


def test_sweep_and_select_on_validation(tmp_path: Path):
    cfg_path = chain_config(tmp_path)
    exp = tmp_path / "experiments"
    for missing, code in (("student_dir", "no_student"), ("calibrator_dir", "no_calibrator")):
        with pytest.raises(cr.CascadeRefused, match=code):      # no B7 or calibrator yet: refuse, write no run
            cr.sweep(_with(cfg_path, **{missing: str(tmp_path / "none")}), exp)
    assert sorted(p.name for p in exp.iterdir()) == ["b4pool", "rrf"]   # only the stored input runs
    run = cr.sweep(cfg_path, exp, student=StubStudent(SWEEP_STUDENT))
    metrics = json.loads((run / "metrics.json").read_text())
    lines = {ln["query_id"]: ln for ln in read_per_query(per_query_path(run, "P-B", "validation"))}
    assert [it["product_id"] for it in lines["3"]["ranked"]] == ["P002", "P004", "P005", "P001"]
    assert lines["3"]["signals"]["disagreement"] == pytest.approx(2 / 3) and lines["4"]["signals"]["disagreement"] == 0
    point = metrics["points"]["entropy-r50"]                     # median entropy: query 3 routed, query 4 not
    assert point["routed_fraction"] == 0.5 and metrics["rerank_k"] == 10
    assert point["ndcg@10"] == pytest.approx((lines["3"]["ndcg@10_teacher"] + lines["4"]["ndcg@10_student"]) / 2)
    # AD-2: B8 served by the pipeline at that threshold gives the same lists (routed: the stored B4 list)
    queries = {"3": "phone case without ring", "4": "65w usb-c cable"}
    for q, want in (("3", [p for p, _ in B4_LISTS["3"]]), ("4", [it["product_id"] for it in lines["4"]["ranked"]])):
        pipe = SearchPipeline(student=StubStudent(SWEEP_STUDENT), rerank_k=10, teacher=StoredTeacher(dict(B4_LISTS[q])),
                              cascade={"signal": "entropy", "threshold": point["threshold"], "temperature": 1.0})
        served = pipe.rank_pool(SearchRequest(query=queries[q], system="B8", top_k=10),
                                [(("us", p), 1.0 / (i + 1)) for i, p in enumerate(RRF_POOLS[q])])
        assert [r.product_id for r in served.results] == want
    pf_doc = yaml.safe_load((run / "pf_cascade.yaml").read_text())
    pf = pf_doc["experiments"]["cascade"]["variants"]
    # every variant replays the sweep's pool: the RRF run's indexes and its chosen k, not configs/pf.yaml's base
    assert pf_doc["pipeline"]["dense"] == RRF_POOL_RETRIEVAL["dense"] and pf_doc["pipeline"]["fusion"] == {"k": 7}
    assert pf_doc["pipeline"]["bm25"] == RRF_POOL_RETRIEVAL["bm25"]
    assert set(pf) == {"teacher_only", "student_only", "entropy-r50", "disagreement-r50"}
    assert pf["entropy-r50"]["pipeline"]["rerank"]["cascade"]["threshold"] == point["threshold"]

    report = pf_report(run, exp)
    with pytest.raises(cr.CascadeRefused, match="OQ-3"):
        cr.select(_with(cfg_path, latency_budget_ms=None), report, exp)
    sel = json.loads((cr.select(cfg_path, report, exp) / "metrics.json").read_text())
    rows = {r["label"]: r for r in sel["cascade_report"]["rows"]}
    assert rows["entropy-r50"]["p95_ms"] == 150.0
    assert rows["entropy-r50"]["wrong_route_cost"] == point["wrong_route_cost"]
    chosen = sel["pareto"]["chosen"]   # teacher-only is over L (400 ms); the best nDCG@10 within 200 ms wins
    best = max((p for p in sel["pareto"]["points"] if p["p95_ms"] <= 200), key=lambda p: p["ndcg@10"])
    assert chosen == best["label"] and sel["s5_verdict"]["chosen"] == chosen
    assert set(sel["s5_verdict"]["criteria"]) == {"p95_within_L", "p95_below_teacher_only", "retention"}


def _with(cfg_path: Path, **cascade) -> Path:
    cfg = yaml.safe_load(cfg_path.read_text())
    cfg["cascade"].update(cascade)
    out = cfg_path.with_name("variant.yaml")
    out.write_text(yaml.safe_dump(cfg))
    return out


def test_sweep_refuses_a_pool_it_cannot_match(tmp_path: Path):
    cfg_path = chain_config(tmp_path)
    exp = tmp_path / "experiments"
    (exp / "rrf" / "config.resolved.yaml").unlink()         # the pool's retrieval is unknown: refuse before scoring
    with pytest.raises(cr.CascadeRefused, match="rrf_k"):
        cr.sweep(cfg_path, exp, student=StubStudent(SWEEP_STUDENT))
