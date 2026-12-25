"""E02 story 4: freeze the final configuration and open the frozen test splits once (INV-3, INV-4, AD-7).

Owner steps in S6, in this order (each writes one CT-11 run folder under --experiments):
  python -m substituterank.evaluation.final_eval leakage --config configs/final.yaml
  python -m substituterank.evaluation.final_eval freeze  --config configs/final.yaml --approved-by <owner>
  python -m substituterank.evaluation.final_eval open    --config configs/final.yaml --freeze <freeze.json> \
      --leakage <leakage metrics.json> --frozen-evaluation --approved-by <owner>
  python -m substituterank.evaluation.final_eval tables  --config configs/final.yaml --opening <opening run dir>

`open` refuses unless the flag and the owner's name are given, every system in the config is in the freeze record
with an unchanged config, every frozen CT-09 / CT-10 manifest is present with its frozen SHA-256, and E01's leakage
checks passed on the frozen split manifest; all of this before any test ID or label is read. It loads every system
before the guard opens `test_official` and `test_unseen_product` under the freeze record's hash; the guard's ledger
then refuses any opening under another hash. Every ranked list comes from `SearchPipeline.search` (AD-2), except
B-A0, which scores its judged lists with its own cross-encoder. The CT-13 reports go to the opening's
`metrics.json`; `tables` builds the final tables from files only and never reopens a split.
"""

from __future__ import annotations

import argparse
import gc
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from substituterank.common.config import config_sha256, load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.data_processing.leakage import LeakageError, check_split_build
from substituterank.data_processing.split import read_split_manifest
from substituterank.evaluation import final_tables as ft
from substituterank.evaluation.b6_report import pd_system
from substituterank.evaluation.eval_data import data_dirs, load_eval_data
from substituterank.evaluation.guard import EVALUATOR, FrozenSplitError, check_access
from substituterank.evaluation.protocols import (judged_lists, load_challenge_gold, run_pa, run_pb, run_pd, run_pe,
                                                 read_per_query, run_ranking, write_per_query)
from substituterank.evaluation.ranking import evaluate_ranking
from substituterank.inference.pipeline import CASCADE, RERANK_STAGE, SearchPipeline, SearchRequest
from substituterank.ranking.router import softmax
from substituterank.retrieval.manifests import MANIFEST_FILE, sha256_file

TEST_SPLITS = ("test_official", "test_unseen_product")
BA0 = "B-A0"
# The rerank folders each system needs in its pipeline config (B8 also reads its calibrator when configured).
RERANK_DIRS = {"B4": ["teacher_dir"], "B6-rules": ["teacher_dir"], "B7": ["student_dir"],
               CASCADE: ["student_dir", "teacher_dir"]}
# B8 frozen as the student alone (D-037) names no teacher; every other listed model is required.
OPTIONAL_DIRS = {CASCADE: {"teacher_dir"}}


class FinalRefused(RuntimeError):
    """A freeze or opening pre-condition failed; nothing past the check was read or written."""


def _command(argv: list[str] | None) -> list[str]:
    return [sys.executable, "-m", __spec__.name, *(argv or [])]


def _split_hash(cfg: dict[str, Any]) -> str:
    return read_split_manifest(data_dirs(cfg)[1])["split_manifest_sha256"]


# --- freeze (E02-REQ-103) ------------------------------------------------------------------------------------

def manifest_paths(sid: str, cfg: dict[str, Any], request: str) -> list[tuple[str, Path]]:
    """(kind, CT-09 / CT-10 manifest path) of every artifact the system serves with."""
    models = Path(cfg.get("models_dir", "models"))
    if request == BA0:
        return [("model", models / cfg["model"]["artifact_id"] / MANIFEST_FILE)]
    from substituterank.retrieval.dense import model_dir

    indexes, rr = Path(cfg.get("indexes_dir", "indexes")), cfg.get("rerank") or {}
    out = [] if request == "B1" else [("index", indexes / cfg["bm25"]["index_id"] / MANIFEST_FILE)]
    if request != "B0":
        out += [("index", indexes / cfg["dense"]["index_id"] / MANIFEST_FILE),
                ("model", model_dir(cfg["dense"], models) / MANIFEST_FILE)]
    for key in RERANK_DIRS.get(request, []):
        if not rr.get(key) and key in OPTIONAL_DIRS.get(request, set()):
            continue
        if not rr.get(key):
            raise FinalRefused(f"{sid}: its config names no rerank.{key}")
        out.append(("model", Path(rr[key]) / MANIFEST_FILE))
    calibrator = (rr.get("cascade") or {}).get("calibrator_dir") if request == CASCADE else None
    return out + ([("model", Path(calibrator) / MANIFEST_FILE)] if calibrator else [])


def data_files(sid: str, cfg: dict[str, Any]) -> list[dict[str, str]]:
    """Data files a system serves with that carry no manifest: the CT-07 attribute store of the constraint stages,
    pinned by its file SHA-256 so a rebuilt store cannot pass the pre-flight under the frozen hash."""
    store = (cfg.get("constraints") or {}).get("attribute_store")
    if not store:
        return []
    if not Path(store).is_file():
        raise FinalRefused(f"{sid}: missing {store}")
    return [{"kind": "attribute_store", "path": str(store), "sha256": sha256_file(Path(store))}]


def system_entry(entry: dict[str, Any], split_hash: str) -> dict[str, Any]:
    """One frozen system: its config SHA-256, artifact and index IDs with manifest hashes, split manifest hash."""
    sid = entry["system_id"]
    if entry.get("deferred"):
        return {"system_id": sid, "evidence_label": "DEFERRED", "deferred": json.loads(Path(entry["deferred"]).read_text())}
    request = entry.get("request", sid)
    cfg = load_config(entry["config"])
    if _split_hash(cfg) != split_hash:
        raise FinalRefused(f"{sid}: its config reads another split manifest than {split_hash}")
    artifacts = []
    for kind, path in manifest_paths(sid, cfg, request):
        if not path.is_file():
            raise FinalRefused(f"{sid}: missing {path}")
        m = json.loads(path.read_text())
        artifacts.append({"kind": kind, "id": m.get("artifact_id") or m.get("index_id"), "manifest": str(path),
                          "manifest_sha256": sha256_file(path)})
    return {"system_id": sid, "request": request, "config_file": str(entry["config"]),
            "config_sha256": config_sha256(cfg), "artifacts": artifacts, "data_files": data_files(sid, cfg),
            "model_artifact_ids": [a["id"] for a in artifacts if a["kind"] == "model"],
            "index_ids": [a["id"] for a in artifacts if a["kind"] == "index"], "split_manifest_sha256": split_hash}


def freeze(cfg_path: Path, experiments: Path, *, approved_by: str | None, argv: list[str] | None = None) -> Path:
    """The final freeze record (`freeze.json` in a CT-11 run folder); its `config_sha256` hashes the record itself
    and is the one hash the guard accepts for the test splits (INV-3)."""
    if not approved_by:
        raise FinalRefused("the owner freezes the final configuration: pass --approved-by <owner> (INV-24)")
    cfg = load_config(cfg_path)
    if not cfg.get("challenge_freeze"):
        raise FinalRefused("challenge_freeze is not set: name the frozen CT-16 FREEZE.json (P-D)")
    split_hash = _split_hash(cfg)
    challenge = json.loads(Path(cfg["challenge_freeze"]).read_text())
    body = {"schema_version": 1, "systems": [system_entry(e, split_hash) for e in cfg["systems"]],
            "split_manifest_sha256": split_hash, "challenge_freeze": str(cfg["challenge_freeze"]),
            "challenge_freeze_sha256": challenge["sha256"], "final_config": str(cfg_path),
            "frozen_by": approved_by, "frozen_at": datetime.now(UTC).isoformat(timespec="seconds")}
    record = {**body, "config_sha256": config_sha256(body)}
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name="final-freeze", seed=int(cfg["seed"]),
                           config=cfg, config_file=str(cfg_path), hardware=probe(), command=_command(argv))
    ctx.record.update(split_manifest_sha256=split_hash, frozen_config_sha256=record["config_sha256"],
                      approved_by=approved_by, selected_checkpoint=None,
                      selection_reason="every frozen choice was made on validation by its owning epic (INV-2)")
    run_dir = ctx.finish(outcome="success", metrics={"config_sha256": record["config_sha256"],
                                                     "systems": [s["system_id"] for s in record["systems"]]})
    path = run_dir / "freeze.json"
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return path


# --- leakage status (E02-REQ-105, INV-4) --------------------------------------------------------------------

def leakage(cfg_path: Path, experiments: Path, *, argv: list[str] | None = None) -> Path:
    """Run E01's split-build leakage checks on the configured split; the status file is the run's metrics.json."""
    cfg = load_config(cfg_path)
    processed, manifest_path = data_dirs(cfg)
    try:
        checks, status, error = check_split_build(manifest_path.parent, processed / "examples.parquet"), "passed", None
    except LeakageError as exc:
        checks, status, error = [], "failed", str(exc)
    ctx = RunContext.start(experiments_root=experiments, capability="data", name="final-leakage",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), command=_command(argv))
    split_hash = read_split_manifest(manifest_path)["split_manifest_sha256"]
    ctx.record.update(split_manifest_sha256=split_hash)
    run_dir = ctx.finish(outcome="success" if status == "passed" else "failed",
                         metrics={"status": status, "error": error, "checks": checks,
                                  "split_manifest_sha256": split_hash, "run_id": ctx.record["run_id"]})
    return run_dir / "metrics.json"


# --- pre-flight (E02-REQ-104, REQ-105) ----------------------------------------------------------------------

def preflight(cfg: dict[str, Any], freeze_path: Path, leakage_path: Path) -> dict[str, Any]:
    """Every check that needs no test ID or label; returns the freeze record."""
    freeze_path, leakage_path = Path(freeze_path), Path(leakage_path)
    if not freeze_path.is_file():
        raise FinalRefused(f"no freeze record at {freeze_path}: run `freeze` first")
    record = json.loads(freeze_path.read_text())
    body = {k: v for k, v in record.items() if k != "config_sha256"}
    if config_sha256(body) != record.get("config_sha256"):
        raise FinalRefused(f"{freeze_path}: the record does not hash to its config_sha256 (edited after the freeze)")
    if not leakage_path.is_file():
        raise FinalRefused(f"leakage check: no status file at {leakage_path} (INV-4); run `leakage` first")
    status = json.loads(leakage_path.read_text())
    if status.get("status") != "passed":
        raise FinalRefused(f"leakage check: status {status.get('status')!r}, not passed ({status.get('error')}) (INV-4)")
    if status.get("split_manifest_sha256") != record["split_manifest_sha256"]:
        raise FinalRefused("leakage check: it ran on another split manifest than the frozen one (INV-4)")
    if _split_hash(cfg) != record["split_manifest_sha256"]:
        raise FinalRefused("the split manifest changed after the freeze")
    if json.loads(Path(record["challenge_freeze"]).read_text())["sha256"] != record["challenge_freeze_sha256"]:
        raise FinalRefused(f"{record['challenge_freeze']} changed after the freeze")
    frozen = {s["system_id"]: s for s in record["systems"]}
    for entry in cfg["systems"]:
        sid = entry["system_id"]
        if sid not in frozen:
            raise FinalRefused(f"{sid} is not in the freeze record: freeze every system before the opening")
        f = frozen[sid]
        if f.get("evidence_label") == "DEFERRED":
            continue
        if config_sha256(load_config(entry["config"])) != f["config_sha256"]:
            raise FinalRefused(f"{sid}: config {entry['config']} changed after the freeze")
        for a in f["artifacts"]:
            path = Path(a["manifest"])
            if not path.is_file():
                raise FinalRefused(f"{sid}: missing {path}")
            if sha256_file(path) != a["manifest_sha256"]:
                raise FinalRefused(f"{sid}: {path} changed after the freeze")
        for d in f.get("data_files") or []:
            if not Path(d["path"]).is_file() or sha256_file(Path(d["path"])) != d["sha256"]:
                raise FinalRefused(f"{sid}: {d['path']} is missing or changed after the freeze")
    return record


# --- systems ----------------------------------------------------------------------------------------------

def _item(r: Any) -> dict[str, Any]:
    """A CT-12 entry; `score` is 1 / rank (the served order: reranked head and fused tail differ in scale, and
    demotion reorders), the pipeline's score is `rerank_score`."""
    out = {"product_id": r.product_id, "product_locale": r.product_locale, "score": 1.0 / r.rank,
           "rerank_score": r.score}
    if r.constraints is not None:
        out.update(constraint_states=r.constraints, eligible=r.eligible)
    return out


class PipelineRunner:
    """A frozen system served by `SearchPipeline`; ESCI probabilities from its own head (the teacher for B4 / B6,
    the student for B7, the student at the calibrator's temperature for B8)."""

    def __init__(self, pipeline: SearchPipeline, request: str):
        self.pipeline, self.request = pipeline, request
        stage = RERANK_STAGE.get(request)
        self.head = pipeline.student if stage == "rerank_student" else pipeline.teacher if stage else None
        self.temperature = float((pipeline.cascade or {}).get("temperature", 1.0)) if request == CASCADE else 1.0
        index = pipeline.bm25 if pipeline.bm25 is not None else pipeline.dense
        self.catalog = [pid for _, pid in index.keys] if index is not None else []
        self.protocols = ["P-A", "P-B", "P-E", "P-D"] + (["P-C"] if hasattr(self.head, "esci_logits") else [])

    def rank(self, query: str, candidate_ids: list[str] | None, top_k: int) -> list[dict[str, Any]]:
        if candidate_ids is not None and not candidate_ids:
            return []
        r = self.pipeline.search(SearchRequest(query=query, system=self.request, top_k=max(top_k, 1),
                                               candidate_ids=candidate_ids))
        return [_item(x) for x in r.results]

    def esci(self, query: str, product_ids: list[str]) -> dict[str, list[float]]:
        logits = self.head.esci_logits(query, [("us", p) for p in product_ids])
        return {key[1]: softmax(z, self.temperature).tolist() for key, z in logits.items()}


class BA0Runner:
    """B-A0: its cross-encoder scores each judged list (P-A, and P-E beside it) over the CT-05 title-only texts."""

    protocols = ["P-A", "P-E"]

    def __init__(self, cfg_path: Path, device: str | None = None):
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        from substituterank.evaluation.b_a0 import score_pairs
        from substituterank.models import cross_encoder as ce

        cfg = load_config(cfg_path)
        mdir = Path(cfg.get("models_dir", "models")) / cfg["model"]["artifact_id"]
        self.manifest = json.loads((mdir / MANIFEST_FILE).read_text())
        if self.manifest["serialization_version"] != ce.serialization_version(cfg):
            raise FinalRefused(f"{BA0}: {mdir} serialization_version differs from its config")
        version = (load_config(cfg["data_config"]).get("serialization") or {}).get("version", "v1")
        self.texts = ce.product_texts(data_dirs(cfg)[0], version, list(cfg["serialization"]["fields"]))
        self.device = ce.resolve_device(device or (cfg.get("compute") or {}).get("device"))
        self.tokenizer = AutoTokenizer.from_pretrained(str(mdir))
        self.model = AutoModelForSequenceClassification.from_pretrained(str(mdir)).to(self.device).eval()
        self.score_pairs, self.batch = score_pairs, int(cfg["train"]["eval_batch_size"])

    def rank(self, query: str, candidate_ids: list[str] | None, top_k: int) -> list[dict[str, Any]]:
        ids = list(candidate_ids or [])
        if not ids:
            return []
        rows = pd.DataFrame({"query": [query] * len(ids), "text": [self.texts[p] for p in ids]})
        scores = self.score_pairs(self.model, self.tokenizer, rows, int(self.manifest["max_seq_len"]), self.batch,
                                  self.device)
        items = [{"product_id": p, "product_locale": "us", "score": float(s)} for p, s in zip(ids, scores)]
        return sorted(items, key=lambda it: (-it["score"], it["product_id"]))[:top_k]


def make_runner(entry: dict[str, Any], device: str | None = None) -> Any:
    """`device` overrides the frozen config's model device: a hardware choice, so the config hashes still hold."""
    if entry["request"] == BA0:
        return BA0Runner(Path(entry["config_file"]), device)
    return PipelineRunner(SearchPipeline.from_config(entry["config_file"], device=device), entry["request"])


# --- the single opening (E02-REQ-106, REQ-107) --------------------------------------------------------------

def _scored(lines: list[dict[str, Any]], judged: dict[str, dict[str, str]], eval_cfg: dict[str, Any],
            sources: dict[str, str], categories: dict[str, Any]) -> list[dict[str, Any]]:
    """CT-12 lines with their per-query metrics and error-analysis buckets, so tables need no labels."""
    per_query = evaluate_ranking(lines, judged, eval_cfg)["per_query"]
    return [{**ln, "metrics": per_query[ln["query_id"]], "source_bucket": sources.get(ln["query_id"]),
             "category": categories.get(ln["query_id"])} for ln in lines]


def pc_lines(sid: str, runner: Any, data: Any) -> list[dict[str, Any]]:
    """P-C: ESCI probabilities and the gold label of every judged US large-version pair, one line per query."""
    rows = data.judgments[(data.judgments["large_version"] == 1) & (data.judgments["product_locale"] == "us")]
    lines = []
    for q, group in rows.groupby("query_id", sort=True):
        probs = runner.esci(data.queries[q], list(group["product_id"]))
        lines.append({"query_id": q, "system_id": sid, "protocol": "P-C", "degraded": [],
                      "ranked": [{"product_id": p, "esci_label": label, "esci_probs": probs[p],
                                  "predicted": ft.ESCI[int(np.argmax(probs[p]))]}
                                 for p, label in zip(group["product_id"], group["esci_label"])]})
    return lines


def evaluate(sid: str, runner: Any, data: dict[str, Any], *, unseen_ids: set[str], items: list[dict[str, Any]],
             eval_cfg: dict[str, Any], top_k: int, sources: dict[str, str],
             categories: dict[str, Any], only: set[str] | None = None) -> dict[str, list[dict[str, Any]]]:
    """CT-12 lines per protocol for one system: P-A, P-B, P-C on test_official, P-E on test_unseen_product, P-D;
    `only` limits it to those protocols."""
    official, unseen = data["test_official"], data["test_unseen_product"]
    small = judged_lists(official.judgments, official.query_ids, "small_version")
    large = judged_lists(official.judgments, official.query_ids, "large_version")
    out: dict[str, list[dict[str, Any]]] = {}
    if "P-A" in runner.protocols and (only is None or "P-A" in only):
        lines = run_pa(small, sid, lambda q, c: runner.rank(official.queries[q], c, len(c)))
        out["P-A"] = _scored(lines, small, eval_cfg, sources, categories)
    if "P-B" in runner.protocols and (only is None or "P-B" in only):
        lines, _ = run_pb(official.query_ids, runner.catalog, sid,
                          lambda q, _c: runner.rank(official.queries[q], None, top_k), index_ids=[])
        out["P-B"] = _scored(lines, large, eval_cfg, sources, categories)
    if "P-E" in runner.protocols and (only is None or "P-E" in only):
        lines, judged = run_pe(unseen.judgments, unseen.query_ids, unseen_ids, sid,
                               lambda q, c: runner.rank(unseen.queries[q], c, len(c)))
        out["P-E"] = _scored(lines, judged, eval_cfg, sources, categories)
    if "P-C" in runner.protocols and (only is None or "P-C" in only):
        out["P-C"] = pc_lines(sid, runner, official)
    if "P-D" in runner.protocols and (only is None or "P-D" in only):
        query = {it["item_id"]: it["query"] for it in items}
        out["P-D"] = run_ranking("P-D", sid, {it["item_id"]: [c["product_id"] for c in it["candidates"]]
                                             for it in items},
                                 lambda q, c: runner.rank(query[q], c, len(c)), restrict=True)
    return out


def kept(protocol: str, lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What the CT-13 reports read once a CT-12 file is on disk: per-query metrics, or for P-C the gold and
    predicted label of each pair. The full lists stay in the file, so eight systems' lists are not all in RAM."""
    if protocol == "P-C":
        return [{"query_id": ln["query_id"], "ranked": [{"esci_label": it["esci_label"], "predicted": it["predicted"]}
                                                       for it in ln["ranked"]]} for ln in lines]
    return [{"query_id": ln["query_id"], **({"metrics": ln["metrics"]} if "metrics" in ln else {})} for ln in lines]


def split_of(protocol: str) -> str:
    return {"P-E": "test_unseen_product", "P-D": "challenge"}.get(protocol, "test_official")


DONE_FILE = "DONE.json"


def resumed(resumes: list[Path], frozen_hash: str) -> dict[str, dict[str, Any]]:
    """What stopped openings of the same freeze finished, merged over their run folders:
    {system_id: {"files": {protocol: per-query file}, "expected": protocols, "complete": bool}}. A file counts
    only through its system's DONE.json (written after the files), the same frozen hash and a matching hash; two
    runs that hold one system's protocol with different contents refuse."""
    out: dict[str, dict[str, Any]] = {}
    digests: dict[tuple[str, str], str] = {}
    for resume in resumes:
        for done in sorted(Path(resume).glob(f"per_query/*/{DONE_FILE}")):
            mark = json.loads(done.read_text())
            sid = mark["system_id"]
            if mark["config_sha256"] != frozen_hash:
                raise FinalRefused(f"{done}: opened under config hash {mark['config_sha256']}, not the frozen "
                                   f"{frozen_hash}")
            entry = out.setdefault(sid, {"files": {}, "expected": mark["expected"], "evaluated_in": {}})
            for protocol, digest in mark["files"].items():
                path = done.parent / f"{protocol}-{split_of(protocol)}.jsonl"
                if sha256_file(path) != digest:
                    raise FinalRefused(f"{path} changed after its system finished")
                if digests.setdefault((sid, protocol), digest) != digest:
                    raise FinalRefused(f"{sid} {protocol}: the resumed runs hold different results")
                entry["files"].setdefault(protocol, path)
                entry["evaluated_in"].setdefault(protocol, mark["evaluated_in"][protocol])
    for entry in out.values():
        entry["complete"] = set(entry["files"]) >= set(entry["expected"])
    return out


def open_tests(cfg_path: Path, freeze_path: Path, leakage_path: Path, experiments: Path, *,
               frozen_evaluation: bool, approved_by: str | None, runners: dict[str, Any] | None = None,
               argv: list[str] | None = None, device: str | None = None, systems: list[str] | None = None,
               protocols: list[str] | None = None, resume: list[Path] | None = None) -> Path:
    """The single S6 opening: CT-12 files per system and protocol, CT-13 reports in the run's metrics.json.

    One opening may span sessions (a GPU session has a time limit): `systems` and `protocols` limit what this run
    evaluates, `resume` reuses what stopped runs of the same freeze finished (their files are copied in). A run
    that leaves a served system pending ends `partial` without reports; the run that completes the set writes
    them."""
    if not frozen_evaluation or not approved_by:
        raise FinalRefused("the owner opens the frozen tests once: pass --frozen-evaluation and --approved-by "
                           "<owner> (INV-3, INV-24)")
    cfg = load_config(cfg_path)
    eval_cfg = load_config(cfg["evaluation_config"])
    record = preflight(cfg, freeze_path, leakage_path)
    frozen_hash = record["config_sha256"]
    body = {k: v for k, v in record.items() if k != "config_sha256"}
    hardware = probe()
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name="final-opening",
                           seed=int(cfg["seed"]), config=body, config_file=str(freeze_path), hardware=hardware,
                           command=_command(argv))
    assert ctx.record["config_sha256"] == frozen_hash  # the run's config is the freeze record (AD-7)
    served = [s for s in record["systems"] if s.get("evidence_label") != "DEFERRED"]
    ids = [s["system_id"] for s in served]
    if systems is not None and (unknown := sorted(set(systems) - set(ids))):
        raise FinalRefused(f"--systems names {', '.join(unknown)}: not served by the freeze record")
    if protocols is not None and (bad := sorted(set(protocols) - {"P-A", "P-B", "P-C", "P-D", "P-E"})):
        raise FinalRefused(f"--protocols names {', '.join(bad)}: not a protocol of the opening")
    prior = resumed(list(resume), frozen_hash) if resume else {}
    done = {sid for sid, entry in prior.items() if entry["complete"]}
    todo = [s for s in served if s["system_id"] not in done and (systems is None or s["system_id"] in systems)]
    given = runners or {}
    for s in served:  # every system left must load before any test read; each is released at once (one fits in RAM)
        if s["system_id"] not in given and s["system_id"] not in done:
            make_runner(s, device)  # discarded: nothing keeps it, and the collection frees its indexes and models
            gc.collect()
    access = {"frozen_evaluation": True, "config_hash": frozen_hash, "run_id": ctx.record["run_id"],
              "freeze_record": Path(freeze_path), "run_record": ctx.record}
    ledger = Path(eval_cfg["frozen_ledger"])
    data = {s: load_eval_data(cfg, s, ledger, **access) for s in TEST_SPLITS}
    _, manifest_path = data_dirs(cfg)
    manifest = read_split_manifest(manifest_path)
    check_access(manifest, "challenge", caller=EVALUATOR, ledger=ledger, **access)   # INV-10: P-D reads it
    items, pd_header = load_challenge_gold(Path(record["challenge_freeze"]))
    unseen_ids = set((manifest_path.parent / manifest["unseen_product_ids_file"]).read_text().split())
    from substituterank.retrieval.b2_report import breakdown_inputs

    sources, categories = breakdown_inputs(cfg, data["test_official"])
    files: dict[str, dict[str, dict[str, Any]]] = {}
    pd_metrics = {}
    finished, evaluated_in = [], {}
    for s in served:  # one system in memory at a time
        sid = s["system_id"]
        before = prior.get(sid, {"files": {}, "expected": None, "evaluated_in": {}})
        if s in todo:
            runner = given.get(sid) or make_runner(s, device)
            expected = list(runner.protocols)
            want = {p for p in expected if p not in before["files"] and (protocols is None or p in protocols)}
            out = evaluate(sid, runner, data, unseen_ids=unseen_ids, items=items, eval_cfg=eval_cfg,
                           top_k=int(cfg["top_k"]), sources=sources, categories=categories, only=want)
            del runner  # before the next system loads
            gc.collect()
        elif before["files"]:  # finished, or partly done and not evaluated here: carried into this run
            expected, out = before["expected"], {}
        else:
            continue
        where = {**before["evaluated_in"], **{p: {"run_id": ctx.record["run_id"], "device": device,
                                                  "hardware": hardware} for p in out}}
        # resumed files are copied in and read back for what the reports need
        out.update({protocol: read_per_query(path) for protocol, path in before["files"].items()})
        digests = {}
        for protocol, lines in out.items():
            path = write_per_query(ctx.run_dir / "per_query" / sid / f"{protocol}-{split_of(protocol)}.jsonl", lines)
            digests[protocol] = sha256_file(path)
            files.setdefault(protocol, {})[sid] = {"path": str(path), "lines": kept(protocol, lines)}
        if "P-D" in out:
            pd_metrics[sid] = run_pd(Path(record["challenge_freeze"]), pd_system(items, out["P-D"]),
                                     int(eval_cfg["suitable_k"]))[0]
        del out
        gc.collect()
        (ctx.run_dir / "per_query" / sid / DONE_FILE).write_text(json.dumps(
            {"system_id": sid, "config_sha256": frozen_hash, "files": digests, "expected": expected,
             "resumed": sorted(before["files"]), "evaluated_in": where}, indent=2, sort_keys=True) + "\n")
        evaluated_in[sid] = {p: w["run_id"] for p, w in where.items()}
        if set(digests) >= set(expected):
            finished.append(sid)
    pending = [sid for sid in ids if sid not in finished]
    common = dict(frozen_evaluation=True, freeze_record=str(freeze_path), approved_by=approved_by, device=device,
                  split_manifest_sha256=record["split_manifest_sha256"], resumed_from=[str(p) for p in resume or []],
                  resumed_systems=sorted(done), protocols=protocols, evaluated_in=evaluated_in, evaluated_systems=[s["system_id"] for s in todo])
    if pending:
        ctx.record.update(**common, splits_read=[*TEST_SPLITS, "challenge"], selected_checkpoint=None,
                          selection_reason="none: test numbers choose nothing (INV-2)")
        return ctx.finish(outcome="partial", metrics={"finished": finished, "pending": pending, "protocols_done": {
            sid: sorted(json.loads((ctx.run_dir / "per_query" / sid / DONE_FILE).read_text())["files"])
            for sid in ids if (ctx.run_dir / "per_query" / sid / DONE_FILE).is_file()}})
    context = {"run_id": ctx.record["run_id"], "split_manifest_sha256": record["split_manifest_sha256"],
               "seeds": [int(cfg["seed"])], "hardware": hardware, "systems": {s["system_id"]: s for s in served},
               "command_and_config": {"command": ctx.record["command"], "config_sha256": frozen_hash},
               "n_queries": {s: len(d.query_ids) for s, d in data.items()}, "pd_header": pd_header,
               "pd_n_items": len(items)}
    reports = ft.system_reports(files, pd_metrics, context, eval_cfg)
    ctx.record.update(**common, splits_read=[*TEST_SPLITS, "challenge"], per_query_outputs=str(ctx.run_dir / "per_query"),
                      challenge_freeze_sha256=pd_header["challenge_freeze_sha256"],
                      model_artifact_ids=sorted({i for s in served for i in s["model_artifact_ids"]}),
                      index_ids=sorted({i for s in served for i in s["index_ids"]}), selected_checkpoint=None,
                      selection_reason="none: test numbers choose nothing (INV-2)")
    return ctx.finish(outcome="success", metrics=reports)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["leakage", "freeze", "open", "tables"])
    parser.add_argument("--config", type=Path, default=Path("configs/final.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--approved-by", default=None)
    parser.add_argument("--freeze", type=Path, default=None, help="open: the freeze.json written by `freeze`")
    parser.add_argument("--leakage", type=Path, default=None, help="open: the metrics.json written by `leakage`")
    parser.add_argument("--frozen-evaluation", action="store_true", help="open: the frozen-evaluation flag (AD-7)")
    parser.add_argument("--opening", type=Path, default=None, help="tables: the opening's run folder")
    parser.add_argument("--device", default=None, help="open: model device override (cpu | cuda | auto)")
    parser.add_argument("--systems", default=None, help="open: comma-separated systems to evaluate in this run")
    parser.add_argument("--protocols", default=None, help="open: comma-separated protocols to evaluate in this run")
    parser.add_argument("--resume", type=Path, nargs="+", default=None, help="open: stopped opening run folders")
    args = parser.parse_args(argv)
    try:
        if args.command == "leakage":
            path = leakage(args.config, args.experiments, argv=argv)
            if json.loads(path.read_text())["status"] != "passed":
                print(f"error: leakage check failed; status file {path}", file=sys.stderr)
                return 1
        elif args.command == "freeze":
            path = freeze(args.config, args.experiments, approved_by=args.approved_by, argv=argv)
        elif args.command == "open":
            if args.freeze is None or args.leakage is None:
                parser.error("open needs --freeze and --leakage")
            path = open_tests(args.config, args.freeze, args.leakage, args.experiments,
                              frozen_evaluation=args.frozen_evaluation, approved_by=args.approved_by, argv=argv,
                              device=args.device, resume=args.resume,
                              protocols=args.protocols.split(",") if args.protocols else None,
                              systems=args.systems.split(",") if args.systems else None)
        else:
            if args.opening is None:
                parser.error("tables needs --opening")
            path = ft.tables(args.config, args.opening, args.experiments, argv=argv, command=_command(argv))
    except (FinalRefused, FrozenSplitError, ft.ReportError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
