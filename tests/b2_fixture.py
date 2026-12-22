"""Story 3.1 fixtures: hand-made B2 training pairs, a tiny random-init BERT and a B2 workspace on esci_tiny."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from substituterank.retrieval import train_biencoder as tb
from substituterank.retrieval.train_biencoder import TrainData
from tests.conftest import REPO_ROOT
from tests.s1_fixture import TINY_ENCODER, TINY_REVISION, make_workspace

# Words from tests/fixtures/tiny_encoder/vocab.txt, so no text falls to [UNK].
QUERIES = {"q1": "usb c cable 100w", "q2": "phone case without ring", "q3": "ipad air cable",
           "q4": "wall charger 65w", "q5": "lightning cable 3 ft", "q6": "slim phone case",
           "q7": "braided cable 2m", "q8": "phone ring holder stand", "q9": "usb c charger 100w",
           "q10": "white lightning cord", "q11": "clear phone case", "q12": "gray ipad cable"}
PRODUCTS = {"p1": "[TITLE] 100w braided usb - c cable", "p2": "[TITLE] slim phone case without ring",
            "p3": "[TITLE] usb - c cable for ipad air", "p4": "[TITLE] 65w usb - c wall charger",
            "p5": "[TITLE] lightning cable 3 ft", "p6": "[TITLE] slim clear phone case",
            "p7": "[TITLE] braided cable 2m black", "p8": "[TITLE] phone case with ring holder",
            "p9": "[TITLE] 100w usb - c wall charger", "p10": "[TITLE] white lightning cord",
            "p11": "[TITLE] clear phone case slim", "p12": "[TITLE] gray ipad air cable"}
PAIRS12 = [(f"q{i}", f"p{i}", 1.0) for i in range(1, 13)]


def train_data(n: int = 12) -> TrainData:
    pairs = PAIRS12[:n]
    return TrainData(pairs=pairs, queries={q: QUERIES[q] for q, _, _ in pairs},
                     products={p: PRODUCTS[p] for _, p, _ in pairs},
                     judged={q: {p: "E"} for q, p, _ in pairs})


def tiny_bert(target: Path, *, hidden: int = 32, layers: int = 2, dropout: float = 0.1) -> Path:
    """Random-init BERT from the fixture vocab, seed 13; no download."""
    import torch
    from transformers import BertConfig, BertModel, BertTokenizer

    target.mkdir(parents=True, exist_ok=True)
    config = BertConfig.from_json_file(str(TINY_ENCODER / "config.json"))
    config.update({"hidden_size": hidden, "num_hidden_layers": layers, "num_attention_heads": 2,
                   "intermediate_size": 2 * hidden, "initializer_range": 0.02,
                   "hidden_dropout_prob": dropout, "attention_probs_dropout_prob": dropout})
    torch.manual_seed(13)
    BertModel(config).save_pretrained(str(target))
    BertTokenizer(vocab=str(TINY_ENCODER / "vocab.txt"), do_lower_case=True).save_pretrained(str(target))
    return target


def train_cfg(**changes) -> dict:
    """The `train` section of configs/b2.yaml, sized for the smoke rung."""
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "b2.yaml").read_text())["train"]
    cfg.update({"rung": "smoke", "max_pairs": None, "batch_size": 4, "epochs": 1, "checkpoint_every": 100,
                "learning_rate": 1e-3, "warmup_ratio": 0.0, "device": "cpu", **changes})
    return cfg


def make_b2_workspace(root: Path, **train_changes) -> Path:
    """esci_tiny with B0 and B1 built, a tiny base model, and a b2.yaml pointing at the workspace."""
    s1_cfg = make_workspace(root)
    s1 = yaml.safe_load(s1_cfg.read_text())
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "b2.yaml").read_text())
    base = tiny_bert(root / "models" / "tiny-base")
    cfg.update(data_config=s1["data_config"], evaluation_config=s1["evaluation_config"],
               indexes_dir=s1["indexes_dir"], models_dir=s1["models_dir"], tracker="none")
    cfg["dense"].update(revision=TINY_REVISION, batch_size=4)
    cfg["train"].update(base_model_dir=str(base), rung="smoke", max_pairs=None, batch_size=4, epochs=2,
                        checkpoint_every=1, learning_rate=1e-3, warmup_ratio=0.0, **train_changes)
    cfg["selection"]["checkpoints"] = "all"
    path = root / "b2.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path


def write_challenge(root: Path, query: str, item_id: str = "ch-001") -> Path:
    """A CT-16 freeze manifest with one item."""
    import hashlib

    root.mkdir(parents=True, exist_ok=True)
    items = root / "items.jsonl"
    items.write_text(json.dumps({"item_id": item_id, "version": "v0", "query": query, "candidates": []}) + "\n")
    freeze = {"version": "v0", "n_items": 1, "items_file": items.name,
              "sha256": hashlib.sha256(items.read_bytes()).hexdigest()}
    (root / "FREEZE.json").write_text(json.dumps(freeze))
    return root / "FREEZE.json"


def copy_config(cfg_path: Path, tmp: Path, **train_changes) -> Path:
    """Copy of a b2.yaml with its own indexes and models folders, safe to edit."""
    cfg = yaml.safe_load(cfg_path.read_text())
    for key in ("indexes_dir", "models_dir"):
        shutil.copytree(cfg[key], tmp / key, dirs_exist_ok=True)
        cfg[key] = str(tmp / key)
    cfg["train"].update(train_changes)
    out = tmp / "b2.yaml"
    out.write_text(yaml.safe_dump(cfg))
    return out


def run_dirs(experiments: Path) -> list[Path]:
    return sorted(p.parent for p in Path(experiments).glob("*-retrieval-b2-train-*/run.json"))


@pytest.fixture(scope="module")
def b2_trained(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """(b2.yaml, run folder) of one successful smoke run on the esci_tiny workspace; treat as read-only."""
    root = tmp_path_factory.mktemp("b2")
    cfg = make_b2_workspace(root)
    return cfg, tb.run(cfg, root / "experiments")
