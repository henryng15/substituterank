"""B5 clean-label plan on the fixture workspace: `train.score_challenge: false` keeps the INV-10 exclusion but
writes no P-D challenge file, and Head 2 of a saved checkpoint is graded on gold pairs beside the rule state.
Tiny random-init models and hand-made rows: values are not measurements (D-002)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import torch
import yaml
from transformers import AutoTokenizer

from substituterank.data_processing.split import read_split_manifest
from substituterank.evaluation import head2_gold as hg
from substituterank.evaluation.eval_data import data_dirs
from substituterank.models.multitask_ranker import CONSTRAINT_ORDER, MultiTaskRanker
from substituterank.training import train_reranker as tr
from tests.head2_fixture import item, write_freeze, write_producer
from tests.teacher_fixture import PRODUCTS, teacher_artifact, teacher_config, tiny_teacher_base

pytestmark = [pytest.mark.integration, pytest.mark.fixture]


@pytest.mark.parametrize("score", [True, False])
def test_score_challenge_flag(tmp_path: Path, score: bool):
    path = teacher_config(tmp_path / "t", heads=["constraint"], epochs=1)
    cfg = yaml.safe_load(path.read_text())
    freeze = write_freeze(tmp_path / "challenge", [
        item("ch-a", "usb-c cable at least 100w", "numeric", {"P001": ["satisfied"], "P002": ["violated"]})])
    split_sha = read_split_manifest(data_dirs(cfg)[1])["split_manifest_sha256"]
    rows = [{"kind": "pair", "query_id": "1", "query": "usb-c cable 100w 2m braided", "product_id": p,
             "constraint_label": label} for p, label in (("P001", "satisfied"), ("P002", "violated"))]
    _, spec = write_producer(tmp_path / "e05", rows, split_sha=split_sha)
    cfg["train"].update(challenge_freeze_manifest=str(freeze), score_challenge=score)
    cfg.update(constraint_labels=spec, selection={**cfg["selection"], "enabled": False})
    cfg["loss"]["lambda_1"] = 1.0
    path.write_text(yaml.safe_dump(cfg))
    run = tr.train(path, tmp_path / "exp", device="cpu")
    rec = json.loads((run / "run.json").read_text())
    assert rec["outcome"] == "success" and rec["score_challenge"] is score
    assert rec["challenge_freeze_manifest"] == str(freeze)   # the exclusion stays either way
    assert ("per_query_pd" in rec) is score and (run / "per_query" / "P-D-challenge.jsonl").exists() is score


GOLD = [{"query_id": "v1", "query": "usb c cable 100w", "product_id": "B001", "label": "satisfied",
         "weak_label": "satisfied"},
        {"query_id": "v1", "query": "usb c cable 100w", "product_id": "B002", "label": "violated",
         "weak_label": None},
        {"query_id": "v2", "query": "phone case without ring", "product_id": "B003", "label": "unknown",
         "weak_label": "violated"}]


def test_gold_report_rules_baseline():
    out = hg.gold_report(GOLD, None)
    assert out["n_pairs"] == 3 and out["n_queries"] == 2 and out["n_rule_parsed"] == 2 and "head2" not in out
    assert out["rules"]["accuracy"] == pytest.approx(1 / 3)   # a null rule state counts as satisfied
    out = hg.gold_report(GOLD, ["satisfied", "violated", "unknown"])
    assert out["head2"]["accuracy"] == 1.0 and out["head2"]["macro_f1"] == 1.0


def test_head2_predictions_from_a_saved_checkpoint(tmp_path: Path):
    base = tiny_teacher_base(tmp_path / "base")
    art = teacher_artifact(tmp_path / "art", base, heads=["esci", "constraint"])
    model = MultiTaskRanker.load(art)
    pred = hg.head2_predictions(model, AutoTokenizer.from_pretrained(str(art)), GOLD, PRODUCTS, max_len=32,
                                batch_size=2, device=torch.device("cpu"))
    assert len(pred) == 3 and set(pred) <= set(CONSTRAINT_ORDER)
    with pytest.raises(ValueError, match="no US catalog text"):
        hg.head2_predictions(model, None, GOLD, {}, max_len=32, batch_size=2, device=torch.device("cpu"))
