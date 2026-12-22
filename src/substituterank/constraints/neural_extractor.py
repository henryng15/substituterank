"""Neural BIO attribute extractor (E05 story 4; E05-REQ-70 … REQ-72, INV-6, AD-3).

One DeBERTa-v3 backbone, shared by queries and product text, tags words with BIO attribute tags (`O`,
`B-<attribute>`, `I-<attribute>`: schema attribute names, `feature` for `feature:*`) and gives each word an
operator (the CT-06 set) and a polarity; a span takes both from its first word. Words come from a
signal-preserving split, so numbers, units and negation words survive (INV-6); the subword tokenizer only sees
whole words. The model finds spans; `constraints/` code reads each span's value and unit (AD-3), and a span whose
value it cannot read is dropped. Hard vs soft comes from the rule extractor's clause markers.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import torch
from safetensors.torch import load_model, save_model
from torch import nn
from transformers import AutoConfig, AutoModel, AutoTokenizer

from substituterank.constraints.evaluator import OPERATORS
from substituterank.constraints.product_rules import FIELDS, extract_product
from substituterank.constraints.query_rules import CATEGORY_RE, NUMERIC_RE, SOFT_RE, _clauses
from substituterank.constraints.schema import FEATURE_PREFIX, SchemaError, attribute_spec, load_registry
from substituterank.constraints.units import to_canonical
from substituterank.data_processing.text_normalize import normalize_text
from substituterank.retrieval.manifests import read_manifest

WORD_RE = re.compile(r"\d+(?:[.,]\d+)*|[^\W\d_]+(?:[-'][^\W\d_]+)*|\S")
OPERATOR_ORDER = sorted(OPERATORS)
POLARITIES = ("positive", "negative")
NEGATION = {"not", "no", "without", "non"}
FEATURE = "feature"
ROLE, ROLES = "query_extractor", ["query_extractor", "product_extractor"]   # one shared backbone serves both
MODEL_FILE, LABELS_FILE = "model.safetensors", "extractor_labels.json"
IGNORE = -100


def words(text: str) -> list[tuple[str, int, int]]:
    """(word, start, end) in `text`: `6.6` and `1,000` stay whole, `100W` gives `100` and `W` (INV-6)."""
    return [(m[0], m.start(), m.end()) for m in WORD_RE.finditer(text)]


def tag_name(attribute: str) -> str:
    return FEATURE if attribute.startswith(FEATURE_PREFIX) else attribute


def tag_vocab(registry: dict[str, Any]) -> list[str]:
    names = [tag_name(a) for a in registry["attributes"]]
    return ["O", *(f"{p}-{n}" for n in names for p in "BI")]


def word_labels(ws: list[tuple[str, int, int]], spans: list[dict[str, Any]], tags: list[str]
                ) -> tuple[list[int], list[int], list[int]]:
    """Per-word tag, operator and polarity ids for character `spans`; operator and polarity sit on a span's first
    word only (IGNORE elsewhere, and where a span gives none)."""
    index = {t: i for i, t in enumerate(tags)}
    tag, op, pol = [0] * len(ws), [IGNORE] * len(ws), [IGNORE] * len(ws)
    for sp in spans:
        inside = [i for i, (_, s, e) in enumerate(ws) if s < sp["end"] and e > sp["start"]]
        for k, i in enumerate(inside):
            tag[i] = index[("B-" if k == 0 else "I-") + tag_name(sp["attribute"])]
        if inside:
            op[inside[0]] = OPERATOR_ORDER.index(sp["operator"]) if sp.get("operator") else IGNORE
            pol[inside[0]] = POLARITIES.index(sp["polarity"]) if sp.get("polarity") else IGNORE
    return tag, op, pol


def decode(ws: list[tuple[str, int, int]], tags: list[str], operators: list[str], polarities: list[str],
           confidences: list[float] | None = None) -> list[dict[str, Any]]:
    """Spans `{attribute (tag name), start, end, operator, polarity, confidence}` from per-word outputs; an `I-`
    without a matching open span starts one. An operator outside CT-06 is an error (E05-REQ-71)."""
    confidences = confidences or [1.0] * len(ws)
    spans: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for (_, start, end), tag, op, pol, conf in zip(ws, tags, operators, polarities, confidences):
        if tag == "O":
            cur = None
            continue
        kind, _, attribute = tag.partition("-")
        if kind not in ("B", "I") or not attribute:
            raise ValueError(f"tag {tag!r} is not a BIO tag")
        if kind == "I" and cur is not None and cur["attribute"] == attribute:
            cur["end"], cur["_conf"] = end, cur["_conf"] + [conf]
            continue
        if op not in OPERATORS:
            raise ValueError(f"operator {op!r} is not a CT-06 operator ({', '.join(OPERATOR_ORDER)})")
        if pol not in POLARITIES:
            raise ValueError(f"polarity {pol!r} is not one of {', '.join(POLARITIES)}")
        cur = {"attribute": attribute, "start": start, "end": end, "operator": op, "polarity": pol, "_conf": [conf]}
        spans.append(cur)
    for sp in spans:
        sp["confidence"] = round(float(sum(sp["_conf"]) / len(sp["_conf"])), 6)
        del sp["_conf"]
    return spans


def span_value(spec: dict[str, Any], raw: str, polarity: str) -> tuple[Any, str | None, str | None] | None:
    """(value, canonical unit, raw unit) read by the unit grammar (AD-3); None when the span holds no value."""
    kind = spec["type"]
    if kind == "boolean":
        return polarity == "positive", None, None
    if kind == "number":
        m = NUMERIC_RE.search(raw)
        q = m and (to_canonical(m["price"], "$") if m["price"] else to_canonical(m["num"], m["unit"]))
        return (q[0], q[1], "$" if m["price"] else m["unit"]) if q and q[1] == spec["unit"] else None
    if spec.get("values"):
        flat = re.sub(r"[\s-]", "", raw.lower())
        return next(((v, None, None) for v in spec["values"] if re.sub(r"[\s-]", "", v.lower()) in flat), None)
    return raw.lower(), None, None


def _resolve(sp: dict[str, Any], text: str, registry: dict[str, Any]) -> dict[str, Any] | None:
    """A decoded span as a CT-06 item (without `hard`) or None when no value is readable."""
    raw = text[sp["start"]:sp["end"]]
    attribute = sp["attribute"]
    if attribute == FEATURE:
        term = next((w.lower() for w, _, _ in words(raw) if w.lower() not in NEGATION), None)
        if term is None:
            return None
        attribute = FEATURE_PREFIX + term
    spec = attribute_spec(registry, attribute)
    read = span_value(spec, raw, sp["polarity"])
    if read is None:
        return None
    op = sp["operator"]
    if sp["polarity"] == "negative" and spec["type"] != "boolean" and op == "=":
        op = "!="
    return {"attribute": attribute, "operator": op, "value": read[0], "unit": read[1], "raw_text": raw,
            "unit_raw": read[2], "span": [sp["start"], sp["end"]], "polarity": sp["polarity"],
            "confidence": sp["confidence"]}


def query_body(text: str, spans: list[dict[str, Any]], registry: dict[str, Any]) -> dict[str, Any]:
    """CT-06 body from decoded spans; a span is soft when its clause holds a soft marker (rules' clause split)."""
    clauses = list(_clauses(text))
    items = []
    for sp in spans:
        item = _resolve(sp, text, registry)
        if item is None:
            continue
        clause = [c for offset, c in clauses if offset <= sp["start"]][-1]
        items.append({**item, "hard": SOFT_RE.search(clause) is None})
    constraints = [c for c in items if c["hard"]]
    category = CATEGORY_RE.search(text)
    return {"category": category[1].lower() if category else None, "constraints": constraints,
            "preferences": [c for c in items if not c["hard"]],
            "exclusions": [c["attribute"] for c in constraints if c["polarity"] == "negative"]}


def check_neural_record(record: dict[str, Any]) -> None:
    """E05-REQ-72: a neural CT-06 object or CT-07 row names `extractor` `neural` and a confidence in [0, 1]."""
    if record.get("extractor") != "neural":
        raise SchemaError(f"extractor {record.get('extractor')!r} is not neural")
    items = record["constraints"] + record["preferences"] if "constraints" in record else [record]
    for it in items:
        c = it.get("confidence")
        if isinstance(c, bool) or not isinstance(c, int | float) or not 0.0 <= c <= 1.0:
            raise SchemaError(f"{it.get('attribute')}: neural confidence {c!r} is not a number in [0, 1]")


class TokenTagger(nn.Module):
    """Backbone + three word-level heads: BIO tag, operator, polarity (read at each word's first subtoken)."""

    def __init__(self, backbone: nn.Module, tags: list[str]):
        super().__init__()
        self.backbone, self.tags = backbone, list(tags)
        hidden = backbone.config.hidden_size
        self.dropout = nn.Dropout(getattr(backbone.config, "hidden_dropout_prob", 0.1))
        self.tag_head = nn.Linear(hidden, len(self.tags))
        self.op_head = nn.Linear(hidden, len(OPERATOR_ORDER))
        self.pol_head = nn.Linear(hidden, len(POLARITIES))

    @classmethod
    def from_base(cls, path: Path, tags: list[str]) -> TokenTagger:
        return cls(AutoModel.from_pretrained(str(path), dtype=torch.float32), tags)

    @classmethod
    def load(cls, path: Path) -> TokenTagger:
        labels = json.loads((Path(path) / LABELS_FILE).read_text())
        if labels["operators"] != OPERATOR_ORDER or labels["polarities"] != list(POLARITIES):
            raise ValueError(f"{path}: operator or polarity labels differ from this code's CT-06 set")
        model = cls(AutoModel.from_config(AutoConfig.from_pretrained(str(path))), labels["tags"])
        load_model(model, str(Path(path) / MODEL_FILE))
        return model

    def forward(self, inputs: dict[str, torch.Tensor], first: torch.Tensor) -> tuple[torch.Tensor, ...]:
        """Word-level (tag, operator, polarity) logits, each (batch, words, classes); `first` is each word's first
        subtoken position (-1 for a word cut by truncation or padding)."""
        hidden = self.dropout(self.backbone(**inputs).last_hidden_state)
        idx = first.clamp(min=0).unsqueeze(-1).expand(-1, -1, hidden.size(-1))
        h = hidden.gather(1, idx)
        return self.tag_head(h), self.op_head(h), self.pol_head(h)

    def save_pretrained(self, path: Path | str) -> None:
        Path(path).mkdir(parents=True, exist_ok=True)
        self.backbone.config.save_pretrained(str(path))
        save_model(self, str(Path(path) / MODEL_FILE))
        (Path(path) / LABELS_FILE).write_text(json.dumps({"tags": self.tags, "operators": OPERATOR_ORDER,
                                                          "polarities": list(POLARITIES)}))


def encode_words(tokenizer: Any, batch: list[list[tuple[str, int, int]]], max_len: int, device: torch.device
                 ) -> tuple[dict[str, torch.Tensor], torch.Tensor]:
    """Subword inputs for pre-split words and each word's first subtoken position (-1 when truncated)."""
    enc = tokenizer([[w for w, _, _ in ws] or [""] for ws in batch], is_split_into_words=True, truncation=True,
                    max_length=max_len, padding=True, return_tensors="pt")
    first = torch.full((len(batch), max(1, *(len(ws) for ws in batch))), -1, dtype=torch.long)
    for b in range(len(batch)):
        for t, w in enumerate(enc.word_ids(b)):
            if w is not None and w < len(batch[b]) and first[b, w] < 0:
                first[b, w] = t
    return {k: v.to(device) for k, v in enc.items()}, first.to(device)


class NeuralExtractor:
    """CT-06 query extractor (callable, as `parse_query` expects) and CT-07 product extractor over one tagger."""

    name = "neural"

    def __init__(self, model: TokenTagger, tokenizer: Any, *, max_len: int, version: str,
                 registry: dict[str, Any] | None = None, device: str | torch.device = "cpu"):
        self.device = torch.device(device)
        self.model, self.tokenizer = model.to(self.device).eval(), tokenizer
        self.max_len, self.version, self.registry = int(max_len), version, registry or load_registry()

    @classmethod
    def load(cls, directory: Path, registry: dict[str, Any] | None = None, device: str = "cpu") -> NeuralExtractor:
        """A CT-09 extractor artifact; a missing folder or manifest raises (the stage then serves rules)."""
        manifest = read_manifest(Path(directory))
        if manifest.get("role") != ROLE:
            raise ValueError(f"{directory}: role {manifest.get('role')!r} is not {ROLE}")
        return cls(TokenTagger.load(directory), AutoTokenizer.from_pretrained(str(directory)),
                   max_len=manifest["max_seq_len"], version=manifest["artifact_id"], registry=registry, device=device)

    @torch.inference_mode()
    def spans(self, text: str) -> list[dict[str, Any]]:
        ws = words(text)
        if not ws:
            return []
        inputs, first = encode_words(self.tokenizer, [ws], self.max_len, self.device)
        tag, op, pol = (x[0].float() for x in self.model(inputs, first))
        probs = torch.softmax(tag, -1)
        kept = int((first[0] >= 0).sum())   # words cut by truncation get no tag
        tags = [self.model.tags[i] for i in probs.argmax(-1)[:kept].tolist()] + ["O"] * (len(ws) - kept)
        return decode(ws, tags, [OPERATOR_ORDER[i] for i in op.argmax(-1).tolist()][:len(ws)],
                      [POLARITIES[i] for i in pol.argmax(-1).tolist()][:len(ws)],
                      probs.max(-1).values.tolist()[:len(ws)])

    def __call__(self, text: str) -> dict[str, Any]:
        return query_body(text, self.spans(text), self.registry)

    def product_raw(self, product: dict[str, Any]) -> list[dict[str, Any]]:
        rows = []
        for field, column in FIELDS:
            value = product.get(column)
            text = None if field == "color" or value is None or value != value else normalize_text(value)
            for sp in self.spans(text) if text else []:
                item = _resolve(sp, text, self.registry)
                if item:
                    rows.append({"attribute": item["attribute"], "value": item["value"], "unit": item["unit"],
                                 "raw_text": item["raw_text"], "evidence_field": field,
                                 "evidence_span": item["span"], "confidence": item["confidence"]})
        return rows

    def product_rows(self, product: dict[str, Any]) -> list[dict[str, Any]]:
        """CT-07 rows (`extractor` `neural`, per-row confidence). The color field is not tagged."""
        return extract_product(product, self.product_raw, self.registry, name=self.name, version=self.version)
