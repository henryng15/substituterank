"""E05-REQ-30 … REQ-38, REQ-57, REQ-59 (FP-3, AD-20, INV-12 … INV-15): the `extract`, `verify` and
`rank_and_explain` stages of SearchPipeline (B6-rules = B4 + rules; B6 = B5 + rules) and the evaluation run record.

Stub retrieval and a stub reranker (fixture scores, not measurements): for Q-CABLE the teacher scores
P002 0.9, K-NOWATT 0.8, P001 0.7, K-100 0.6. Attribute rows come from the story 1 rule extractor.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.constraints.query_rules import extract_query_rules
from substituterank.constraints.stage import ConstraintStage
from substituterank.evaluation import b6_report as b6
from substituterank.evaluation.report import ReportError
from substituterank.inference.pipeline import SearchPipeline, SearchRequest
from tests.challenge_fixture import CASES, rows_by_pid
from tests.integration.test_rerank_stage import StubEncoder, StubIndex, StubTeacher

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

POOL = ["P002", "K-NOWATT", "P001", "K-100"]
SCORES = {"P002": 0.9, "K-NOWATT": 0.8, "P001": 0.7, "K-100": 0.6}
Q_CABLE, Q_NONE = CASES["queries"]["Q-CABLE"], CASES["queries"]["Q-NONE"]
ROWS = rows_by_pid()


def broken(text: str) -> dict:
    raise RuntimeError("stub extractor failure")


def pipeline(extractor=extract_query_rules, policy: str = "filter") -> SearchPipeline:
    stage = ConstraintStage(ROWS, policy=policy, extractor=extractor)
    return SearchPipeline(bm25=StubIndex(POOL, "stub-bm25"), dense=StubIndex(POOL, "stub-dense"),
                          encoder=StubEncoder(), teacher=StubTeacher(SCORES), rerank_k=4, constraints=stage)


def search(query: str = Q_CABLE, policy: str | None = None, **kwargs):
    return pipeline(**kwargs).search(SearchRequest(query=query, system="B6-rules", top_k=10, violation_policy=policy))


def ids(results) -> list[str]:
    return [r.product_id for r in results]


def test_extract_feeds_verify(monkeypatch):
    p = pipeline()
    seen = []
    verify = p.constraints.verify
    monkeypatch.setattr(p.constraints, "verify", lambda parsed, items: seen.append(parsed) or verify(parsed, items))
    response = p.search(SearchRequest(query=Q_CABLE, system="B6-rules"))
    parsed = response.parsed
    assert parsed["parse_status"] == "parsed"
    assert [(c["attribute"], c["operator"], c["value"]) for c in parsed["constraints"]] == [("power_w", ">=", 100.0)]
    assert seen == [parsed]
    assert {"extract", "verify", "rank_and_explain"} <= set(response.timings_ms)
    assert {"extract", "verify", "rank_and_explain"} <= set(p.health["loaded_stages"])


def test_verify_attaches_result_to_every_candidate():
    response = search(policy="demote")
    states = {r.product_id: [c["state"] for c in r.constraints] for r in response.results}
    assert states == {"P002": ["violated"], "K-NOWATT": ["unknown"], "P001": ["satisfied"], "K-100": ["satisfied"]}
    for r in response.results:
        check = r.constraints[0]
        assert {"attribute", "operator", "target_value", "product_value", "state", "evidence_field",
                "evidence_span"} <= set(check)
        assert r.eligible is (r.product_id != "P002")


def test_rows_read_per_request_match_rows_in_memory():
    """A loader function (constraints.load: per_request) gives the same states as the in-memory map."""
    asked = []
    lazy = SearchPipeline(bm25=StubIndex(POOL, "stub-bm25"), dense=StubIndex(POOL, "stub-dense"),
                          encoder=StubEncoder(), teacher=StubTeacher(SCORES), rerank_k=4,
                          constraints=ConstraintStage(lambda pids: asked.append(pids) or
                                                      {p: ROWS[p] for p in pids if p in ROWS}, policy="demote"))
    request = SearchRequest(query=Q_CABLE, system="B6-rules", top_k=10)
    states = lambda r: [(x.product_id, [c["state"] for c in x.constraints]) for x in r.results]  # noqa: E731
    assert states(lazy.search(request)) == states(pipeline(policy="demote").search(request))
    assert len(asked) == 1 and sorted(asked[0]) == sorted(POOL)


def test_unknown_ranks_below_all_satisfied():
    order = ids(search(policy="filter").results)
    assert order.index("K-NOWATT") > order.index("P001") and order.index("K-NOWATT") > order.index("K-100")


def test_soft_preference_only_adjusts_score():
    response = search("usb-c cable at least 100W, preferably braided", policy="filter")
    plain = search(policy="filter")
    assert len(response.results) == len(plain.results) == 3
    adj = {r.product_id: r.soft_score_adjustment for r in response.results}
    assert adj["P001"] > 0 and adj["K-100"] == 0
    assert ids(response.excluded) == ["P002"]  # removed for its hard constraint only, never for the preference
    assert response.parsed["preferences"][0]["attribute"] == "material"


def test_filter_moves_violated_to_excluded():
    response = search(policy="filter")
    assert ids(response.results) == ["P001", "K-100", "K-NOWATT"]
    assert ids(response.excluded) == ["P002"] and response.excluded[0].eligible is False


def test_demote_ranks_violated_last():
    response = search(policy="demote")
    assert ids(response.results) == ["P001", "K-100", "K-NOWATT", "P002"] and response.excluded == []


def test_unparsed_query_keeps_reranked_order():
    for response in (search(Q_NONE), search(Q_CABLE, extractor=broken)):
        assert ids(response.results) == POOL and response.excluded == []
    assert search(Q_NONE).parsed["parse_status"] == "empty"
    assert search(Q_CABLE, extractor=broken).parsed["parse_status"] == "failed"


def test_unparsed_query_flagged_degraded():
    assert "query_unparsed" in search(Q_NONE).degraded
    assert "query_unparsed" in search(Q_CABLE, extractor=broken).degraded
    assert "query_unparsed" not in search(Q_CABLE).degraded


def test_b4_has_no_constraint_stages_and_b6_needs_them():
    b4 = pipeline().search(SearchRequest(query=Q_CABLE, system="B4"))
    assert ids(b4.results) == POOL and b4.parsed is None and all(r.constraints is None for r in b4.results)
    bare = SearchPipeline(bm25=StubIndex(POOL, "stub-bm25"), dense=StubIndex(POOL, "stub-dense"),
                          encoder=StubEncoder(), teacher=StubTeacher(SCORES))
    assert "verify" in bare.health["absent_stages"]
    with pytest.raises(RuntimeError, match="constraint stages"):
        bare.search(SearchRequest(query=Q_CABLE, system="B6-rules"))


# --- evaluation through the pipeline (rank_pool) -------------------------------------------------------------

QUERIES = {"q1": Q_CABLE, "q2": "usb-c cable at least 100W, preferably braided", "q3": Q_NONE, "q4": "broken query"}
POOLS = {q: [(("us", p), 0.0) for p in POOL] for q in QUERIES}


def extractor(text: str) -> dict:
    return broken(text) if "broken" in text else extract_query_rules(text)


def evaluation(policy: str) -> dict[str, list[dict]]:
    p = pipeline(extractor=extractor, policy=policy)
    k = {q: 4 for q in QUERIES}
    return {s: b6.run_lines(p, s, QUERIES, POOLS, protocol="P-D", policy=policy, rerank_k=k) for s in b6.SYSTEMS}


def _write(tmp_path: Path, policy: str) -> Path:
    cfg = {"seed": 13, "attribute_store": "fixture", "soft_weight": 0.05}
    return b6.write_run(tmp_path / "experiments", cfg, "fixture.yaml", split="challenge", policy=policy, protocol="P-D",
                        lines=evaluation(policy), metrics={}, n_queries=len(QUERIES), split_manifest_sha256="a" * 64)


def test_run_record_names_policy(tmp_path: Path):
    for policy in ("filter", "demote"):
        run = _write(tmp_path, policy)
        assert json.loads((run / "run.json").read_text())["violation_policy"] == policy
        assert json.loads((run / "metrics.json").read_text())["violation_policy"] == policy


def test_per_query_states_present(tmp_path: Path):
    run = _write(tmp_path, "filter")
    path = json.loads((run / "run.json").read_text())["per_query_outputs"]["B6-rules"]
    lines = [json.loads(x) for x in Path(path).read_text().splitlines()]
    b6.check_states(lines)
    assert all(it["constraint_states"] is not None and isinstance(it["eligible"], bool)
               for ln in lines for it in ln["ranked"])
    lines[0]["ranked"][1].pop("constraint_states")
    with pytest.raises(ReportError, match=lines[0]["ranked"][1]["product_id"]):
        b6.check_states(lines)


def test_extractor_failure_rate_recorded(tmp_path: Path):
    run = _write(tmp_path, "filter")
    assert json.loads((run / "metrics.json").read_text())["query_extractor_failure_rate"] == 0.25


# --- story 4: extractor selection and rule fallback (E05-REQ-79, REQ-80) -------------------------------------------

from substituterank.constraints.stage import select_extractor  # noqa: E402


class StubNeural:
    """A neural query extractor stand-in: the rule parse, so only the record's `extractor` tells them apart."""

    name, version = "neural", "neural-stub"

    def __init__(self, fail: bool = False):
        self.fail = fail

    def __call__(self, text: str) -> dict:
        if self.fail:
            raise RuntimeError("stub neural failure at call time")
        body = extract_query_rules(text)
        for c in body["constraints"] + body["preferences"]:
            c["confidence"] = 0.9
        return body


def selected_pipeline(f1: dict, load) -> SearchPipeline:
    extractor, selection = select_extractor(f1, load)
    stage = ConstraintStage(ROWS, extractor=extractor, fallback=extract_query_rules, selection=selection)
    return SearchPipeline(bm25=StubIndex(POOL, "stub-bm25"), dense=StubIndex(POOL, "stub-dense"),
                          encoder=StubEncoder(), teacher=StubTeacher(SCORES), rerank_k=4, constraints=stage)


def test_extractor_selected_by_validation_f1(tmp_path: Path):
    for f1, want in (({"rules": 0.60, "neural": 0.70}, "neural"), ({"rules": 0.70, "neural": 0.60}, "rules")):
        p = selected_pipeline(f1, StubNeural)
        assert p.search(SearchRequest(query=Q_CABLE, system="B6-rules")).parsed["extractor"] == want
        lines = {s: b6.run_lines(p, s, {"q1": Q_CABLE}, {"q1": POOLS["q1"]}, protocol="P-D", policy="filter",
                                 rerank_k={"q1": 4}) for s in b6.SYSTEMS}
        run = b6.write_run(tmp_path / want, {"seed": 13}, "fixture.yaml", split="challenge", policy="filter",
                           protocol="P-D", lines=lines, metrics={}, n_queries=1, split_manifest_sha256="a" * 64,
                           extra={"extractor_selection": p.constraints.selection})
        record = json.loads((run / "run.json").read_text())["extractor_selection"]
        assert record["selected"] == record["served"] == want and record["validation_span_f1"] == f1


def test_rule_fallback_on_neural_failure():
    def missing():
        raise FileNotFoundError("models/extractor-deberta-v3-base-v0: no manifest")

    for p in (selected_pipeline({"rules": 0.6, "neural": 0.7}, missing),
              selected_pipeline({"rules": 0.6, "neural": 0.7}, lambda: StubNeural(fail=True))):
        parsed = p.search(SearchRequest(query=Q_CABLE, system="B6-rules")).parsed
        assert parsed["extractor"] == "rules" and parsed["parse_status"] == "parsed"
    assert "FileNotFoundError" in selected_pipeline({"rules": 0.6, "neural": 0.7}, missing).constraints.selection[
        "load_error"]
    failed_call = selected_pipeline({"rules": 0.6, "neural": 0.7}, lambda: StubNeural(fail=True))
    assert failed_call.constraints.extract(Q_CABLE)["fallback_from"] == "neural"


# --- story 5: B6 with Head 2 (INV-12) and its tiers (INV-14) -------------------------------------------------------

def _without_head2(lines: list[dict]) -> list[dict]:
    return [{**ln, **{f: [{k: v for k, v in it.items() if k != "neural_constraint_probs"} for it in ln[f]]
                      for f in ("ranked", "excluded") if f in ln}} for ln in lines]


def test_head2_never_changes_state():
    from tests.b6_fixture import StubB5

    k = {q: 4 for q in QUERIES}
    for policy in ("filter", "demote"):
        p = pipeline(policy=policy)
        alone = b6.run_lines(p, "B6", QUERIES, POOLS, protocol="P-D", policy=policy, rerank_k=k)
        plus = b6.run_lines(p, "B6", QUERIES, POOLS, protocol="P-D", policy=policy, rerank_k=k,
                            head2=StubB5().constraint_probs)   # P(violated) 0.7 on every candidate
        assert _without_head2(plus) == alone   # every state, eligibility, order and exclusion is the evaluator's
        items = [it for ln in plus for f in ("ranked", "excluded") for it in ln.get(f, [])]
        assert items and all(it["neural_constraint_probs"] == {"satisfied": 0.2, "violated": 0.7, "unknown": 0.1}
                             for it in items)
        assert all(c["neural_constraint_probs"] is None for it in items for c in it["constraint_states"])


def test_b6_unknown_below_satisfied(tmp_path: Path):
    from tests.b6_fixture import s4_exit

    ws = s4_exit(tmp_path)
    outscored = 0
    for split in ("validation", "challenge"):
        record = json.loads((Path(ws["runs"][split]["filter"]) / "run.json").read_text())
        for ln in map(json.loads, Path(record["per_query_outputs"]["B6"]).read_text().splitlines()):
            if ln["parse_status"] != "parsed":
                continue
            shown = [it for it in ln["ranked"] if it["eligible"]]
            sat = [it for it in shown if all(c["state"] == "satisfied" for c in it["constraint_states"])]
            unk = [it for it in shown if any(c["state"] == "unknown" for c in it["constraint_states"])]
            assert all(u["rank"] > s["rank"] for u in unk for s in sat), ln["query_id"]
            outscored += sum(u["rerank_score"] > s["rerank_score"] for u in unk for s in sat)
    assert outscored > 0  # an Unknown the B5 stub scored higher still ranks below the all-Satisfied product


def test_keep_policy_leaves_unknown_in_its_reranked_place():
    items = [{"product_id": p, "score": s, "soft_score_adjustment": 0.0, "eligible": p != "BAD",
              "constraints": [{"state": state, "attribute": "power_w", "operator": ">=", "target_value": 100,
                               "product_value": None, "evidence_field": None, "evidence_span": None}]}
             for p, s, state in (("UNK", 0.9, "unknown"), ("OK", 0.8, "satisfied"), ("BAD", 0.7, "violated"))]
    parsed = {"parse_status": "parsed"}
    for policy, order in (("keep", ["UNK", "OK"]), ("below_satisfied", ["OK", "UNK"])):
        kept, excluded = ConstraintStage({}, unknown_policy=policy).rank_and_explain(parsed, items)
        assert [i["product_id"] for i in kept] == order and [i["product_id"] for i in excluded] == ["BAD"]
