"""E07-REQ-68, REQ-70, REQ-71 (INV-21): static scans of the demo script and of `frontend/` (absent until O-08 is
decided; any file added there is scanned). Each scan also runs on a planted file, so an empty pass cannot hide a
broken scanner."""

from __future__ import annotations

import ast
import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.unit

DEMO_SCRIPT = REPO_ROOT / "src" / "substituterank" / "evaluation" / "demo_gate.py"
FRONTEND = REPO_ROOT / "frontend"
LOCAL = {"127.0.0.1", "localhost", "::1"}
ENDPOINTS = {"/search", "/health"}
CLIENTS = {"openai", "anthropic", "langchain", "llama_index", "vllm", "llama_cpp", "cohere", "requests", "httpx",
           "aiohttp", "socket"}
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif", ".ico"}
URL = re.compile(r"https?://[^\s\"'`<>()\[\]]+")
PATH_LITERAL = re.compile(r"[\"'`](/[A-Za-z_][\w/-]*)[\"'`]")
JS_IMPORT = re.compile(r"(?:from\s+|require\(\s*|import\(\s*)[\"']([@\w./-]+)[\"']")
EXTERNAL_IMAGE = re.compile(r"<img[^>]*\ssrc=[\"']?https?://|srcset=[\"'][^\"']*https?://|url\(\s*[\"']?https?://",
                            re.IGNORECASE)
PERCENT = re.compile(r"\b\d{1,3}(?:\.\d+)?\s?%")


def sources(frontend: Path = FRONTEND) -> list[Path]:
    built = [p for p in sorted(frontend.rglob("*")) if p.is_file() and "node_modules" not in p.parts] \
        if frontend.is_dir() else []
    return [DEMO_SCRIPT, *(p for p in built if p.suffix.lower() not in IMAGES)]


def call_offenders(files: list[Path]) -> list[str]:
    """Non-local hosts, endpoints other than /search and /health, and LLM or other HTTP client imports."""
    out = []
    for f in files:
        text = f.read_text(errors="ignore")
        out += [f"{f.name}: {u}" for u in URL.findall(text) if urlsplit(u).hostname not in LOCAL]
        out += [f"{f.name}: {p}" for p in PATH_LITERAL.findall(text) if p not in ENDPOINTS]
        if f.suffix == ".py":
            mods = [a.name for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Import) for a in n.names]
            mods += [n.module or "" for n in ast.walk(ast.parse(text)) if isinstance(n, ast.ImportFrom)]
        else:
            mods = JS_IMPORT.findall(text)
        out += [f"{f.name}: import {m}" for m in mods if m.split(".")[0].split("/")[0].lstrip("@") in CLIENTS]
    return out


def image_offenders(files: list[Path], frontend: Path = FRONTEND) -> list[str]:
    out = [f"{f.name}: {m.group(0)}" for f in files for m in EXTERNAL_IMAGE.finditer(f.read_text(errors="ignore"))]
    if frontend.is_dir():
        out += [str(p) for p in frontend.rglob("*") if p.suffix.lower() in IMAGES and "placeholders" not in p.parts]
    return out


def percent_offenders(files: list[Path]) -> list[str]:
    return [f"{f.name}: {m}" for f in files for m in PERCENT.findall(f.read_text(errors="ignore"))]


def test_demo_calls_only_local_api(tmp_path: Path):
    assert call_offenders(sources()) == []
    planted = tmp_path / "planted.py"
    planted.write_text('import openai\nimport requests\nrequests.get("https://api.example.com/v1")\n'
                       'client.post("/admin", json={})\nclient.get("/health")\n')
    assert len(call_offenders([planted])) == 4


def test_no_external_images(tmp_path: Path):
    assert image_offenders(sources()) == []
    front = tmp_path / "frontend"
    (front / "public" / "placeholders").mkdir(parents=True)
    (front / "public" / "placeholders" / "product.svg").write_text("<svg/>")
    (front / "public" / "photo.jpg").write_text("")
    (front / "App.jsx").write_text('<img src="https://m.media-amazon.com/x.jpg"/><div style="background: '
                                   'url(https://cdn.example.com/a.png)"/><img srcset="https://a.example/b.png 2x"/>')
    assert len(image_offenders(sources(front)[1:], front)) == 4   # three references and one image file


def test_no_hardcoded_confidence(tmp_path: Path):
    assert percent_offenders(sources()) == []
    planted = tmp_path / "App.jsx"
    planted.write_text("<span>Confidence: 96%</span>")
    assert percent_offenders([planted]) == ["App.jsx: 96%"]
