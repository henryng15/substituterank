"""E06-REQ-22 (INV-3, INV-10): the cache builder stops on a validation or challenge-set row, naming the query."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from substituterank.data_processing.split import normalize_query
from substituterank.training import teacher_cache as tc
from tests.distill_fixture import triplet_rows

pytestmark = [pytest.mark.gate, pytest.mark.fixture]

HEADER = {"teacher_artifact_id": "t-fix", "split_manifest_sha256": "a" * 64, "serialization_version": "v1-title",
          "label_order": ["E", "S", "C", "I"]}


def _score(rows: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    return np.zeros((len(rows), 4)), np.zeros(len(rows))


def test_cache_refuses_non_training_rows(tmp_path: Path):
    rows = triplet_rows()
    validation = pd.concat([rows, rows.head(1).assign(query_id="qv2")], ignore_index=True)
    with pytest.raises(tc.CacheRowError, match="qv2"):
        tc.build_cache(validation, _score, tmp_path / "a", header=HEADER, train_ids={"q1", "q2"}, banned=set())
    assert not (tmp_path / "a").exists()

    challenge = pd.concat([rows, rows.head(1).assign(query_id="qc1", query="65w usb c cable", product_id="B010")],
                          ignore_index=True)
    banned = {(normalize_query("65W  USB-C cable"), "B010")}
    with pytest.raises(tc.CacheRowError, match="qc1"):
        tc.build_cache(challenge, _score, tmp_path / "b", header=HEADER, train_ids={"q1", "q2", "qc1"},
                       banned=banned)
    assert not (tmp_path / "b").exists()
