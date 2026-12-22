"""E05 story 4 fixture: a tiny random-init DeBERTa-shaped tagger (tests/fixtures/tiny_tagger, seed 13, no download)
and the extractor config on the esci_tiny workspace (validation = queries 3, 4). Values are fixture values, not
measurements (D-002)."""

from __future__ import annotations

from pathlib import Path

import torch
import yaml

from substituterank.constraints.neural_extractor import OPERATOR_ORDER, NeuralExtractor, TokenTagger, tag_vocab
from substituterank.constraints.schema import load_registry
from tests.conftest import REPO_ROOT
from tests.s1_fixture import make_workspace

TINY_TAGGER = REPO_ROOT / "tests" / "fixtures" / "tiny_tagger"
SMALL_REVISION = "a36c739020e01763fe789b4b85e2df55d6180012"   # microsoft/deberta-v3-small main, Hub API 2026-12-22
SENTENCES = [  # two hand-made training lines (E05-REQ-81)
    {"side": "query", "id": "q1", "text": "laptop with at least 16 gb ram, not touchscreen",
     "spans": [{"attribute": "ram_gb", "start": 12, "end": 30, "operator": ">=", "polarity": "positive"},
               {"attribute": "touchscreen", "start": 32, "end": 47, "operator": "=", "polarity": "negative"}]},
    {"side": "product", "id": "P001", "text": "100w braided usb-c cable",
     "spans": [{"attribute": "power_w", "start": 0, "end": 4, "operator": "=", "polarity": "positive"},
               {"attribute": "material", "start": 5, "end": 12, "operator": "=", "polarity": "positive"}]},
]


def tiny_tagger_base(target: Path) -> Path:
    from transformers import BertTokenizer, DebertaV2Config, DebertaV2Model

    target.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(13)
    DebertaV2Model(DebertaV2Config.from_json_file(str(TINY_TAGGER / "config.json"))).save_pretrained(str(target))
    BertTokenizer(vocab=str(TINY_TAGGER / "vocab.txt"), do_lower_case=True).save_pretrained(str(target))
    return target


def constant_extractor(base: Path, tag: str = "B-touchscreen", op: str = "=", polarity: int = 0) -> NeuralExtractor:
    """The tiny tagger with its heads biased to one tag, operator and polarity: real decode path, known output."""
    from transformers import AutoTokenizer

    model = TokenTagger.from_base(base, tag_vocab(load_registry()))
    with torch.no_grad():
        for head, index in ((model.tag_head, model.tags.index(tag)), (model.op_head, OPERATOR_ORDER.index(op)),
                            (model.pol_head, polarity)):
            head.weight.zero_()
            head.bias.zero_()
            head.bias[index] = 5.0
    return NeuralExtractor(model, AutoTokenizer.from_pretrained(str(base)), max_len=64, version="tiny-v0")


def extractor_config(root: Path, **train) -> Path:
    """configs/extractor.yaml on the esci_tiny workspace with the tiny base, CPU, outputs under root."""
    retrieval = yaml.safe_load(make_workspace(root / "ws", build=False).read_text())
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "extractor.yaml").read_text())
    cfg.update(data_config=retrieval["data_config"], models_dir=str(root / "models"),
               challenge_root=str(root / "challenge_sets"), extraction_annotations=str(root / "heldout.jsonl"))
    cfg["compute"].update(device="cpu", num_threads=None)
    cfg["model"].update(model_dir=str(tiny_tagger_base(root / "tiny_tagger")), model_id="microsoft/deberta-v3-small",
                        revision=SMALL_REVISION, max_seq_len=32)
    cfg["train"].update({"batch_size": 2, "epochs": 1, "lr": 1e-3, "warmup_ratio": 0.0, **train})
    cfg["checkpoint"]["every_steps"] = 2
    cfg["selection"]["enabled"] = False
    path = root / "extractor.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path
