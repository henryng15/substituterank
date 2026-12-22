"""E04 story 1 fixture: a tiny random-init teacher backbone, synthetic US products and a teacher config.

Hand-made test inputs, not measurements (D-002). Products `B001` … `B005` are keyed (`us`, id); the fused
pool for `q1` is `[B003, B001, B002, B005, B004]`; the challenge list holds one item (`q7`, `B010`).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import yaml

from tests.conftest import REPO_ROOT
from tests.s1_fixture import TINY_ENCODER, make_workspace

TINY_TEACHER = REPO_ROOT / "tests" / "fixtures" / "tiny_teacher"
TINY_REVISION = "tiny-random-init-s13"
PRODUCTS = {"B001": "[TITLE] usb c cable 100w braided 2m", "B002": "[TITLE] usb c wall charger 65w",
            "B003": "[TITLE] phone case black slim", "B004": "[TITLE] phone holder stand",
            "B005": "[TITLE] lightning cable white", "B010": "[TITLE] usb c cable 65w"}
QUERIES = {"q1": "usb c cable 100w", "q2": "phone case without ring", "q7": "65w usb c cable"}
FUSED_Q1 = ["B003", "B001", "B002", "B005", "B004"]
CHALLENGE_PAIR = ("q7", "B010")
ROWS = [("q1", "B001", "E"), ("q1", "B002", "S"), ("q1", "B003", "I"), ("q1", "B005", "C"),
        ("q2", "B003", "E"), ("q2", "B004", "S"), ("q2", "B002", "I"), ("q7", "B010", "E"),
        ("q7", "B002", "S"), ("q7", "B005", "C")]


def tiny_teacher_base(target: Path) -> Path:
    """Random-init 2-layer BertModel (hidden 8) and the fixture tokenizer; no download."""
    import torch
    from transformers import BertConfig, BertModel, BertTokenizer

    target.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(13)
    BertModel(BertConfig.from_json_file(str(TINY_TEACHER / "config.json"))).save_pretrained(str(target))
    BertTokenizer(vocab=str(TINY_ENCODER / "vocab.txt"), do_lower_case=True).save_pretrained(str(target))
    return target


def training_rows() -> pd.DataFrame:
    """The 10 fixture training rows; one of them is the challenge pair (`q7`, `B010`)."""
    return pd.DataFrame([{"query_id": q, "query": QUERIES[q], "product_id": p, "product_locale": "us",
                          "text": PRODUCTS[p], "esci_label": label} for q, p, label in ROWS])


def write_challenge(root: Path, query: str = QUERIES["q7"], product_id: str = "B010") -> Path:
    """A CT-16 freeze manifest with one item holding one candidate."""
    root.mkdir(parents=True, exist_ok=True)
    items = root / "items.jsonl"
    item = {"item_id": "ch-q7", "version": "v0", "query": query,
            "candidates": [{"product_id": product_id, "gold_states": [], "gold_eligible": True}]}
    items.write_text(json.dumps(item) + "\n")
    freeze = {"version": "v0", "n_items": 1, "items_file": items.name,
              "sha256": hashlib.sha256(items.read_bytes()).hexdigest()}
    (root / "FREEZE.json").write_text(json.dumps(freeze))
    return root / "FREEZE.json"


def teacher_config(root: Path, *, heads: list[str] | None = None, **train) -> Path:
    """configs/reranker.yaml on the esci_tiny workspace with the tiny base, fp32 on CPU, outputs under root."""
    retrieval_cfg = make_workspace(root / "ws", build=False)
    rcfg = yaml.safe_load(Path(retrieval_cfg).read_text())
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "reranker.yaml").read_text())
    cfg.update(data_config=rcfg["data_config"], evaluation_config=rcfg["evaluation_config"],
               models_dir=str(root / "models"), tracker="none", heads=heads or ["esci", "rank"])
    cfg["compute"].update(device="cpu", precision="fp32", num_threads=None)
    cfg["model"].update(model_dir=str(tiny_teacher_base(root / "tiny_teacher")), revision=TINY_REVISION,
                        max_seq_len=32)
    cfg["train"].update({"max_pairs": None, "batch_size": 2, "epochs": 2, "lr": 1e-3, "warmup_ratio": 0.0,
                         "eval_batch_size": 4, **train})
    cfg["checkpoint"].update(every_steps=2, prune=False)
    path = root / "reranker.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path


def teacher_artifact(target: Path, base: Path, *, serialization_version: str = "v1-title",
                     heads: list[str] | None = None) -> Path:
    """A random-init tiny teacher saved with its CT-09 manifest, as the trainer writes it."""
    from transformers import AutoTokenizer

    from substituterank.models.multitask_ranker import MultiTaskRanker, write_teacher_manifest

    model = MultiTaskRanker.from_base(base, heads or ["esci", "rank"])
    model.save_pretrained(target)
    AutoTokenizer.from_pretrained(str(base)).save_pretrained(str(target))
    write_teacher_manifest(target, model, {
        "artifact_id": "teacher-tiny", "base_checkpoint": {"model_id": "tiny", "revision": TINY_REVISION},
        "run_id": "fixture", "split_manifest_sha256": "fixture", "serialization_version": serialization_version,
        "serialization_fields": ["title"], "max_seq_len": 32, "gain_weights": [1.0, 0.1, 0.01, 0.0]})
    return target
