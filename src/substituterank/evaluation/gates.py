"""Run-record gate (INV-2, E02-REQ-60, REQ-61), the TensorServe import boundary (INV-23, REQ-62) and the root
documentation gate (AD-18, E07-REQ-51)."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

GATED_FIELDS = ["seed", "split_manifest_sha256"]
NON_VALIDATION_SPLITS = {"train", "test", "test_official", "test_unseen_product", "challenge"}
BOUNDARY_PACKAGES = ["evaluation", "retrieval", "inference", "models", "training"]
DOC_SUFFIXES = {".md", ".rst", ".txt", ".adoc", ".pdf", ".docx"}
ROOT_DOCS = {"README.md", "AGENTS.md"}


class RunRecordGateError(ValueError):
    """A CT-11 run record fails the evaluation gate."""


def check_run_record(record: dict[str, Any] | Path) -> None:
    if not isinstance(record, dict):
        record = json.loads(Path(record).read_text())
    for name in GATED_FIELDS:
        if record.get(name) is None:
            raise RunRecordGateError(f"run record lacks {name}")
    reason = record.get("selection_reason") or ""
    bad = sorted(NON_VALIDATION_SPLITS & set(re.findall(r"\w+", reason.lower())))
    if bad:
        raise RunRecordGateError(f"selection_reason uses split {', '.join(bad)}; select on validation only")


def tensorserve_imports(paths: list[Path]) -> list[str]:
    """`file: module` for every import of a `tensorserve*` module in the given .py files or folders."""
    files = [f for p in paths for f in ([p] if p.is_file() else sorted(Path(p).rglob("*.py")))]
    hits = []
    for f in files:
        for node in ast.walk(ast.parse(f.read_text(), str(f))):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            hits += [f"{f}: {n}" for n in names if n.lower().startswith("tensorserve")]
    return hits


def root_docs(repo: Path) -> list[str]:
    """Documentation files at the repository root other than README.md and AGENTS.md (AD-18)."""
    return sorted(p.name for p in Path(repo).iterdir()
                  if p.is_file() and p.suffix.lower() in DOC_SUFFIXES and p.name not in ROOT_DOCS)
