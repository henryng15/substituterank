"""E07-REQ-04 (AD-2) and INV-21 (AD-11): `api/` calls only `inference/`; no generative LLM on the online path."""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

import pytest

from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.unit

API = REPO_ROOT / "api"
INFERENCE = REPO_ROOT / "src" / "substituterank" / "inference"
LAYERS = ("retrieval", "ranking", "models", "training", "constraints", "evaluation")
LLM = ("openai", "anthropic", "langchain", "llama_index", "vllm", "llama_cpp")


def imports(root: Path) -> set[str]:
    found = set()
    for f in sorted(root.rglob("*.py")):
        for node in ast.walk(ast.parse(f.read_text(), str(f))):
            if isinstance(node, ast.Import):
                found |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                found.add(node.module or "")
    return found


def test_api_imports_only_inference():
    ours = {m for m in imports(API) if m.startswith("substituterank")}
    assert any(m.startswith("substituterank.inference") for m in ours)
    assert not [m for m in ours if m.split(".")[1] in LAYERS]


def test_online_path_has_no_generative_llm():
    online = imports(API) | imports(INFERENCE)
    assert not [m for m in online if m.split(".")[0] in LLM]
    sources = "".join(f.read_text() for root in (API, INFERENCE) for f in root.rglob("*.py"))
    assert ".generate(" not in sources
    deps = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())["project"]["dependencies"]
    assert not [d for d in deps if d.split(">")[0].split("=")[0].replace("-", "_").lower() in LLM]
