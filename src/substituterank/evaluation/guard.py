"""Frozen-split access guard (AD-7, INV-3, INV-10; E02-REQ-53 … REQ-59).

Only the evaluator may open a frozen split, and only with the frozen-evaluation flag and a resolved
config hash. Test splits also need a freeze record with that hash, and a split once opened under one
hash is never opened under another. Every opening is appended to the ledger and the run record.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from substituterank.data_processing.split import read_split_manifest

EVALUATOR = "evaluator"
DEFAULT_LEDGER = Path("experiments/frozen-openings.jsonl")


class FrozenSplitError(PermissionError):
    """A frozen split was requested without the right to open it."""


def _ledger_lines(ledger: Path) -> list[dict[str, Any]]:
    if not ledger.is_file():
        return []
    return [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]


def check_access(manifest: dict[str, Any], split: str, *, caller: str, frozen_evaluation: bool = False,
                 config_hash: str | None = None, run_id: str | None = None, freeze_record: Path | None = None,
                 ledger: Path = DEFAULT_LEDGER, run_record: dict[str, Any] | None = None) -> None:
    """Raise `FrozenSplitError` unless the request may read `split`; log every frozen opening."""
    if split not in manifest["splits"]:
        raise KeyError(f"unknown split {split!r}")
    if not manifest["splits"][split].get("frozen"):
        return
    if caller != EVALUATOR:
        raise FrozenSplitError(f"{caller} may not load frozen split {split} (AD-7)")
    if not frozen_evaluation or not config_hash:
        raise FrozenSplitError(f"{split}: frozen evaluation needs the frozen-evaluation flag and a config hash")
    ledger = Path(ledger)
    repeat = False
    if split != "challenge":
        if freeze_record is None or not Path(freeze_record).is_file():
            raise FrozenSplitError(f"{split}: no freeze record; freeze the config before opening a test split")
        frozen_hash = json.loads(Path(freeze_record).read_text())["config_sha256"]
        if frozen_hash != config_hash:
            raise FrozenSplitError(f"{split}: request config hash {config_hash} differs from freeze record "
                                   f"{frozen_hash}")
        earlier = {ln["config_sha256"] for ln in _ledger_lines(ledger) if ln["split"] == split}
        other = earlier - {config_hash}
        if other:
            raise FrozenSplitError(f"{split}: already opened under config hash {', '.join(sorted(other))}")
        repeat = config_hash in earlier
    line = {"split": split, "config_sha256": config_hash, "run_id": run_id,
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "repeat": repeat}
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a") as fh:
        fh.write(json.dumps(line, sort_keys=True) + "\n")
    if run_record is not None:
        run_record.setdefault("frozen_openings", []).append(line)


def load_split_ids(manifest_path: Path, split: str, **access: Any) -> list[str]:
    """Query IDs of one CT-04 split, read only after `check_access` passes."""
    manifest = read_split_manifest(manifest_path)
    check_access(manifest, split, **access)
    entry = manifest["splits"][split]
    if "query_ids_file" not in entry:
        raise ValueError(f"{split} has no query ID file; read its CT-16 freeze manifest")
    return (Path(manifest_path).parent / entry["query_ids_file"]).read_text().split()
