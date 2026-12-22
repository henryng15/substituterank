"""E04-REQ-50: Head 2 writes its Satisfied / Violated / Unknown probabilities to `neural_constraint_probs` only.
Tiny random-init teacher: values are not measurements (D-002)."""

from __future__ import annotations

from pathlib import Path

import pytest
import torch
from transformers import AutoTokenizer

from substituterank.models.cross_encoder import encode
from substituterank.models.multitask_ranker import CONSTRAINT_ORDER, MultiTaskRanker, TeacherScorer, with_head2
from tests.teacher_fixture import PRODUCTS, QUERIES, tiny_teacher_base

pytestmark = pytest.mark.unit

CPU = torch.device("cpu")
KEYS = [("us", "B001"), ("us", "B002"), ("us", "B003")]
MANIFEST = {"artifact_id": "teacher-tiny", "gain_weights": [1.0, 0.1, 0.01, 0.0], "max_seq_len": 32}


def test_head2_writes_neural_constraint_probs_only(tmp_path: Path):
    base = tiny_teacher_base(tmp_path / "base")
    tok = AutoTokenizer.from_pretrained(str(base))
    three = MultiTaskRanker.from_base(base, ["esci", "rank", "constraint"]).eval()
    scorer = TeacherScorer(three, tok, PRODUCTS, MANIFEST, batch_size=2, device=CPU)
    probs = scorer.constraint_probs(QUERIES["q1"], KEYS)
    assert CONSTRAINT_ORDER == ["satisfied", "violated", "unknown"]
    matrix = torch.tensor([probs[pid] for _, pid in KEYS])
    assert matrix.shape == (3, 3) and torch.allclose(matrix.sum(1), torch.ones(3, dtype=matrix.dtype), atol=1e-6)

    evaluator = [{"product_id": pid, "eligible": True, "n_satisfied": 1, "n_unknown": 0, "n_violated": 0,
                  "constraints": [{"attribute": "power_w", "state": "satisfied"}]} for _, pid in KEYS]
    out = with_head2(evaluator, lambda: scorer.constraint_probs(QUERIES["q1"], KEYS))
    for before, after in zip(evaluator, out):
        assert list(after["neural_constraint_probs"]) == CONSTRAINT_ORDER
        assert [after["neural_constraint_probs"][s] for s in CONSTRAINT_ORDER] == probs[before["product_id"]]
        assert {k: v for k, v in after.items() if k != "neural_constraint_probs"} == before

    two = MultiTaskRanker.from_base(base, ["esci", "rank"]).eval()   # Head 2 adds a field, never changes the others
    two.load_state_dict({k: v for k, v in three.state_dict().items() if not k.startswith("constraint.")})
    inputs = encode(tok, [QUERIES["q1"]] * 3, [PRODUCTS[p] for _, p in KEYS], 32, CPU)
    with torch.inference_mode():
        (p3, r3), (p2, r2) = three.predict(inputs), two.predict(inputs)
    assert torch.equal(p3, p2) and torch.equal(r3, r2)
