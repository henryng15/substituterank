"""E03-REQ-35: GPU checks that run on the pod before any pilot or full training step (`pytest -m gpu tests/training/`)."""

from __future__ import annotations

import math
from pathlib import Path

import pytest
import torch
from safetensors.torch import load_file

from substituterank.retrieval import train_biencoder as tb
from tests.b2_fixture import tiny_bert, train_cfg, train_data

pytestmark = [pytest.mark.gpu, pytest.mark.skipif(not torch.cuda.is_available(), reason="needs CUDA")]

ENC = {"max_seq_length": 32, "query_prefix": "", "pooling": "cls"}
CUDA = {"device": "cuda", "amp": True}


def _train(base: Path, out: Path, **kw):
    return tb.train(base, train_data(12), train_cfg(batch_size=2, checkpoint_every=2, **CUDA), out, seed=13,
                    **ENC, **kw)


def test_mixed_precision_step_finite_loss(tmp_path: Path):
    res = _train(tiny_bert(tmp_path / "m"), tmp_path / "run")
    assert res.device.startswith("cuda") and res.steps == 6
    assert all(math.isfinite(loss) for loss in res.losses)


def test_cuda_resume_after_interrupt(tmp_path: Path):
    base = tiny_bert(tmp_path / "m")
    _train(base, tmp_path / "a")

    def crash(step: int) -> None:
        if step == 5:
            raise RuntimeError("injected failure at step 5")

    with pytest.raises(RuntimeError, match="injected"):
        _train(base, tmp_path / "b", on_step=crash)
    res = _train(base, tmp_path / "b")
    assert res.resumed_from_step == 4 and res.steps == 6
    wa, wb = (load_file(tmp_path / r / "checkpoints" / "step-000006" / "model.safetensors") for r in ("a", "b"))
    assert wa.keys() == wb.keys()
    assert all(torch.allclose(wa[k].float(), wb[k].float(), atol=1e-5) for k in wa)  # CUDA kernels may reorder sums
