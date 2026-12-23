"""E06-REQ-41, REQ-42: one precision-table row per configured pair on one student's weights; an unsupported pair
is recorded with its reason. The ONNX fp32 export scores like the PyTorch student."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from substituterank.evaluation.precision_table import table
from substituterank.models.onnx_scorer import OnnxScorer, export
from substituterank.retrieval.manifests import read_manifest
from tests.distill_fixture import tiny_teacher
from tests.teacher_fixture import tiny_teacher_base

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

QUERIES = ["usb c charger", "red running shoes", "usb c charger"]
TEXTS = ["anker usb c charger 65w", "nike red running shoe", "a phone case"]


@pytest.fixture(scope="module")
def student(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("precision")
    return tiny_teacher(root / "student", tiny_teacher_base(root / "base"), artifact_id="s-fix", role="student_ce")


@pytest.fixture(scope="module")
def exported(student: Path) -> dict[str, Path]:
    return {p: (export(student, student.parent / f"s-fix-onnx-{p}", p) and student.parent / f"s-fix-onnx-{p}")
            for p in ("fp32", "int8")}


def test_onnx_fp32_matches_pytorch(student: Path, exported: dict[str, Path]):
    import torch
    from transformers import AutoTokenizer

    from substituterank.models.multitask_ranker import MultiTaskRanker

    model, tok = MultiTaskRanker.load(student).eval(), AutoTokenizer.from_pretrained(str(student))
    with torch.no_grad():
        ref = model(**tok(QUERIES, TEXTS, padding=True, truncation=True, max_length=32, return_tensors="pt"))
    scorer = OnnxScorer.load(exported["fp32"], catalog_version="v1", processed=None, batch_size=2)
    assert np.abs(scorer.logits(QUERIES, TEXTS) - ref["esci_logits"].numpy()).max() < 1e-4
    manifest = read_manifest(exported["int8"])
    assert manifest["backend"] == "onnxruntime" and manifest["precision"] == "int8"
    assert manifest["artifact_id"] == "s-fix-onnx-int8" and manifest["source_artifact_id"] == "s-fix"


def test_one_row_per_pair(student: Path, exported: dict[str, Path]):
    variants = [{"backend": "pytorch", "precision": "fp32", "dir": str(student)},
                *({"backend": "onnxruntime", "precision": p, "dir": str(d)} for p, d in exported.items())]
    scores = iter([(0.45, 0.30, 1.0), (0.45, 0.30, 0.8), (0.44, 0.29, 0.5)])
    rows = table(variants, lambda v: next(scores))
    assert [(r["backend"], r["precision"]) for r in rows] == [(v["backend"], v["precision"]) for v in variants]
    assert len({r["source_model_sha256"] for r in rows}) == 1
    assert [r["delta_ndcg@10"] for r in rows] == pytest.approx([0.0, 0.0, -0.01])


def test_unsupported_pair_recorded(student: Path):
    called = []
    rows = table([{"backend": "pytorch", "precision": "fp32", "dir": str(student)},
                  {"backend": "pytorch", "precision": "fp16", "dir": str(student)}],
                 lambda v: called.append(v["precision"]) or (0.45, 0.3, 1.0))
    assert called == ["fp32"]
    assert rows[1]["status"] == "unsupported" and "fp16" in rows[1]["reason"] and rows[1]["delta_ndcg@10"] is None


def test_pipeline_serves_b7_from_an_onnx_student(s1_workspace: Path, tmp_path: Path):
    """A `student_dir` whose manifest says `onnxruntime` loads the ONNX scorer and serves B7 undegraded."""
    from substituterank.inference.pipeline import SearchPipeline, SearchRequest
    from tests.s1_fixture import variant

    student = tiny_teacher(tmp_path / "student", tiny_teacher_base(tmp_path / "base"), artifact_id="s-tiny",
                           role="student_ce")
    onnx_dir = tmp_path / "s-tiny-onnx-int8"
    export(student, onnx_dir, "int8")
    rerank = {"teacher_dir": None, "student_dir": str(onnx_dir), "rerank_k": 3, "deadline_ms": None,
              "batch_size": 4, "device": "cpu"}
    p = SearchPipeline.from_config(variant(s1_workspace, tmp_path / "w", rerank=rerank))
    response = p.search(SearchRequest(query="usb c cable 100w", system="B7", top_k=3))
    assert p.refused == {} and isinstance(p.student, OnnxScorer) and response.degraded == []
    assert "rerank_student" in response.timings_ms and "s-tiny-onnx-int8" in response.artifacts["model_artifact_ids"]
