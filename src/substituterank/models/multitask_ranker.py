"""E04 teacher: the multi-task ranker, its losses and samplers, and the CT-09 teacher manifest.

One shared encoder ([CLS] pooled) feeds any non-empty subset of Head 1 (ESCI, 4 classes in `LABEL_ORDER`),
Head 2 (constraint state, 3 classes in `CONSTRAINT_ORDER`, story 3) and Head 3 (one scalar rank score). The score
is Head 3 when it exists, else Σₖ wₖ·pₖ (KDD Cup Task 1 winner). Head 2 only fills `neural_constraint_probs`
(`with_head2`); it never sets a CT-08 `state` (AD-3). `TeacherScorer` is what `SearchPipeline` calls in
`rerank_teacher`, and, for an E06 `student_ce` artifact (the same model on a smaller backbone), in `rerank_student`
(B7) and, through `esci_logits`, in the B8 cascade.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import torch
from safetensors.torch import load_model, save_model
from torch import nn
from transformers import AutoConfig, AutoModel, AutoTokenizer

from substituterank.models.cross_encoder import batched, product_texts
from substituterank.retrieval.manifests import read_manifest, sha256_file, write_manifest

LABEL_ORDER = ["E", "S", "C", "I"]
LABEL_INDEX = {label: i for i, label in enumerate(LABEL_ORDER)}
DEFAULT_GAIN_WEIGHTS = (1.0, 0.1, 0.01, 0.0)
ROLE = "teacher"
STUDENT_ROLE = "student_ce"
ROLES = (ROLE, STUDENT_ROLE)
MODEL_FILE = "model.safetensors"
BUILT_HEADS = ("esci", "rank", "constraint")
CONSTRAINT_ORDER = ["satisfied", "violated", "unknown"]   # CT-08 states, Head 2 output order
Key = tuple[str, str]  # (product_locale, product_id)


class TeacherRefused(ValueError):
    """The teacher manifest fails the serving check (AD-9); `field` names the mismatch."""

    def __init__(self, field: str, message: str):
        self.field = field
        super().__init__(message)


class MultiTaskRanker(nn.Module):
    def __init__(self, backbone: nn.Module, heads: list[str]):
        super().__init__()
        if not heads or set(heads) - set(BUILT_HEADS):
            raise ValueError(f"heads {heads}: a non-empty subset of {list(BUILT_HEADS)}")
        self.backbone, self.heads, self.label_order = backbone, list(heads), list(LABEL_ORDER)
        hidden = backbone.config.hidden_size
        self.dropout = nn.Dropout(getattr(backbone.config, "hidden_dropout_prob", 0.1))
        # created in this order so an esci (+ rank) model initialises exactly as before story 3
        self.esci = nn.Linear(hidden, len(LABEL_ORDER)) if "esci" in heads else None
        self.rank = nn.Linear(hidden, 1) if "rank" in heads else None
        self.constraint = nn.Linear(hidden, len(CONSTRAINT_ORDER)) if "constraint" in heads else None

    @classmethod
    def from_base(cls, path: Path, heads: list[str]) -> MultiTaskRanker:
        """New heads on a pretrained encoder, loaded in fp32 (the DeBERTa-v3 weights are stored in fp16)."""
        return cls(AutoModel.from_pretrained(str(path), dtype=torch.float32), heads)

    @classmethod
    def load(cls, path: Path) -> MultiTaskRanker:
        """A saved teacher or student; the manifest is read first, so an unknown schema stops before any model."""
        manifest = read_manifest(path)
        if manifest.get("role") not in ROLES:
            raise TeacherRefused("role", f"{path}: role {manifest.get('role')!r} is not one of {ROLES}")
        model = cls(AutoModel.from_config(AutoConfig.from_pretrained(str(path))), manifest["heads"])
        load_model(model, str(Path(path) / MODEL_FILE))
        return model

    def forward(self, **inputs: torch.Tensor) -> dict[str, torch.Tensor | None]:
        pooled = self.dropout(self.backbone(**inputs).last_hidden_state[:, 0])
        return {"esci_logits": self.esci(pooled) if self.esci is not None else None,
                "rank": self.rank(pooled).squeeze(-1) if self.rank is not None else None,
                "constraint_logits": self.constraint(pooled) if self.constraint is not None else None}

    def outputs(self, inputs: dict[str, torch.Tensor]) -> dict[str, torch.Tensor | None]:
        """ESCI probabilities (`label_order`), rank score and Head 2 probabilities (`CONSTRAINT_ORDER`); None
        for a head the model lacks."""
        out = self(**inputs)
        soft = lambda x: None if x is None else torch.softmax(x.float(), -1)
        return {"esci": soft(out["esci_logits"]), "rank": None if out["rank"] is None else out["rank"].float(),
                "constraint": soft(out["constraint_logits"])}

    def predict(self, inputs: dict[str, torch.Tensor]) -> tuple[torch.Tensor | None, torch.Tensor | None]:
        """(ESCI probabilities in `label_order` or None, rank score or None)."""
        out = self.outputs(inputs)
        return out["esci"], out["rank"]

    def save_pretrained(self, path: Path | str) -> None:
        Path(path).mkdir(parents=True, exist_ok=True)
        self.backbone.config.save_pretrained(str(path))
        save_model(self, str(Path(path) / MODEL_FILE))


def expected_gain(probs: Any, weights: Any) -> Any:
    """Σₖ wₖ·pₖ over the last axis (labels in `LABEL_ORDER`)."""
    return (np.asarray(probs, dtype=np.float64) * np.asarray(weights, dtype=np.float64)).sum(-1)


def teacher_scores(probs: np.ndarray, rank: np.ndarray | None, weights: Any) -> np.ndarray:
    """Head 3 orders when it exists; otherwise the expected gain does (E04-REQ-02, REQ-03)."""
    return np.asarray(rank, dtype=np.float64) if rank is not None else expected_gain(probs, weights)


def rank_pairs(query_ids: list[str], labels: list[str]) -> list[tuple[int, int]]:
    """(better, worse) row pairs of one query with different labels, E > S > C > I (E04-REQ-04 … REQ-06)."""
    return [(i, j) for i, (qi, li) in enumerate(zip(query_ids, labels))
            for j, (qj, lj) in enumerate(zip(query_ids, labels)) if qi == qj and LABEL_INDEX[li] < LABEL_INDEX[lj]]


def pairwise_loss(s_pos: torch.Tensor, s_neg: torch.Tensor) -> torch.Tensor:
    """mean log(1 + exp(−(s⁺ − s⁻))); 0 without pairs."""
    if s_pos.numel() == 0:
        return s_pos.new_zeros(())
    return nn.functional.softplus(s_neg - s_pos).mean()


def rank_loss(scores: torch.Tensor, query_ids: list[str], labels: list[str]) -> torch.Tensor:
    pairs = rank_pairs(query_ids, labels)
    if not pairs:
        return scores.new_zeros(())
    pos, neg = torch.tensor(pairs, device=scores.device).T
    return pairwise_loss(scores[pos], scores[neg])


def constraint_loss(logits: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    """Cross-entropy over the rows with a constraint label (`target` ≥ 0, index in `CONSTRAINT_ORDER`); rows with
    −1 get zero weight and zero gradient (E04-REQ-52). No labelled row: 0, still on the graph (REQ-53)."""
    mask = target >= 0
    if not bool(mask.any()):
        return logits.sum() * 0.0
    return nn.functional.cross_entropy(logits[mask].float(), target[mask])


def total_loss(heads: list[str], *, lambda_1: float, lambda_2: float, l_esci: torch.Tensor | None,
               l_constraint: torch.Tensor | None = None, l_rank: torch.Tensor | None = None) -> torch.Tensor:
    """L_ESCI + λ₁·L_constraint + λ₂·L_rank over the enabled heads (E04-REQ-07)."""
    terms = [l_esci] if "esci" in heads else []
    if "constraint" in heads:
        terms.append(lambda_1 * l_constraint)
    if "rank" in heads:
        terms.append(lambda_2 * l_rank)
    return sum(terms[1:], terms[0])


def class_weights(counts: dict[str, int], option: str) -> list[float] | None:
    """Per-class weights in `LABEL_ORDER`, ∝ 1/n or 1/√n, scaled to mean 1 per row; None for other options."""
    if option not in ("inverse_frequency", "sqrt_inverse_frequency"):
        return None
    missing = [k for k in LABEL_ORDER if not counts.get(k)]
    if missing:
        raise ValueError(f"no training rows of class {missing}: {option} weights are undefined")
    power = 1.0 if option == "inverse_frequency" else 0.5
    raw = [counts[k] ** -power for k in LABEL_ORDER]
    scale = sum(counts.values()) / sum(w * counts[k] for w, k in zip(raw, LABEL_ORDER))
    return [w * scale for w in raw]


def esci_loss(logits: torch.Tensor, target: torch.Tensor, option: str, *, weight: torch.Tensor | None = None,
              gamma: float = 0.0) -> torch.Tensor:
    """Cross-entropy (class-weighted when `weight` is given) or focal loss (E04-REQ-08)."""
    if option == "focal":
        log_p = torch.log_softmax(logits, -1).gather(1, target[:, None]).squeeze(1)
        return (-(1 - log_p.exp()) ** gamma * log_p).mean()
    return nn.functional.cross_entropy(logits, target, weight=weight)


def balanced_batches(labels: list[str], batch_size: int, rng: np.random.Generator,
                     n_batches: int | None = None) -> list[np.ndarray]:
    """Batches of batch_size/4 rows of each class, each class pool reshuffled when used up."""
    per = batch_size // len(LABEL_ORDER)
    pools = {k: np.flatnonzero(np.asarray(labels) == k) for k in LABEL_ORDER}
    empty = [k for k, p in pools.items() if len(p) == 0]
    if empty:
        raise ValueError(f"balanced sampling needs rows of every class; none of {empty}")
    queue = {k: rng.permutation(p) for k, p in pools.items()}
    out = []
    for _ in range(n_batches if n_batches is not None else len(labels) // batch_size):
        parts = []
        for k in LABEL_ORDER:
            if len(queue[k]) < per:
                queue[k] = np.concatenate([queue[k], rng.permutation(pools[k])])
            parts.append(queue[k][:per])
            queue[k] = queue[k][per:]
        out.append(rng.permutation(np.concatenate(parts)))
    return out


def query_batches(query_ids: list[str], batch_size: int, rng: np.random.Generator) -> list[np.ndarray]:
    """Queries in random order with their rows kept together, cut into full batches (L_rank needs same-query rows)."""
    groups: dict[str, list[int]] = {}
    for i, q in enumerate(query_ids):
        groups.setdefault(q, []).append(i)
    order = [groups[q] for q in groups]
    flat = np.array([i for g in (order[j] for j in rng.permutation(len(order))) for i in g], dtype=np.int64)
    return [flat[b * batch_size:(b + 1) * batch_size] for b in range(len(flat) // batch_size)]


def write_teacher_manifest(directory: Path, model: MultiTaskRanker, fields: dict[str, Any]) -> dict[str, Any]:
    """CT-09 manifest of a saved teacher (or `fields["role"]` student): role, label order, heads and the SHA-256
    of every file (E04-REQ-13)."""
    directory = Path(directory)
    files = sorted(p for p in directory.rglob("*") if p.is_file() and p.name != "MANIFEST.json")
    manifest = {**fields, "role": fields.get("role", ROLE), "label_order": model.label_order, "heads": model.heads,
                **({"constraint_label_order": CONSTRAINT_ORDER} if model.constraint is not None else {}),
                "precision": "fp32", "backend": "pytorch",
                "files": [{"name": str(p.relative_to(directory)), "sha256": sha256_file(p)} for p in files]}
    write_manifest(directory, manifest)
    return read_manifest(directory)


def teacher_mismatch(directory: Path, manifest: dict[str, Any], serving_version: str,
                     role: str = ROLE) -> str | None:
    """First CT-09 field that stops serving this artifact in the `role` slot (AD-9), else None."""
    if manifest.get("role") != role:
        return "role"
    if manifest.get("label_order") != LABEL_ORDER:
        return "label_order"
    if manifest.get("serialization_version") != serving_version:
        return "serialization_version"
    if any(sha256_file(Path(directory) / f["name"]) != f["sha256"] for f in manifest.get("files", [])):
        return "files"
    return None


class TeacherScorer:
    """Scores (query, product key) pairs with a saved teacher for the `rerank_teacher` stage."""

    def __init__(self, model: MultiTaskRanker, tokenizer: Any, texts: dict[str, str], manifest: dict[str, Any], *,
                 batch_size: int, device: torch.device):
        self.model, self.tokenizer, self.texts, self.manifest = model.to(device).eval(), tokenizer, texts, manifest
        self.artifact_id = manifest["artifact_id"]
        self.batch_size, self.device = batch_size, device
        self.gain_weights = list(manifest["gain_weights"])
        self.weights = torch.tensor(self.gain_weights, dtype=torch.float32, device=device)

    @classmethod
    def load(cls, directory: Path, *, catalog_version: str, processed: Path, batch_size: int,
             device: torch.device, role: str = ROLE) -> TeacherScorer:
        """Manifest check first (ManifestError, TeacherRefused), then the model and the US product texts."""
        manifest = read_manifest(directory)
        fields = list(manifest.get("serialization_fields") or [])
        serving = f"{catalog_version}-{'+'.join(fields)}"
        field = teacher_mismatch(directory, manifest, serving, role)
        if field:
            raise TeacherRefused(field, f"{directory}: {role} {field} differs from serving ({serving})")
        model = MultiTaskRanker.load(directory)
        tokenizer = AutoTokenizer.from_pretrained(str(directory))
        return cls(model, tokenizer, product_texts(processed, catalog_version, fields), manifest,
                   batch_size=batch_size, device=device)

    def _score(self, inputs: dict[str, torch.Tensor]) -> torch.Tensor:
        probs, rank = self.model.predict(inputs)
        return rank if rank is not None else probs @ self.weights

    def _batched(self, fn: Callable[[dict], torch.Tensor], query: str, keys: list[Key]) -> np.ndarray:
        if any(locale != "us" for locale, _ in keys):
            raise KeyError("the teacher serves US products only")
        texts = [self.texts[pid] for _, pid in keys]
        return batched(fn, self.model, self.tokenizer, [query] * len(keys), texts, int(self.manifest["max_seq_len"]),
                       self.batch_size, self.device)

    def __call__(self, query: str, keys: list[Key]) -> dict[Key, float]:
        if not keys:
            return {}
        return dict(zip(keys, self._batched(self._score, query, keys).tolist()))

    def esci_logits(self, query: str, keys: list[Key]) -> dict[Key, list[float]]:
        """Raw ESCI-head logits in `label_order` per key: the B8 cascade applies the calibrator's temperature."""
        if not keys:
            return {}
        return dict(zip(keys, self._batched(lambda inputs: self.model(**inputs)["esci_logits"], query, keys).tolist()))

    def constraint_probs(self, query: str, keys: list[Key]) -> dict[str, list[float]] | None:
        """Head 2 probabilities per product_id in `CONSTRAINT_ORDER`; None when the artifact has no Head 2."""
        if self.model.constraint is None:
            return None
        if not keys:
            return {}
        probs = self._batched(lambda inputs: self.model.outputs(inputs)["constraint"], query, keys)
        return {pid: p for (_, pid), p in zip(keys, probs.tolist())}


def with_head2(results: list[dict[str, Any]], head2: Callable[[], dict[str, list[float]] | None] | None
               ) -> list[dict[str, Any]]:
    """Copies of CT-08 candidate results with Head 2's `neural_constraint_probs` ({state: p}); `state`, `eligible`
    and every other field stay as the evaluator wrote them (AD-3, INV-12, E04-REQ-50, REQ-51). Head 2 absent,
    failing or silent on a product: that field is null and no degraded code is added (E04-REQ-57)."""
    try:
        probs = head2() if head2 is not None else None
    except Exception:  # noqa: BLE001 - Head 2 is advisory; the evaluator result stands
        probs = None
    return [{**r, "neural_constraint_probs": dict(zip(CONSTRAINT_ORDER, map(float, probs[r["product_id"]])))
             if probs and r.get("product_id") in probs else None} for r in results]
