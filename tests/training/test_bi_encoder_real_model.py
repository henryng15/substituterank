"""E03-REQ-01 (real model): the approved BGE-small download at the pinned revision outputs 384 dimensions."""

from __future__ import annotations

import pytest
import yaml

from substituterank.retrieval.dense import Encoder, model_dir
from tests.conftest import REPO_ROOT

pytestmark = [pytest.mark.smoke, pytest.mark.slow]


def test_bge_small_outputs_384_dims():
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "b2.yaml").read_text())
    base = model_dir({"model_dir": cfg["train"]["base_model_dir"], "artifact_id": cfg["train"]["base_artifact_id"]},
                     REPO_ROOT / cfg["models_dir"])
    if not (base / "config.json").is_file():
        pytest.skip("BGE-small not downloaded (INV-24: needs the owner's approval)")
    enc = Encoder(base, max_seq_length=cfg["dense"]["max_seq_length"], query_prefix=cfg["dense"]["query_prefix"])
    vecs = enc.encode(["usb c cable 100w", "[TITLE] 100W Braided USB-C Cable", "phone case without ring"])
    assert vecs.shape == (3, 384)
