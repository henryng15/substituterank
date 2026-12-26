"""Story 3 fixture: a tiny random-init cross-encoder and a B-A0 config over an esci_tiny workspace."""

from __future__ import annotations

from pathlib import Path

import yaml

from tests.conftest import REPO_ROOT
from tests.s1_fixture import TINY_ENCODER, make_workspace

TINY_CROSS_ENCODER = REPO_ROOT / "tests" / "fixtures" / "tiny_cross_encoder"


def tiny_cross_encoder(target: Path) -> Path:
    """Random-init BertForSequenceClassification (hidden 8, one logit); no download."""
    import torch
    from transformers import BertConfig, BertForSequenceClassification, BertTokenizer

    target.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(13)
    config = BertConfig.from_json_file(str(TINY_CROSS_ENCODER / "config.json"))
    BertForSequenceClassification(config).save_pretrained(str(target))
    BertTokenizer(vocab=str(TINY_ENCODER / "vocab.txt"), do_lower_case=True).save_pretrained(str(target))
    return target


def ba0_config(root: Path, retrieval_cfg: Path | None = None, **train) -> Path:
    """B-A0 config on the esci_tiny workspace (validation = queries 3, 4), approvals given, outputs under root."""
    retrieval_cfg = retrieval_cfg or make_workspace(root / "ws", build=False)
    rcfg = yaml.safe_load(Path(retrieval_cfg).read_text())
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "b_a0.yaml").read_text())
    cfg.update(data_config=rcfg["data_config"], evaluation_config=rcfg["evaluation_config"],
               models_dir=str(root / "models"), tracker="none")
    cfg["downloads"]["approved_by"] = "fixture"
    cfg["compute"].update(approved_by="fixture", platform="local")  # the repo config names the Kaggle run
    cfg["model"].update(model_dir=str(tiny_cross_encoder(root / "tiny_ce")), revision="tiny-random-init-s13",
                        max_seq_len=64)
    cfg["train"].update(batch_size=2, warmup_steps=1, eval_every_steps=1, eval_batch_size=4, lr=1e-3, **train)
    path = root / "b_a0.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path
