"""E04-REQ-13 … REQ-17: teacher checkpoints, CT-09 manifest, identical reload, resume and the CPU smoke;
E04-REQ-52 (story 3): the masked constraint loss in training."""

from __future__ import annotations

import socket
from pathlib import Path

import pytest
import torch
import yaml
from pytest_socket import SocketBlockedError
from transformers import AutoTokenizer

from substituterank.models.cross_encoder import encode
from substituterank.models.multitask_ranker import (
    CONSTRAINT_ORDER,
    LABEL_ORDER,
    MultiTaskRanker,
    constraint_loss,
)
from substituterank.retrieval.manifests import read_manifest, sha256_file
from substituterank.retrieval.train_biencoder import list_checkpoints
from substituterank.training import train_reranker as tr
from tests.teacher_fixture import PRODUCTS, QUERIES, TINY_REVISION, teacher_config, training_rows

pytestmark = pytest.mark.smoke

CPU = torch.device("cpu")
MANIFEST = {"artifact_id": "teacher-tiny", "base_checkpoint": {"model_id": "tiny", "revision": TINY_REVISION},
            "run_id": "20261222-000000-reranker-teacher-smoke-s13", "split_manifest_sha256": "f" * 64,
            "serialization_version": "v1-title", "serialization_fields": ["title"], "max_seq_len": 32,
            "gain_weights": [1.0, 0.1, 0.01, 0.0]}


@pytest.fixture(scope="module")
def setup(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict, Path]:
    root = tmp_path_factory.mktemp("teacher")
    path = teacher_config(root, epochs=1, batch_size=1)
    cfg = tr.check_config(yaml.safe_load(path.read_text()))
    cfg["checkpoint"]["every_steps"] = 4
    return cfg, Path(cfg["model"]["model_dir"])


def _fit(setup, out: Path) -> tr.FitResult:
    cfg, base = setup
    return tr.fit(base, training_rows(), cfg, out, device=CPU, manifest=MANIFEST)


def _three(model: MultiTaskRanker, base: Path):
    tok = AutoTokenizer.from_pretrained(str(base))
    inputs = encode(tok, [QUERIES["q1"]] * 3, [PRODUCTS["B001"], PRODUCTS["B002"], PRODUCTS["B003"]], 32, CPU)
    with torch.inference_mode():
        return model.eval().predict(inputs)


@pytest.fixture(scope="module")
def run(setup, tmp_path_factory: pytest.TempPathFactory) -> tuple[tr.FitResult, Path]:
    out = tmp_path_factory.mktemp("fit")
    return _fit(setup, out), out


def test_checkpoint_writes_ct09_manifest(run):
    result, _ = run
    ckpt = result.checkpoints[-1].path
    m = read_manifest(ckpt)
    assert m["schema_version"] == 1 and m["role"] == "teacher" and m["label_order"] == LABEL_ORDER
    assert m["heads"] == ["esci", "rank"] and m["serialization_version"] == "v1-title"
    assert m["base_checkpoint"]["revision"] == TINY_REVISION
    assert m["run_id"] == MANIFEST["run_id"] and m["split_manifest_sha256"] == "f" * 64
    names = {f["name"] for f in m["files"]}
    assert {"model.safetensors", "config.json"} <= names
    for f in m["files"]:
        assert sha256_file(ckpt / f["name"]) == f["sha256"]


def test_save_reload_outputs_identical(run, setup):
    result, _ = run
    base = setup[1]
    before = _three(result.model, base)
    after = _three(MultiTaskRanker.load(result.checkpoints[-1].path), base)
    assert torch.equal(before[0], after[0]) and torch.equal(before[1], after[1])


def test_checkpoint_every_n_steps_and_epoch_end(run):
    result, out = run
    assert result.steps == 10
    assert [c.step for c in list_checkpoints(out / tr.CHECKPOINTS_DIR)] == [4, 8, 10]
    assert [c.epoch_end for c in result.checkpoints] == [False, False, True]


def test_resume_matches_uninterrupted_run(run, setup, tmp_path: Path, monkeypatch):
    full, _ = run
    real, calls = tr.train_step, []

    def killed(*args, **kwargs):
        calls.append(1)
        if len(calls) == 7:
            raise RuntimeError("pod lost after step 6")
        return real(*args, **kwargs)

    monkeypatch.setattr(tr, "train_step", killed)
    with pytest.raises(RuntimeError, match="pod lost"):
        _fit(setup, tmp_path)
    monkeypatch.setattr(tr, "train_step", real)
    resumed = _fit(setup, tmp_path)
    assert resumed.resumed_from_step == 4 and resumed.steps == 10
    want, got = full.model.state_dict(), resumed.model.state_dict()
    assert want.keys() == got.keys() and all(torch.equal(want[k], got[k]) for k in want)


@pytest.mark.filterwarnings("ignore:A test tried to use socket.socket")
def test_smoke_loss_decreases_on_cpu_without_network(setup, monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    with pytest.raises(SocketBlockedError):  # sockets are blocked, so no download can happen
        socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    cfg, base = setup
    torch.manual_seed(13)
    model = MultiTaskRanker.from_base(base, ["esci", "rank"]).train()
    tok = AutoTokenizer.from_pretrained(str(base))
    rows = training_rows()
    rows = rows.loc[[i % len(rows) for i in range(32)]].reset_index(drop=True)
    rows["query_id"] = [f"{q}-{i // 10}" for i, q in enumerate(rows["query_id"])]  # 32 pairs, 4 query groups
    inputs = encode(tok, rows["query"].tolist(), rows["text"].tolist(), 32, CPU)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-2)
    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda s: 1.0)
    losses = [tr.train_step(model, inputs, rows["query_id"].tolist(), rows["esci_label"].tolist(), cfg, optimizer,
                            scheduler) for _ in range(20)]
    assert losses[19] < losses[0]


def test_masked_constraint_loss_smoke(setup):
    """E04-REQ-52 (story 3): 4 rows, 3 without a constraint label; L_total falls and Head 2 learns from row 3 only."""
    cfg, base = setup
    cfg = {**cfg, "heads": ["esci", "rank", "constraint"], "loss": {**cfg["loss"], "lambda_1": 1.0}}
    torch.manual_seed(13)
    model = MultiTaskRanker.from_base(base, cfg["heads"]).train()
    rows = training_rows().iloc[:4]
    inputs = encode(AutoTokenizer.from_pretrained(str(base)), rows["query"].tolist(), rows["text"].tolist(), 32, CPU)
    labels = [-1, -1, CONSTRAINT_ORDER.index("violated"), -1]
    logits = model(**inputs)["constraint_logits"]
    logits.retain_grad()
    constraint_loss(logits, torch.tensor(labels)).backward()
    assert torch.all(logits.grad[[0, 1, 3]] == 0) and torch.any(logits.grad[2] != 0)
    model.zero_grad()
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-2)
    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda s: 1.0)
    losses = [tr.train_step(model, inputs, rows["query_id"].tolist(), rows["esci_label"].tolist(), cfg, optimizer,
                            scheduler, constraint_labels=labels) for _ in range(15)]
    assert losses[-1] < losses[0]
