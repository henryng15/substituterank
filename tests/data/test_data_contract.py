"""E01-REQ-37, 39, 43, 47: the data contract stops the build."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import pytest

from substituterank.data_processing import data_contract, preprocess
from substituterank.data_processing.data_contract import DataContractError
from substituterank.data_processing.text_normalize import normalize_text
from tests.conftest import load_tiny_frames, tiny_variant

pytestmark = pytest.mark.data

CONFIG = {"seed": 13, "locale": "us", "conflict_rule": "majority"}


def test_non_us_row_fails_build(tmp_path: Path):
    result = preprocess.build(load_tiny_frames(), dict(CONFIG))
    preprocess.write_outputs(result, tmp_path)
    examples = result["examples"]
    bad = pd.concat([examples, examples.head(1).assign(product_locale="es")], ignore_index=True)
    bad.to_parquet(tmp_path / "examples.parquet", index=False)
    with pytest.raises(DataContractError, match="non-US rows: 1"):
        data_contract.check_us_only(bad, "examples")
    assert data_contract.main(["--processed", str(tmp_path)]) != 0


def test_missing_product_fails_build(tmp_path: Path):
    with pytest.raises(DataContractError, match=re.escape("('us', 'P999')")):
        preprocess.build(tiny_variant("missing_product"), dict(CONFIG))
    assert not any(tmp_path.iterdir())


def test_label_outside_esci_fails_build():
    with pytest.raises(DataContractError, match="example_id 13: 'X'"):
        preprocess.build(tiny_variant("bad_label"), dict(CONFIG))


def test_signal_loss_fails_build():
    def drop_digits(text):
        out = normalize_text(text)
        return None if out is None else re.sub(r"\d", "", out)

    def drop_not(text):
        out = normalize_text(text)
        return None if out is None else re.sub(r"\bNot\b", "", out)

    with pytest.raises(DataContractError, match=r"digits lost.*\('us', 'P00\d', 'product_\w+'\)"):
        preprocess.build(load_tiny_frames(), dict(CONFIG), normalizer=drop_digits)
    with pytest.raises(DataContractError, match=r"negation lost.*\('us', 'P002', 'product_description'\)"):
        preprocess.build(load_tiny_frames(), dict(CONFIG), normalizer=drop_not)
