"""E05-REQ-73, REQ-81, REQ-82: the extractor trainer pins its backbone, passes a CPU smoke run without network and
resumes from its last checkpoint to the same weights (tiny random-init tagger, fixture lines)."""

from __future__ import annotations

import json
import math
import socket
from pathlib import Path

import pytest
import torch
import yaml
from pytest_socket import SocketBlockedError

from substituterank.constraints import train_extractor as te
from substituterank.retrieval.manifests import read_manifest, sha256_file
from tests.conftest import REPO_ROOT
from tests.extractor_fixture import SENTENCES, SMALL_REVISION, extractor_config, tiny_tagger_base

pytestmark = pytest.mark.smoke

MANIFEST = {"artifact_id": "extractor-tiny", "base_checkpoint": {"model_id": "tiny", "revision": "tiny-s13"},
            "run_id": "20261222-000000-constraints-neural-extractor-s13", "split_manifest_sha256": "f" * 64,
            "serialization_version": "normalized-text", "max_seq_len": 32}


def fit_config(base: Path) -> dict:
    """4 steps: 2 sentences, batch 1, 2 epochs, a checkpoint every 2 steps."""
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "extractor.yaml").read_text())
    cfg["model"].update(model_dir=str(base), max_seq_len=32)
    cfg["train"].update(batch_size=1, epochs=2, lr=1e-3, warmup_ratio=0.0)
    cfg["checkpoint"]["every_steps"] = 2
    return te.check_config(cfg)


def _fit(base: Path, out: Path, device: str = "cpu") -> te.FitResult:
    return te.fit(base, SENTENCES, fit_config(base), out, device=torch.device(device), manifest=MANIFEST)


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tiny_tagger_base(tmp_path_factory.mktemp("tagger"))


def test_backbone_pinned_by_revision(tmp_path: Path, monkeypatch):
    """End to end on esci_tiny: rule-labelled train lines, the run record and the CT-09 artifact manifest."""
    path = extractor_config(tmp_path, max_steps=2)
    run = te.train(path, tmp_path / "experiments")
    record = json.loads((run / "run.json").read_text())
    assert record["outcome"] == "success" and record["base_checkpoint_revision"] == SMALL_REVISION
    assert record["splits_read"] == ["train"] and record["training_set"]["n_lines_with_spans"] > 0
    art = Path(record["model_dir"])
    m = read_manifest(art)
    assert m["base_checkpoint"] == {"model_id": "microsoft/deberta-v3-small", "revision": SMALL_REVISION}
    assert m["role"] == "query_extractor" and m["run_id"] == record["run_id"]
    assert all(sha256_file(art / f["name"]) == f["sha256"] for f in m["files"])

    def no_download(*_a, **_k):
        raise AssertionError("a download was attempted")

    monkeypatch.setattr(te, "base_model", no_download)
    cfg = yaml.safe_load(path.read_text())
    del cfg["model"]["revision"]
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(te.ExtractorConfigError, match="model.revision"):
        te.train(path, tmp_path / "experiments")
    cfg["model"].update(revision="main", model_dir=None)   # a download needs a 40-hex commit
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(te.ExtractorConfigError, match="model.revision"):
        te.train(path, tmp_path / "experiments")


@pytest.mark.filterwarnings("ignore:A test tried to use socket.socket")
def test_cpu_smoke_run(base: Path, tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    with pytest.raises(SocketBlockedError):   # sockets are blocked, so no download can happen
        socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    result = _fit(base, tmp_path)
    assert result.steps == 4 and all(math.isfinite(v) for v in result.losses)
    assert [c.step for c in result.checkpoints] == [2, 4]
    assert (result.checkpoints[-1].path / "model.safetensors").is_file()
    assert read_manifest(result.checkpoints[-1].path)["step"] == 4


def _resume_check(base: Path, tmp_path: Path, monkeypatch, device: str) -> None:
    full = _fit(base, tmp_path / "full", device)
    real, calls = te.train_step, []

    def killed(*args, **kwargs):
        calls.append(1)
        if len(calls) == 3:
            raise RuntimeError("stopped after step 2")
        return real(*args, **kwargs)

    monkeypatch.setattr(te, "train_step", killed)
    with pytest.raises(RuntimeError, match="stopped after step 2"):
        _fit(base, tmp_path / "cut", device)
    monkeypatch.setattr(te, "train_step", real)
    resumed = _fit(base, tmp_path / "cut", device)
    assert resumed.resumed_from_step == 2 and resumed.steps == 4   # resume starts at step 3
    want, got = full.model.state_dict(), resumed.model.state_dict()
    assert want.keys() == got.keys() and all(torch.equal(want[k], got[k]) for k in want)


def test_resume_from_checkpoint(base: Path, tmp_path: Path, monkeypatch):
    _resume_check(base, tmp_path, monkeypatch, "cpu")


@pytest.mark.gpu
def test_resume_on_gpu(base: Path, tmp_path: Path, monkeypatch):
    if not torch.cuda.is_available():
        pytest.skip("no CUDA device")
    _resume_check(base, tmp_path, monkeypatch, "cuda")


def test_selection_and_compare_end_to_end(tmp_path: Path):
    """Checkpoint choice on the validation portion, then `extraction_eval compare` on the trained artifact; the
    tiny random tagger does not beat the rules, so the report needs and keeps a reason (E05-REQ-78)."""
    from substituterank.constraints import extraction_eval as ee
    from substituterank.constraints.challenge import write_jsonl
    from substituterank.constraints.query_rules import normalize_query

    path = extractor_config(tmp_path, max_steps=2)
    cfg = yaml.safe_load(path.read_text())
    cfg["selection"].update(enabled=True, validation_fraction=0.5)
    path.write_text(yaml.safe_dump(cfg))
    text = normalize_query("phone case without ring")
    lines = [{"side": "query", "id": f"q{i}", "text": text, "annotated": True,
              "spans": [{"attribute": "feature:ring", "span_text": "without ring"}]} for i in range(3, 13)]
    write_jsonl(Path(cfg["extraction_annotations"]), lines)
    run = te.train(path, tmp_path / "experiments")
    record = json.loads((run / "run.json").read_text())
    assert record["splits_read"] == ["train", "validation"] and "validation-portion" in record["selection_reason"]
    assert record["validation_metrics"] and record["heldout_sha256"]
    argv = ["compare", "--config", str(path), "--experiments", str(tmp_path / "experiments")]
    assert ee.main(argv) == 2   # no reason given
    assert ee.main([*argv, "--reason", "fixture: random tiny tagger"]) == 0
    out = sorted((tmp_path / "experiments").glob("*-constraints-extractor-compare-*"))[-1]
    metrics = json.loads((out / "metrics.json").read_text())
    assert metrics["reason"] == "fixture: random tiny tagger" and metrics["wdc_pave"]["status"] == "not_run"
    assert metrics["extractors"]["rules"]["heldout"]["span_f1"]["query"]["feature:ring"]["n_gold"] > 0
    assert json.loads((out / "run.json").read_text())["extractor_selection"]["query"] == "rules"
