"""E03-REQ-72 … REQ-77: FP-5 lexical_only, FP-6 dense_only, FP-7 retrieval_unavailable, unknown manifest schema."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from substituterank.evaluation import run_baselines as rb
from substituterank.evaluation.ranking import evaluate_ranking
from substituterank.inference.pipeline import SearchPipeline, SearchRequest
from substituterank.retrieval.fusion import RetrievalUnavailable
from substituterank.retrieval.manifests import ManifestError
from tests.conftest import REPO_ROOT
from tests.s1_fixture import edit_manifest, variant

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

DENSE = "b1-bge-small-flatip"
QUERY = "usb c cable 100w"


def _order(pipeline: SearchPipeline, system: str, top_k: int = 10) -> tuple[list[str], list[str]]:
    response = pipeline.search(SearchRequest(query=QUERY, system=system, top_k=top_k))
    return [r.product_id for r in response.results], response.degraded


def _fail(*_args, **_kwargs):
    raise RuntimeError("branch down")


@pytest.fixture(scope="module")
def pipeline(s1_workspace: Path) -> SearchPipeline:
    return SearchPipeline.from_config(s1_workspace)


@pytest.mark.parametrize("field,value", [("model_revision", "other-sha"), ("embedding_dim", 16),
                                         ("normalization", "none"), ("distance", "l2"),
                                         ("serialization_version", "v2"), ("catalog_sha256", "0" * 64),
                                         ("id_map_sha256", "0" * 64)])
def test_mismatched_index_manifest_starts_lexical_only(s1_workspace: Path, tmp_path: Path, pipeline, field, value):
    cfg = variant(s1_workspace, tmp_path)
    edit_manifest(tmp_path / "indexes" / DENSE, **{field: value})
    degraded = SearchPipeline.from_config(cfg)
    assert degraded.health["degraded"] == ["lexical_only"] and degraded.health["refused"] == {"retrieve_dense": field}
    assert degraded.dense is None and degraded.encoder is None
    ids, modes = _order(degraded, "RRF")
    assert modes == ["lexical_only"] and ids == _order(pipeline, "B0")[0]


@pytest.mark.parametrize("remove", ["folder", "manifest"])
def test_missing_dense_index_starts_lexical_only(s1_workspace: Path, tmp_path: Path, pipeline, remove):
    cfg = variant(s1_workspace, tmp_path)
    if remove == "folder":
        shutil.rmtree(tmp_path / "indexes" / DENSE)
    else:
        (tmp_path / "indexes" / DENSE / "MANIFEST.json").unlink()
    degraded = SearchPipeline.from_config(cfg)
    assert degraded.health["degraded"] == ["lexical_only"] and degraded.dense is None
    ids, modes = _order(degraded, "RRF")
    assert modes == ["lexical_only"] and ids == _order(pipeline, "B0")[0]


def test_bm25_failure_serves_dense_only(pipeline: SearchPipeline, monkeypatch):
    dense_ids = _order(pipeline, "B1")[0]
    monkeypatch.setattr(pipeline, "retrieve_bm25", _fail)
    ids, modes = _order(pipeline, "RRF")
    assert modes == ["dense_only"] and ids == dense_ids


def test_both_branches_fail_raise_retrieval_unavailable(pipeline: SearchPipeline, monkeypatch):
    monkeypatch.setattr(pipeline, "retrieve_bm25", _fail)
    monkeypatch.setattr(pipeline, "retrieve_dense", _fail)
    with pytest.raises(RetrievalUnavailable) as err:
        pipeline.search(SearchRequest(query=QUERY, system="RRF"))
    assert err.value.code == "retrieval_unavailable"


def test_evaluation_counts_retrieval_unavailable_as_failed(pipeline: SearchPipeline, monkeypatch):
    texts = {"q1": QUERY, "q2": "phone case without ring", "q3": "65w usb-c cable"}
    for stage in ("retrieve_bm25", "retrieve_dense"):
        real = getattr(pipeline, stage)
        monkeypatch.setattr(pipeline, stage, lambda req, _f=real: _fail() if req.query == texts["q2"] else _f(req))
    data = rb.EvalData("validation", list(texts), texts, None, "h")  # type: ignore[arg-type]
    ids = [pid for _, pid in pipeline.bm25.keys]  # type: ignore[union-attr]
    lines = rb.run_protocol(pipeline, "RRF", "P-B", data, 100, ids)
    assert [bool(ln.get("failed")) for ln in lines] == [False, True, False]
    assert lines[1]["ranked"] == [] and lines[1]["degraded"] == ["retrieval_unavailable"]
    judged = {q: {ids[0]: "E"} for q in texts}
    eval_cfg = yaml.safe_load((REPO_ROOT / "configs" / "evaluation.yaml").read_text())
    result = evaluate_ranking(lines, judged, {**eval_cfg, "relevant_labels": ["E", "S"]})
    assert result["metrics"]["n_failed"] == 1 and result["metrics"]["n_queries"] == 3
    assert result["per_query"]["q2"]["recall@100"] == 0.0
    assert result["metrics"]["recall@100"] == pytest.approx(sum(r["recall@100"]
                                                                for r in result["per_query"].values()) / 3)


@pytest.mark.parametrize("manifest", ["CT-10", "CT-09"])
def test_unknown_manifest_schema_version_stops(s1_workspace: Path, tmp_path: Path, manifest):
    cfg_path = variant(s1_workspace, tmp_path)
    if manifest == "CT-10":
        edit_manifest(tmp_path / "indexes" / DENSE, schema_version=99)
    else:
        cfg = yaml.safe_load(cfg_path.read_text())
        shutil.copytree(cfg["dense"]["model_dir"], tmp_path / "model")
        cfg["dense"]["model_dir"] = str(tmp_path / "model")
        cfg_path.write_text(yaml.safe_dump(cfg))
        edit_manifest(tmp_path / "model", schema_version=99)
    with pytest.raises(ManifestError, match="schema_version 99"):
        SearchPipeline.from_config(cfg_path)
