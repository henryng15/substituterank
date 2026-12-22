"""E03 story 3.1 smoke rung: trainer, checkpoints, resume, selection, run record and CT-09 on tiny fixtures."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest
import torch
import yaml
from safetensors.torch import load_file

from substituterank.data_processing.serialize import serialize_product
from substituterank.evaluation.gates import check_run_record
from substituterank.retrieval import train_biencoder as tb
from substituterank.retrieval.dense import Encoder
from substituterank.retrieval.manifests import read_manifest, sha256_file
from tests.b2_fixture import b2_trained, copy_config, run_dirs, tiny_bert, train_cfg, train_data  # noqa: F401
from tests.s1_fixture import TINY_REVISION

pytestmark = [pytest.mark.smoke, pytest.mark.fixture]

ENC = {"max_seq_length": 32, "query_prefix": "", "pooling": "cls"}


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tiny_bert(tmp_path_factory.mktemp("base") / "m")


def _train(base: Path, out: Path, n: int = 12, **changes):
    return tb.train(base, train_data(n), train_cfg(**changes), out, seed=13, **ENC)


def _steps(out: Path) -> list[int]:
    return sorted(int(p.name.split("-")[1]) for p in (out / "checkpoints").glob("step-*"))


def _record(run_dir: Path) -> dict:
    return json.loads((run_dir / "run.json").read_text())


def test_loss_decreases_on_tiny_batch(tmp_path: Path):
    base = tiny_bert(tmp_path / "m", dropout=0.0)  # no dropout noise, so 20 steps show the trend
    res = _train(base, tmp_path / "run", n=8, batch_size=4, epochs=10, learning_rate=5e-3)
    assert res.steps == 20 and len(res.losses) == 20 and res.device == "cpu"
    assert res.losses[-1] < res.losses[0]
    curves = [json.loads(line) for line in (tmp_path / "run" / "curves.jsonl").read_text().splitlines()]
    assert [c["step"] for c in curves] == list(range(1, 21))


def test_checkpoint_every_n_steps_and_epoch_end(base: Path, tmp_path: Path):
    res = _train(base, tmp_path / "run", n=10, batch_size=2, checkpoint_every=2)
    assert res.steps == 5 and _steps(tmp_path / "run") == [2, 4, 5]
    assert [c.epoch_end for c in res.checkpoints] == [False, False, True]


def test_checkpoint_save_reload_identical_embeddings(base: Path, tmp_path: Path):
    res = _train(base, tmp_path / "run", n=10, batch_size=2, checkpoint_every=100)
    texts = ["usb c cable 100w", "[TITLE] slim phone case without ring", "white lightning cord"]
    res.model.eval()
    with torch.no_grad():
        before = [tb.embed(res.model, res.tokenizer, [t], max_length=32, pooling="cls") for t in texts]
    enc = Encoder(res.checkpoints[-1].path, max_seq_length=32)
    after = [torch.from_numpy(enc.encode([t], batch_size=1)) for t in texts]
    assert all(torch.equal(b, a) for b, a in zip(before, after))


def test_resume_after_interruption_matches_uninterrupted_run(base: Path, tmp_path: Path):
    kw = {"n": 12, "batch_size": 2, "checkpoint_every": 2}
    run_a = _train(base, tmp_path / "a", **kw)
    assert run_a.steps == 6 and run_a.resumed_from_step is None

    def crash(step: int) -> None:
        if step == 5:
            raise RuntimeError("injected failure at step 5")

    with pytest.raises(RuntimeError, match="injected"):
        tb.train(base, train_data(12), train_cfg(batch_size=2, checkpoint_every=2), tmp_path / "b", seed=13,
                 on_step=crash, **ENC)
    assert _steps(tmp_path / "b") == [2, 4]
    run_b = _train(base, tmp_path / "b", **kw)
    assert run_b.resumed_from_step == 4 and run_b.steps == 6
    a, b = (tmp_path / r / "checkpoints" / "step-000006" for r in ("a", "b"))
    wa, wb = load_file(a / "model.safetensors"), load_file(b / "model.safetensors")
    assert wa.keys() == wb.keys() and all(torch.equal(wa[k], wb[k]) for k in wa)
    sa, sb = (torch.load(p / tb.STATE_FILE, weights_only=True) for p in (a, b))
    assert (sa["epoch"], sa["batch"], sa["step"]) == (sb["epoch"], sb["batch"], sb["step"])
    for ga, gb in zip(sa["optimizer"]["state"].values(), sb["optimizer"]["state"].values()):
        assert all(torch.equal(ga[k], gb[k]) for k in ("exp_avg", "exp_avg_sq"))


def test_checkpoint_selected_on_validation_metric(tmp_path: Path):
    values = {2: 0.40, 4: 0.55, 5: 0.50}
    cands = [tb.Checkpoint(s, tmp_path / f"step-{s}", s == 5) for s in values]
    sel = tb.select_checkpoint(cands, lambda c: (values[c.step], None), split="validation", protocol="P-B",
                               metric="recall@100", labels=["E", "S"])
    assert sel.step == 4 and sel.values == {"step-2": 0.40, "step-4": 0.55, "step-5": 0.50}
    assert "validation" in sel.reason and "recall@100" in sel.reason.lower()
    with pytest.raises(ValueError, match="validation"):
        tb.select_checkpoint(cands, lambda c: (0.0, None), split="test_official", protocol="P-B",
                             metric="recall@100", labels=["E"])


def test_positive_policy_copied_to_run_record(b2_trained):
    cfg_path, run_dir = b2_trained
    rec, train = _record(run_dir), yaml.safe_load(cfg_path.read_text())["train"]
    assert (rec["positive_policy"], rec["w_s"], rec["multi_positive_form"]) == (
        "e_plus_weighted_s", 0.5, "one_row_per_positive") == (
        train["positive_policy"], train["w_s"], train["multi_positive_form"])
    assert rec["temperature"] == train["temperature"]


@pytest.mark.parametrize("change", [{"positive_policy": None}, {"multi_positive_form": "drop"}])
def test_unset_positive_policy_stops_before_step_1(b2_trained, tmp_path: Path, capsys, change):
    cfg = yaml.safe_load(copy_config(b2_trained[0], tmp_path).read_text())
    key = next(iter(change))
    if change[key] == "drop":
        del cfg["train"][key]
    else:
        cfg["train"][key] = None
    (tmp_path / "b2.yaml").write_text(yaml.safe_dump(cfg))
    exp = tmp_path / "experiments"
    rc = tb.main(["--config", str(tmp_path / "b2.yaml"), "--experiments", str(exp), "--tracker", "none"])
    assert rc != 0 and key in capsys.readouterr().err
    assert not list(exp.rglob("checkpoints"))


def test_product_text_only_via_ct05_serializer(b2_trained, tmp_path: Path, monkeypatch):
    cfg_path = b2_trained[0]
    seen = {}
    real_train = tb.train

    def spy(base_dir, data, *a, **kw):
        seen["data"] = data
        return real_train(base_dir, data, *a, **kw)

    monkeypatch.setattr(tb, "train", spy)
    tb.run(copy_config(cfg_path, tmp_path), tmp_path / "experiments")
    processed = Path(yaml.safe_load(Path(yaml.safe_load(cfg_path.read_text())["data_config"]).read_text())
                     ["processed_dir"])
    products = pd.read_parquet(processed / "products.parquet").set_index("product_id")
    texts = seen["data"].products
    assert set(texts) == {"P001", "P002"}
    for pid, text in texts.items():
        assert text == serialize_product(products.loc[pid].to_dict(), version="v1").text
    assert "100W" in texts["P001"] and "Not" in texts["P002"]
    cfg = yaml.safe_load(cfg_path.read_text())
    model_m = read_manifest(Path(cfg["models_dir"]) / cfg["dense"]["artifact_id"])
    index_m = read_manifest(Path(cfg["indexes_dir"]) / cfg["dense"]["index_id"])
    assert model_m["serialization_version"] == index_m["serialization_version"] == "v1"


def test_run_record_carries_rung_and_pair_count(b2_trained):
    rec = _record(b2_trained[1])
    assert rec["rung"] == "smoke" and rec["n_train_pairs"] == 3  # (1,P001,E) (1,P002,S, w 0.5) (2,P001,E)
    tb.check_training_record(rec)
    with pytest.raises(tb.TrainConfigError, match="rung"):
        tb.check_training_record({**rec, "rung": "medium"})


def test_seconds_per_step_recorded_with_hardware(b2_trained):
    rec = _record(b2_trained[1])
    assert rec["seconds_per_step"] > 0 and rec["device"] == "cpu"
    assert {"cpu_model", "logical_cpus", "ram_gb"} <= set(rec["hardware"])


def test_run_record_written_on_success_and_failure(b2_trained, tmp_path: Path):
    rec = _record(b2_trained[1])
    assert rec["outcome"] == "success"
    check_run_record(rec)
    tb.check_training_record(rec)

    def crash(step: int) -> None:
        if step == 2:
            raise RuntimeError("forced failure")

    exp = tmp_path / "experiments"
    with pytest.raises(RuntimeError, match="forced"):
        tb.run(copy_config(b2_trained[0], tmp_path), exp, on_step=crash)
    failed = _record(run_dirs(exp)[0])
    assert failed["outcome"] == "failed" and "forced failure" in failed["error"]
    check_run_record(failed)


def test_ct09_manifest_fields(b2_trained):
    cfg_path, run_dir = b2_trained
    cfg, rec = yaml.safe_load(cfg_path.read_text()), _record(run_dir)
    mdir = Path(cfg["models_dir"]) / cfg["dense"]["artifact_id"]
    m = read_manifest(mdir)
    assert (m["role"], m["embedding_dim"], m["normalization"], m["similarity"]) == ("bi_encoder", 32, "l2", "cosine")
    assert m["base_checkpoint"]["revision"] == TINY_REVISION and m["run_id"] == rec["run_id"]
    assert m["split_manifest_sha256"] == rec["split_manifest_sha256"] is not None
    assert m["serialization_version"] == "v1" and m["selected_step"] == int(rec["selected_checkpoint"].split("-")[1])
    assert m["files"] and all(f["sha256"] == sha256_file(mdir / f["name"]) for f in m["files"])
    assert not (mdir / tb.STATE_FILE).exists()  # optimizer state stays with the run's checkpoints
