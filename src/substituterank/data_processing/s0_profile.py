"""S0 raw-data profile (E01-REQ-26 … E01-REQ-30).

Usage: python -m substituterank.data_processing.s0_profile --config configs/data.yaml

Counts are raw, before any cleaning. Every measured value is reported beside its published
value; nothing asserts that they match.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from substituterank.common.config import load_config
from substituterank.common.run_record import RunContext
from substituterank.common.seeding import seed_everything
from substituterank.data_processing.download import DEFAULT_SOURCE_URL
from substituterank.data_processing.raw_loader import load_raw, manifest_sha256

LABELS = ["E", "S", "C", "I"]
EMBEDDING_DIM, BYTES_PER_FLOAT = 384, 4
# Published US values (ESCI paper and README; docs/RESEARCH_FOUNDATION.md §2).
PUBLISHED: dict[str, dict[str, dict[str, int | None]]] = {
    "reduced": {"all": {"queries": 29_844, "judgments": 601_354},
                "train": {"queries": 20_888, "judgments": None},
                "test": {"queries": 8_956, "judgments": None}},
    "large": {"all": {"queries": 97_345, "judgments": 1_818_825},
              "train": {"queries": 74_888, "judgments": None},
              "test": {"queries": 22_458, "judgments": None}},
}
PUBLISHED_ALL_LOCALE_LARGE = {"readme_text": 2_621_738, "readme_table_sum": 2_621_288}
VERSION_COLUMN = {"reduced": "small_version", "large": "large_version"}


def _cell(measured: int, published: int | None) -> dict[str, int | None]:
    return {"measured": measured, "published": published,
            "difference": None if published is None else measured - published}


def _version_rows(examples: pd.DataFrame, version: str, split: str) -> pd.DataFrame:
    rows = examples[examples[VERSION_COLUMN[version]].astype(int) == 1]
    return rows if split == "all" else rows[rows["split"] == split]


def profile(examples: pd.DataFrame, products: pd.DataFrame, sources: pd.DataFrame) -> dict[str, Any]:
    us = examples[examples["product_locale"] == "us"]
    counts: dict[str, Any] = {}
    labels: dict[str, Any] = {}
    for version in ("reduced", "large"):
        counts[version], labels[version] = {}, {}
        for split in ("all", "train", "test"):
            rows = _version_rows(us, version, split)
            published = PUBLISHED[version][split]
            counts[version][split] = {
                "queries": _cell(int(rows["query_id"].nunique()), published["queries"]),
                "judgments": _cell(int(len(rows)), published["judgments"]),
            }
            if split != "all":
                tally = rows["esci_label"].value_counts()
                labels[version][split] = {label: int(tally.get(label, 0)) for label in LABELS}

    large_all = examples[examples["large_version"].astype(int) == 1]
    splits = sorted(str(s) for s in examples["split"].unique())
    us_queries = set(_version_rows(us, "large", "all")["query_id"])
    source_counts = sources[sources["query_id"].isin(us_queries)]["source"].value_counts()
    n_products = int(products.loc[products["product_locale"] == "us", "product_id"].nunique())
    return {
        "us_counts": counts,
        "us_labels": labels,
        "discrepancies": {
            "all_locale_large_judgments": {
                "measured": int(len(large_all)),
                "published_readme_text": PUBLISHED_ALL_LOCALE_LARGE["readme_text"],
                "published_readme_table_sum": PUBLISHED_ALL_LOCALE_LARGE["readme_table_sum"],
            },
            "split_values": splits,
            "public_test_split_present": any(s not in ("train", "test") for s in splits),
        },
        "us_sources": {str(k): int(v) for k, v in sorted(source_counts.items())},
        "embedding_storage": {"unique_us_products": n_products,
                              "bytes": n_products * EMBEDDING_DIM * BYTES_PER_FLOAT},
    }


def _fmt(value: int | None) -> str:
    return "n/a" if value is None else f"{value:,}"


def render_note_sections(result: dict[str, Any], run_id: str) -> str:
    """Markdown tables for the S0 note; every measured cell cites `run_id`."""
    out = ["## US counts", "", "| Version | Split | Measure | Measured | Published | Difference | Run ID |",
           "| --- | --- | --- | --- | --- | --- | --- |"]
    for version, splits in result["us_counts"].items():
        for split, measures in splits.items():
            for measure, cell in measures.items():
                out.append(f"| {version} | {split} | {measure} | {_fmt(cell['measured'])} | "
                           f"{_fmt(cell['published'])} | {_fmt(cell['difference'])} | {run_id} |")
    disc = result["discrepancies"]
    total = disc["all_locale_large_judgments"]
    out.append(f"| large | all locales | judgments | {_fmt(total['measured'])} | "
               f"{_fmt(total['published_readme_text'])} (README text) / "
               f"{_fmt(total['published_readme_table_sum'])} (README table sum) | "
               f"{_fmt(total['measured'] - total['published_readme_text'])} | {run_id} |")
    out += ["", f"Distinct `split` values: {', '.join(disc['split_values'])}; "
                f"public test split present: {disc['public_test_split_present']}.", ""]
    out += ["## Labels", "", "| Version | Split | E | S | C | I | Run ID |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for version, splits in result["us_labels"].items():
        for split, tally in splits.items():
            out.append(f"| {version} | {split} | " + " | ".join(_fmt(tally[label]) for label in LABELS)
                       + f" | {run_id} |")
    out += ["", "## Sources", "", "| Source | US queries | Run ID |", "| --- | --- | --- |"]
    out += [f"| {source} | {_fmt(n)} | {run_id} |" for source, n in result["us_sources"].items()]
    storage = result["embedding_storage"]
    out += ["", "## Storage", "", "| Item | Value | Run ID |", "| --- | --- | --- |",
            f"| Unique US products | {_fmt(storage['unique_us_products'])} | {run_id} |",
            f"| Embedding storage ({_fmt(storage['unique_us_products'])} × 384 × 4 bytes) | "
            f"{_fmt(storage['bytes'])} bytes ({storage['bytes'] / 1024**3:.2f} GiB) | {run_id} |", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--experiments", default="experiments")
    parser.add_argument("--tracker", default=None, help="none or mlflow (default: config `tracker`)")
    args = parser.parse_args(argv)
    config = load_config(args.config)
    seed = int(config["seed"])
    seed_everything(seed)
    raw_dir = Path(config.get("raw_dir", "data/raw"))
    ctx = RunContext.start(
        experiments_root=Path(args.experiments), capability="data", name="s0-profile", seed=seed,
        config=config, config_file=args.config,
        command=[sys.executable, "-m", __spec__.name, *(argv if argv is not None else sys.argv[1:])],
        tracker=args.tracker or config.get("tracker", "none"),
        raw_manifest_sha256=manifest_sha256(raw_dir),
    )
    manifest = json.loads((raw_dir / "MANIFEST.json").read_text())
    if manifest.get("source_url") != DEFAULT_SOURCE_URL:
        ctx.record["evidence_label"] = "IMPLEMENTED_UNVERIFIED"  # fixture input, not a measurement
    frames = load_raw(raw_dir, columns={"products": ["product_id", "product_locale"]})
    ctx.log(f"loaded examples={len(frames['examples'])} products={len(frames['products'])}")
    result = profile(frames["examples"], frames["products"], frames["sources"])
    run_dir = ctx.finish(outcome="success", metrics=result)
    (run_dir / "s0-note-sections.md").write_text(render_note_sections(result, ctx.record["run_id"]))
    print(f"run record: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
