"""E02-REQ-70, REQ-72, REQ-74 … REQ-77: the retrieval-only SearchPipeline skeleton (CT-14)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.evaluation import run_baselines as rb
from substituterank.inference.pipeline import SearchPipeline, SearchRequest
from tests.s1_fixture import ABSENT, edit_manifest, variant

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

QUERY = "usb-c cable 100w 2m braided"


@pytest.fixture(scope="module")
def pipeline(s1_workspace: Path) -> SearchPipeline:
    return SearchPipeline.from_config(s1_workspace)


def test_from_config_health(pipeline: SearchPipeline):
    health = pipeline.health
    assert health["status"] == "healthy" and health["refused"] == {}
    ids = {(m["kind"], m["id"]): m["schema_version"] for m in health["manifests"]}
    assert ids == {("index", "b0-bm25"): 1, ("index", "b1-bge-small-flatip"): 1,
                   ("model", "bi_encoder-bge-small-en-v1.5-pretrained"): 1}


def test_b1_eval_stops_on_refused_index(s1_workspace: Path, tmp_path: Path, capsys):
    cfg = variant(s1_workspace, tmp_path)
    edit_manifest(tmp_path / "indexes" / "b1-bge-small-flatip", embedding_dim=16)
    exp = tmp_path / "experiments"
    rc = rb.main(["benchmark", "--config", str(cfg), "--experiments", str(exp), "--tracker", "none"])
    assert rc != 0 and "embedding_dim" in capsys.readouterr().err
    assert not list(exp.rglob("*.jsonl"))


def test_absent_stages_listed(pipeline: SearchPipeline, s1_bench: Path):
    assert pipeline.health["absent_stages"] == ABSENT
    for run in s1_bench.parent.glob("*-eval-b?-validation-s13"):
        assert json.loads((run / "run.json").read_text())["absent_stages"] == ABSENT


def test_stage_timer_keys(pipeline: SearchPipeline):
    t = pipeline.search(SearchRequest(query=QUERY, system="B0")).timings_ms
    assert set(t) == {"retrieve_bm25", "total"}
    assert t["retrieve_bm25"] >= 0 and t["total"] >= t["retrieve_bm25"]


def test_one_branch_per_system(pipeline: SearchPipeline, monkeypatch):
    calls: list[str] = []
    for stage in ("retrieve_bm25", "retrieve_dense"):
        real = getattr(pipeline, stage)
        monkeypatch.setattr(pipeline, stage, lambda req, _s=stage, _f=real: calls.append(_s) or _f(req))
    data = rb.EvalData("validation", ["3", "4"], {"3": "phone case without ring", "4": "65w usb-c cable"},
                       None, "h")  # type: ignore[arg-type]
    for system, stage in (("B0", "retrieve_bm25"), ("B1", "retrieve_dense")):
        calls.clear()
        lines = rb.run_protocol(pipeline, system, "P-B", data, 10, ["P001"])
        assert calls == [stage, stage] and {ln["system_id"] for ln in lines} == {system}


def test_deterministic_order(pipeline: SearchPipeline):
    for system in ("B0", "B1"):
        runs = [[(r.product_id, r.score) for r in pipeline.search(SearchRequest(query=QUERY, system=system,
                                                                               top_k=7)).results]
                for _ in range(2)]
        assert runs[0] == runs[1] and len(runs[0]) == 7
