"""E04-REQ-28 smoke rung on the rented pod: the tiny teacher on CUDA with bf16 autocast, interrupted and resumed;
E04-REQ-58 (story 3): one three-head step. Runs in the teacher pod jobs before any pilot or full step; skips
without CUDA."""

from __future__ import annotations

import math
from pathlib import Path

import pytest
import torch
import yaml
from transformers import AutoTokenizer

from substituterank.models.cross_encoder import encode
from substituterank.models.multitask_ranker import MultiTaskRanker, write_teacher_manifest
from substituterank.retrieval.manifests import read_manifest
from substituterank.training import train_reranker as tr
from tests.teacher_fixture import teacher_config, training_rows

pytestmark = [pytest.mark.gpu, pytest.mark.skipif(not torch.cuda.is_available(), reason="needs CUDA")]

MANIFEST = {"artifact_id": "teacher-tiny", "serialization_version": "v1-title", "max_seq_len": 32}


@pytest.fixture(scope="module")
def cfg(tmp_path_factory: pytest.TempPathFactory) -> dict:
    path = teacher_config(tmp_path_factory.mktemp("gpu"), epochs=1, batch_size=1)
    cfg = tr.check_config(yaml.safe_load(path.read_text()))
    cfg["compute"].update(device="cuda", precision="bf16")
    cfg["checkpoint"]["every_steps"] = 4
    return cfg


def test_mixed_precision_step_and_resume_on_pod(cfg: dict, tmp_path: Path, monkeypatch):
    cuda, base = torch.device("cuda"), Path(cfg["model"]["model_dir"])
    torch.manual_seed(13)
    model = MultiTaskRanker.from_base(base, ["esci", "rank"]).to(cuda).train()
    rows = training_rows()
    rows = rows.loc[[i % len(rows) for i in range(32)]].reset_index(drop=True)
    rows["query_id"] = [f"{q}-{i // 10}" for i, q in enumerate(rows["query_id"])]
    inputs = encode(AutoTokenizer.from_pretrained(str(base)), rows["query"].tolist(), rows["text"].tolist(), 32, cuda)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-2)
    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda s: 1.0)
    losses = [tr.train_step(model, inputs, rows["query_id"].tolist(), rows["esci_label"].tolist(), cfg, optimizer,
                            scheduler, autocast=True) for _ in range(20)]
    assert all(math.isfinite(x) for x in losses) and losses[-1] < losses[0]

    real, calls = tr.train_step, []

    def killed(*args, **kwargs):
        calls.append(1)
        if len(calls) == 7:
            raise RuntimeError("pod lost after step 6")
        return real(*args, **kwargs)

    monkeypatch.setattr(tr, "train_step", killed)
    with pytest.raises(RuntimeError, match="pod lost"):
        tr.fit(base, training_rows(), cfg, tmp_path, device=cuda, manifest=MANIFEST)
    monkeypatch.setattr(tr, "train_step", real)
    resumed = tr.fit(base, training_rows(), cfg, tmp_path, device=cuda, manifest=MANIFEST)
    assert resumed.resumed_from_step == 4 and resumed.steps == 10
    assert next(resumed.model.parameters()).is_cuda


def test_three_head_step_on_pod(cfg: dict, tmp_path: Path):
    cuda, base = torch.device("cuda"), Path(cfg["model"]["model_dir"])
    heads = ["esci", "rank", "constraint"]
    cfg = {**cfg, "heads": heads, "loss": {**cfg["loss"], "lambda_1": 1.0}}
    torch.manual_seed(13)
    model = MultiTaskRanker.from_base(base, heads).to(cuda).train()
    rows = training_rows()
    tok = AutoTokenizer.from_pretrained(str(base))
    inputs = encode(tok, rows["query"].tolist(), rows["text"].tolist(), 32, cuda)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-2)
    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda s: 1.0)
    loss = tr.train_step(model, inputs, rows["query_id"].tolist(), rows["esci_label"].tolist(), cfg, optimizer,
                         scheduler, autocast=True, constraint_labels=[0, -1, 1, -1, 2, -1, -1, 0, -1, -1])
    assert math.isfinite(loss)
    model.save_pretrained(tmp_path / "ckpt")
    write_teacher_manifest(tmp_path / "ckpt", model, MANIFEST)
    assert read_manifest(tmp_path / "ckpt")["heads"] == heads
