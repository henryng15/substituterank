"""Data contract checks for processed tables (E01-REQ-37, 39, 43, 47).

Usage: python -m substituterank.data_processing.data_contract --processed data/processed
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from substituterank.data_processing.text_normalize import (
    count_digits,
    count_negations,
    reference_text,
)

ESCI_LABELS = {"E", "S", "C", "I"}
TEXT_COLUMNS = ["product_title", "product_description", "product_bullet_point",
                "product_brand", "product_color"]


class DataContractError(RuntimeError):
    """A processed table breaks CT-02 / CT-03. The build stops."""


def check_us_only(frame: pd.DataFrame, name: str) -> None:
    bad = int((frame["product_locale"] != "us").sum())
    if bad:
        raise DataContractError(f"{name}: non-US rows: {bad}")


def check_labels(examples: pd.DataFrame) -> None:
    bad = examples[~examples["esci_label"].isin(ESCI_LABELS)]
    if len(bad):
        pairs = ", ".join(f"example_id {e}: {v!r}" for e, v in
                          bad[["example_id", "esci_label"]].head(20).itertuples(index=False))
        raise DataContractError(f"labels outside E/S/C/I ({len(bad)}): {pairs}")


def check_products_present(examples: pd.DataFrame, products: pd.DataFrame) -> None:
    keys = pd.MultiIndex.from_frame(products[["product_locale", "product_id"]])
    wanted = pd.MultiIndex.from_frame(examples[["product_locale", "product_id"]].drop_duplicates())
    missing = wanted.difference(keys)
    if len(missing):
        listed = ", ".join(str(tuple(k)) for k in list(missing)[:20])
        raise DataContractError(f"examples without a product row ({len(missing)}): {listed}")


def check_signal(raw: pd.DataFrame, normalized: pd.DataFrame) -> None:
    """Normalized text must keep every digit and negation word of the tag-free source."""
    for column in TEXT_COLUMNS:
        source = raw[column].fillna("").astype(str).map(reference_text)
        result = normalized[column].fillna("").astype(str)
        for kind, counter in (("digits", count_digits), ("negation", count_negations)):
            lost = source.map(counter).to_numpy() > result.map(counter).to_numpy()
            if lost.any():
                row = normalized.loc[lost].iloc[0]
                raise DataContractError(
                    f"{kind} lost in {int(lost.sum())} field(s); first: "
                    f"({row['product_locale']!r}, {row['product_id']!r}, {column!r})"
                )


def check_processed(examples: pd.DataFrame, products: pd.DataFrame) -> None:
    check_us_only(examples, "examples")
    check_us_only(products, "products")
    check_labels(examples)
    check_products_present(examples, products)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", default="data/processed")
    args = parser.parse_args(argv)
    root = Path(args.processed)
    try:
        check_processed(pd.read_parquet(root / "examples.parquet"),
                        pd.read_parquet(root / "products.parquet", columns=["product_locale", "product_id"]))
    except DataContractError as exc:
        print(f"data contract failed: {exc}", file=sys.stderr)
        return 1
    print("data contract passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
