"""E06-REQ-21: the CT-17 cache holds one row per training pair with ESCI logits, rank score and its SHA-256."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import torch
from transformers import AutoTokenizer

from substituterank.models.cross_encoder import encode
from substituterank.models.multitask_ranker import LABEL_ORDER, MultiTaskRanker, expected_gain
from substituterank.retrieval.manifests import sha256_file
from substituterank.training import teacher_cache as tc
from tests.distill_fixture import TEACHER_ID, tiny_teacher, tiny_teacher_base, triplet_rows

pytestmark = [pytest.mark.smoke, pytest.mark.fixture]

CPU = torch.device("cpu")
SPLIT_HASH = "a" * 64


def test_cache_rows_and_hash(tmp_path: Path):
    teacher = tiny_teacher(tmp_path / "teacher", tiny_teacher_base(tmp_path / "base"))
    score, manifest = tc.teacher_scorer(teacher, device=CPU, batch_size=4)
    rows = triplet_rows()
    header = tc.cache_header(manifest, split_manifest_sha256=SPLIT_HASH)
    written = tc.build_cache(rows, score, tmp_path / "cache", header=header,
                             train_ids={"q1", "q2"}, banned=set())

    on_disk = json.loads((tmp_path / "cache" / "MANIFEST.json").read_text())
    assert on_disk == written
    assert on_disk["teacher_artifact_id"] == TEACHER_ID and on_disk["split_manifest_sha256"] == SPLIT_HASH
    assert on_disk["serialization_version"] == "v1-title" and on_disk["label_order"] == LABEL_ORDER
    assert on_disk["n_rows"] == 6 and sha256_file(tmp_path / "cache" / tc.SCORES_FILE) == on_disk["sha256"]

    table = pd.read_parquet(tmp_path / "cache" / tc.SCORES_FILE)
    assert list(table.columns) == ["query_id", "product_id", "logits", "rank_score"]
    assert list(zip(table["query_id"], table["product_id"])) == list(zip(rows["query_id"], rows["product_id"]))
    logits = np.stack(table["logits"].to_numpy())
    model = MultiTaskRanker.load(teacher).eval()
    tok = AutoTokenizer.from_pretrained(str(teacher))
    with torch.inference_mode():
        want = model(**encode(tok, rows["query"].tolist(), rows["text"].tolist(), 32, CPU))["esci_logits"]
    assert logits.shape == (6, 4) and np.allclose(logits, want.numpy(), atol=1e-5)
    probs = torch.softmax(torch.tensor(logits), -1).numpy()  # no rank head: rank score = Σ w_k p_k
    assert np.allclose(table["rank_score"], expected_gain(probs, [1.0, 0.1, 0.01, 0.0]), atol=1e-5)

    _, read = tc.read_cache(tmp_path / "cache", expected={"sha256": on_disk["sha256"],
                                                           "teacher_artifact_id": TEACHER_ID,
                                                           "serialization_version": "v1-title",
                                                           "split_manifest_sha256": SPLIT_HASH})
    assert len(read) == 6
