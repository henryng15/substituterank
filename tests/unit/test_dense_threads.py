"""`dense.num_threads` bounds faiss as well as torch: faiss on every core made each dense query about 16x slower."""

from __future__ import annotations

from types import SimpleNamespace

import faiss
import torch

from substituterank.retrieval import dense


def test_num_threads_bounds_torch_and_faiss(monkeypatch, tmp_path):
    model = torch.nn.Linear(2, 2)
    model.config = SimpleNamespace(hidden_size=2)
    monkeypatch.setattr(dense.AutoModel, "from_pretrained", lambda *_: model)
    monkeypatch.setattr(dense.AutoTokenizer, "from_pretrained", lambda *_: None)
    before = torch.get_num_threads(), faiss.omp_get_max_threads()
    try:
        dense.Encoder(tmp_path, max_seq_length=8, num_threads=2)
        assert (torch.get_num_threads(), faiss.omp_get_max_threads()) == (2, 2)
    finally:
        torch.set_num_threads(before[0])
        faiss.omp_set_num_threads(before[1])
