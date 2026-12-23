"""E06-REQ-41 … 43: the B7 student on ONNX Runtime (fp32, or dynamic INT8), with the `TeacherScorer` interface.

`export` turns a saved PyTorch student (CT-09) into `model.onnx` plus its tokenizer and a manifest that keeps
the student's fields, sets `backend` and `precision`, and names the source weights' SHA-256, so every row of
the precision table points at one set of student weights. `OnnxScorer.load` runs the same AD-9 checks as
`TeacherScorer.load`; the pipeline picks it when the manifest says `backend: onnxruntime`.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import torch

from substituterank.models.cross_encoder import product_texts
from substituterank.models.multitask_ranker import (
    MODEL_FILE,
    STUDENT_ROLE,
    MultiTaskRanker,
    TeacherRefused,
    teacher_mismatch,
)
from substituterank.retrieval.manifests import (
    read_manifest,
    sha256_file,
    write_manifest,
)

ONNX_FILE = "model.onnx"
PRECISIONS = ("fp32", "int8")
INPUTS = ("input_ids", "attention_mask", "token_type_ids")
TOKENIZER_FILES = ("tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "vocab.txt")


class _EsciLogits(torch.nn.Module):
    def __init__(self, model: MultiTaskRanker):
        super().__init__()
        self.model = model

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor, token_type_ids: torch.Tensor):
        return self.model(input_ids=input_ids, attention_mask=attention_mask,
                          token_type_ids=token_type_ids)["esci_logits"]


def export(student_dir: Path, out_dir: Path, precision: str) -> dict[str, Any]:
    """Export the ESCI head of a saved student to ONNX (opset 17, dynamic batch and length); `int8` then applies
    ONNX Runtime dynamic quantization (int8 weights, activations quantized at run time). Returns the manifest."""
    if precision not in PRECISIONS:
        raise ValueError(f"precision {precision!r}: one of {list(PRECISIONS)}")
    src = read_manifest(student_dir)
    if src.get("role") != STUDENT_ROLE or src.get("heads") != ["esci"]:
        raise TeacherRefused("role", f"{student_dir}: only an ESCI-head {STUDENT_ROLE} artifact is exported")
    model = MultiTaskRanker.load(Path(student_dir)).eval()
    out_dir = Path(out_dir)
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    dummy = tuple(torch.ones(2, 8, dtype=torch.long) for _ in INPUTS)
    with tempfile.TemporaryDirectory() as tmp:
        fp32 = Path(tmp) / ONNX_FILE
        torch.onnx.export(_EsciLogits(model), dummy, str(fp32), dynamo=False, opset_version=17,
                          input_names=list(INPUTS), output_names=["esci_logits"],
                          dynamic_axes={**{k: {0: "batch", 1: "seq"} for k in INPUTS}, "esci_logits": {0: "batch"}})
        if precision == "int8":
            from onnxruntime.quantization import QuantType, quantize_dynamic

            quantize_dynamic(str(fp32), str(out_dir / ONNX_FILE), weight_type=QuantType.QInt8)
        else:
            shutil.copyfile(fp32, out_dir / ONNX_FILE)
    for name in TOKENIZER_FILES:
        if (Path(student_dir) / name).is_file():
            shutil.copyfile(Path(student_dir) / name, out_dir / name)
    files = sorted(p for p in out_dir.iterdir() if p.is_file())
    keep = {k: v for k, v in src.items() if k not in ("files", "schema_version")}
    manifest = {**keep, "artifact_id": f"{src['artifact_id']}-onnx-{precision}", "backend": "onnxruntime",
                "precision": precision, "opset": 17, "source_artifact_id": src["artifact_id"],
                "source_model_sha256": sha256_file(Path(student_dir) / MODEL_FILE),
                "files": [{"name": p.name, "sha256": sha256_file(p)} for p in files]}
    write_manifest(out_dir, manifest)
    return read_manifest(out_dir)


class OnnxScorer:
    """Scores (query, product key) pairs with an exported student, for the `rerank_student` stage."""

    model = None  # no torch module: callers that need one (Head 2, the cascade's teacher) use TeacherScorer

    def __init__(self, session: Any, tokenizer: Any, texts: dict[str, str], manifest: dict[str, Any], *,
                 batch_size: int):
        self.session, self.tokenizer, self.texts, self.manifest = session, tokenizer, texts, manifest
        self.artifact_id, self.batch_size = manifest["artifact_id"], batch_size
        self.gain_weights = list(manifest["gain_weights"])
        self.inputs = [i.name for i in session.get_inputs()]

    @classmethod
    def load(cls, directory: Path, *, catalog_version: str, processed: Path | None, batch_size: int,
             role: str = STUDENT_ROLE, num_threads: int | None = None) -> OnnxScorer:
        """Manifest check first (ManifestError, TeacherRefused), then the session and the US product texts."""
        import onnxruntime as ort
        from transformers import AutoTokenizer

        manifest = read_manifest(directory)
        fields = list(manifest.get("serialization_fields") or [])
        serving = f"{catalog_version}-{'+'.join(fields)}"
        field = teacher_mismatch(directory, manifest, serving, role)
        if field:
            raise TeacherRefused(field, f"{directory}: {role} {field} differs from serving ({serving})")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = int(num_threads or torch.get_num_threads())
        session = ort.InferenceSession(str(Path(directory) / ONNX_FILE), opts, providers=["CPUExecutionProvider"])
        tokenizer = AutoTokenizer.from_pretrained(str(directory))
        texts = product_texts(processed, catalog_version, fields) if processed is not None else {}
        return cls(session, tokenizer, texts, manifest, batch_size=batch_size)

    def logits(self, queries: list[str], texts: list[str]) -> np.ndarray:
        """ESCI logits (n, 4) in input order, over length-sorted batches (as `cross_encoder.batched`)."""
        order = np.argsort([-(len(q) + len(t)) for q, t in zip(queries, texts)], kind="stable")
        out = np.empty((len(queries), 4), dtype=np.float64)
        for start in range(0, len(queries), self.batch_size):
            idx = order[start:start + self.batch_size]
            enc = self.tokenizer([queries[i] for i in idx], [texts[i] for i in idx], padding=True, truncation=True,
                                 max_length=int(self.manifest["max_seq_len"]), return_tensors="np")
            feed = {k: enc[k].astype(np.int64) for k in self.inputs}
            out[idx] = self.session.run(None, feed)[0]
        return out

    def probs(self, queries: list[str], texts: list[str]) -> np.ndarray:
        z = self.logits(queries, texts)
        z = np.exp(z - z.max(axis=1, keepdims=True))
        return z / z.sum(axis=1, keepdims=True)

    def _texts(self, keys: list[tuple[str, str]]) -> list[str]:
        if any(locale != "us" for locale, _ in keys):
            raise KeyError("the student serves US products only")
        return [self.texts[pid] for _, pid in keys]

    def __call__(self, query: str, keys: list[tuple[str, str]]) -> dict[tuple[str, str], float]:
        if not keys:
            return {}
        gains = self.probs([query] * len(keys), self._texts(keys)) @ np.asarray(self.gain_weights)
        return dict(zip(keys, gains.tolist()))

    def esci_logits(self, query: str, keys: list[tuple[str, str]]) -> dict[tuple[str, str], list[float]]:
        if not keys:
            return {}
        return dict(zip(keys, self.logits([query] * len(keys), self._texts(keys)).tolist()))

    def constraint_probs(self, query: str, keys: list[tuple[str, str]]) -> None:
        return None  # the exported student carries the ESCI head only
