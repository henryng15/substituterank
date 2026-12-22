"""E05-REQ-70 … REQ-72, INV-6: BIO decoding, operator and polarity per span, neural CT-06 / CT-07 records and the
signal-preserving word split (tiny random-init tagger, no download)."""

from __future__ import annotations

import pytest
import torch
from transformers import AutoTokenizer

from substituterank.constraints.neural_extractor import (
    NeuralExtractor,
    TokenTagger,
    check_neural_record,
    decode,
    encode_words,
    query_body,
    tag_vocab,
    words,
)
from substituterank.constraints.query_rules import parse_query
from substituterank.constraints.schema import SchemaError, load_registry
from tests.challenge_fixture import CASES, products
from tests.extractor_fixture import constant_extractor, tiny_tagger_base

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory):
    return tiny_tagger_base(tmp_path_factory.mktemp("tagger"))


def test_bio_decode_and_tag_vocabulary(base):
    text = "at least 16 GB RAM"
    ws = words(text)
    spans = decode(ws, ["O", "O", "B-ram_gb", "I-ram_gb", "I-ram_gb"], ["="] * 5, ["positive"] * 5)
    assert [(s["attribute"], text[s["start"]:s["end"]]) for s in spans] == [("ram_gb", "16 GB RAM")]
    vocab = tag_vocab(load_registry())
    assert vocab[0] == "O" and {"B-ram_gb", "I-ram_gb", "B-feature", "I-feature"} <= set(vocab)
    model = TokenTagger.from_base(base, vocab).eval()
    inputs, first = encode_words(AutoTokenizer.from_pretrained(str(base)), [ws], 32, torch.device("cpu"))
    with torch.no_grad():
        tag_logits = model(inputs, first)[0]
    assert tag_logits.shape == (1, len(ws), len(vocab))   # one tag per word, from the schema's BIO vocabulary
    assert model.tags == vocab


def test_span_operator_and_polarity():
    text = "at least 16GB RAM, not touchscreen"
    ws = words(text)   # at least 16 GB RAM , not touchscreen
    tags = ["B-ram_gb", "I-ram_gb", "I-ram_gb", "I-ram_gb", "I-ram_gb", "O", "B-touchscreen", "I-touchscreen"]
    ops = [">=", "=", "=", "=", "=", "=", "=", "="]
    pols = ["positive"] * 6 + ["negative", "positive"]
    spans = decode(ws, tags, ops, pols)
    assert [(s["operator"], s["polarity"]) for s in spans] == [(">=", "positive"), ("=", "negative")]
    body = query_body(text, spans, load_registry())
    assert [(c["attribute"], c["operator"], c["value"]) for c in body["constraints"]] == [
        ("ram_gb", ">=", 16.0), ("touchscreen", "=", False)]
    assert body["exclusions"] == ["touchscreen"]


def test_unknown_operator_rejected():
    with pytest.raises(ValueError, match="'~='"):
        decode(words("16 GB RAM"), ["B-ram_gb", "I-ram_gb", "I-ram_gb"], ["~=", "=", "="], ["positive"] * 3)


def test_neural_records_follow_contracts(base):
    neural = constant_extractor(base)
    parsed = parse_query(CASES["queries"]["Q-LAPTOP"], neural)
    assert parsed["extractor"] == "neural" and parsed["extractor_version"] == "tiny-v0"
    assert parsed["parse_status"] == "parsed" and parsed["constraints"]
    check_neural_record(parsed)
    rows = neural.product_rows(products()["P001"])
    assert rows and {r["extractor"] for r in rows} == {"neural"}
    for row in rows:
        check_neural_record(row)
        assert 0.0 <= row["confidence"] <= 1.0 and row["evidence_field"] in ("title", "bullet", "description")
    with pytest.raises(SchemaError, match="confidence None"):
        check_neural_record({**rows[0], "confidence": None})
    bad = {**parsed, "constraints": [{**parsed["constraints"][0], "confidence": None}]}
    with pytest.raises(SchemaError, match="confidence None"):
        check_neural_record(bad)


def test_tokenizer_keeps_signal(base):
    ws = [w for w, _, _ in words("Phone case without ring, 100W, 6.6 ft")]
    assert {"without", "100", "W", "6.6", "ft"} <= set(ws)
    tok = AutoTokenizer.from_pretrained(str(base))
    enc = tok([w for w in ws], is_split_into_words=True)
    pieces = tok.convert_ids_to_tokens(enc["input_ids"])
    assert tok.unk_token not in pieces
    assert set(enc.word_ids()) - {None} == set(range(len(ws)))   # every word reaches the model
