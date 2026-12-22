"""Hard-negative miner: experiment B (E03 story 3.3) BM25 negatives and experiment C (story 3.4) dense negatives
with verified constraint violations, both behind the false-negative filters.

Usage: python -m substituterank.retrieval.mine_negatives --config configs/expb.yaml [--experiments experiments]
       python -m substituterank.retrieval.mine_negatives --config configs/expc.yaml   # one experiment C round

It mines exactly the train queries the B2 trainer samples under the same config and seed (INV-1). Candidates are the
top `negatives.top_k` rows of the B0 BM25 index named by its CT-10 manifest (E03-REQ-48). Per candidate, in order:
judged E or S is dropped (REQ-43); judged C or I is kept (REQ-42); an unjudged score above anchor - margin is dropped
(REQ-44, INV-9); an unjudged score below it follows `negatives.unjudged_below_margin` (keep | drop). The anchor is the
query's lowest-scoring sampled positive. The margin is chosen on validation (REQ-45, INV-2). The set is written with
its SHA-256 and the drop counts per reason (REQ-47). Queries are scored one at a time, so memory stays at the index
plus one score vector.

Experiment C (`negatives.source: dense`) reads the CT-10 vector index that `negatives.previous_run` built (E03-REQ-51)
and refuses to start without E05's evaluator, rule extractor, schema registry and CT-07 store (REQ-54). For queries
the rule extractor parses with a hard constraint, each candidate gets its CT-08 state: Unknown is dropped (REQ-53,
INV-9) and a Violated candidate below the margin is kept as `verified_violation` (REQ-52); a judged E or S label
still wins. Other queries follow the experiment B rules unchanged.
"""

from __future__ import annotations

import argparse
import importlib
import json
import math
import shutil
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import faiss
import numpy as np
import pyarrow.parquet as pq
import torch

from substituterank.common.config import config_sha256, load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.data_processing.split import read_split_manifest
from substituterank.evaluation.eval_data import data_dirs, load_eval_data
from substituterank.evaluation.gates import check_run_record
from substituterank.evaluation.guard import FrozenSplitError
from substituterank.retrieval import train_biencoder as tb
from substituterank.retrieval.bm25 import BM25Index
from substituterank.retrieval.dense import TIE_MARGIN, Encoder
from substituterank.retrieval.manifests import ManifestError, read_id_map, read_manifest, sha256_file, top_k_rows

SOURCES = {"bm25": "bm25", "dense": "vector"}  # negative source -> the CT-10 index_kind it must read (E03-REQ-48)
EXPERIMENT = {"bm25": "expb", "dense": "expc"}
# E05 modules experiment C needs (E03-REQ-54); imported when the run starts, so a missing one refuses the run.
CONSTRAINT_MODULES = {"CT-08 evaluator": "substituterank.constraints.evaluator",
                      "CT-06 rule extractor": "substituterank.constraints.query_rules"}
POLICIES = ("keep", "drop")          # unjudged candidates below the margin (story 3.3 open question)
SUITABLE, UNSUITABLE = ("E", "S"), ("C", "I")
MARGIN_METRIC = "youden_j"
CALLER = "negative_miner"
# query text -> (top-k candidates best first, score of any catalog product or None)
Ranked = Callable[[str], tuple[list[tuple[str, float]], Callable[[str], float | None]]]


class NegativeSourceError(ValueError):
    """The negatives config names an unknown source or an index of the wrong kind."""


class MiningRecordError(ValueError):
    """A mining run record lacks the margin, its validation reason or the set hash (E03-REQ-45)."""


def filter_candidates(candidates: list[tuple[str, float]], judged: dict[str, str], *, anchor: float, margin: float,
                      unjudged_below_margin: str, states: dict[str, str] | None = None
                      ) -> tuple[list[dict[str, Any]], Counter]:
    """Kept negatives in candidate order and drop counts per reason, for one query. `states` (experiment C) maps
    each candidate to its CT-08 state; None means the query has no hard constraint and the story 3.3 rules apply."""
    if unjudged_below_margin not in POLICIES:
        raise ValueError(f"negatives.unjudged_below_margin {unjudged_below_margin!r} is not one of {POLICIES}")
    kept, drops = [], Counter()
    for pid, score in candidates:
        label = judged.get(pid)
        state = None if states is None else states[pid]
        if label in SUITABLE:
            drops["suitable_judged"] += 1
        elif state == "unknown":
            drops["unknown_state"] += 1
        elif label not in UNSUITABLE and score > anchor - margin:
            drops["false_negative_margin"] += 1
        elif state != "violated" and label not in UNSUITABLE and unjudged_below_margin == "drop":
            drops["unjudged_below_margin"] += 1
        else:
            entry = {"product_id": pid, "label": label, "score": round(float(score), 4)}
            if state is not None:
                reason = ("verified_violation" if state == "violated" else
                          "judged_unsuitable" if label in UNSUITABLE else "unjudged_below_margin")
                entry.update(state=state, reason=reason)
            kept.append(entry)
    return kept, drops


def candidate_state(result: dict[str, Any]) -> str:
    """One CT-08 state per candidate: any Violated hard constraint makes it Violated, else any Unknown, Unknown."""
    return "violated" if result["n_violated"] else "unknown" if result["n_unknown"] else "satisfied"


def candidate_states(parsed: dict[str, Any], rows_by_pid: dict[str, list[dict]], pids: list[str],
                     registry: dict[str, Any], evaluate: Callable | None = None) -> dict[str, str] | None:
    """Product -> CT-08 state for one parsed query; None when the parse has no hard constraint (empty or failed)."""
    if parsed["parse_status"] != "parsed" or not any(c.get("hard", True) for c in parsed["constraints"]):
        return None
    if evaluate is None:
        from substituterank.constraints.evaluator import evaluate
    return {p: candidate_state(evaluate(parsed, rows_by_pid.get(p, []), p, registry=registry)) for p in pids}


def disagreements(candidates: list[tuple[str, float]], judged: dict[str, str], states: dict[str, str] | None
                  ) -> list[dict[str, str]]:
    """Judged E or S candidates the evaluator calls Violated: the label wins, the disagreement is logged."""
    if states is None:
        return []
    return [{"product_id": p, "label": judged[p]} for p, _ in candidates
            if judged.get(p) in SUITABLE and states.get(p) == "violated"]


def margin_sweep(ranked: Ranked, queries: dict[str, str], judged: dict[str, dict[str, str]], *,
                 positive_labels: set[str], grid: list[float]) -> dict[float, float | None]:
    """Youden's J (TPR - FPR) per margin of "score > positive - margin" as a detector of judged-suitable products,
    over the other judged top-k candidates of each validation positive row; None without both classes."""
    counts = {m: [0, 0, 0, 0] for m in grid}  # flagged suitable, suitable, flagged unsuitable, unsuitable
    for q in sorted(queries):
        labels = judged.get(q, {})
        positives = sorted(p for p, label in labels.items() if label in positive_labels)
        if not positives:
            continue
        candidates, score_of = ranked(queries[q])
        seen = [(p, s, labels[p] in SUITABLE) for p, s in candidates if p in labels]
        for pos in positives:
            anchor = score_of(pos)
            if anchor is None:
                continue
            for p, s, suitable in seen:
                if p == pos:
                    continue
                for m, c in counts.items():
                    flagged = s > anchor - m
                    c[0 if suitable else 2] += flagged
                    c[1 if suitable else 3] += 1
    return {m: (c[0] / c[1] - c[2] / c[3]) if c[1] and c[3] else None for m, c in counts.items()}


def choose_margin(grid: list[float], evaluate: Callable[[float], float | None], *, metric: str
                  ) -> tuple[float, str, dict[float, float | None]]:
    """Highest validation metric wins; the smaller margin wins a tie (INV-2, E03-REQ-45)."""
    values = {m: evaluate(m) for m in grid}
    scored = [(v, -m) for m, v in values.items() if v is not None]
    if not scored:
        raise ValueError(f"no validation {metric} for any margin in {grid}")
    best_value, neg_margin = max(scored)
    margin = -neg_margin
    reason = (f"max validation {metric} of the false-negative margin rule over margins {sorted(grid)}: "
              f"margin {margin} = {best_value:.6f}")
    return margin, reason, values


def check_mining_record(record: dict[str, Any]) -> None:
    """E02's run-record gate plus the margin, its validation reason and the set hash (E03-REQ-45, REQ-47)."""
    check_run_record(record)
    for name in ("false_negative_margin", "selection_reason", "negative_set_sha256"):
        if record.get(name) is None:
            raise MiningRecordError(f"mining run record lacks {name}")
    if "validation" not in record["selection_reason"]:
        raise MiningRecordError("selection_reason must name the validation metric that chose the margin")


def check_queries(queries: dict[str, str], manifest_path: Path, freeze_manifest: Path | None) -> str:
    """Train split only (E03-REQ-41) and no challenge item (E03-REQ-46), before anything is written."""
    tb.check_train_only(sorted(queries), manifest_path)
    return tb.check_challenge(queries, freeze_manifest)


def mine_set(ranked: Ranked, queries: dict[str, str], positives: dict[str, list[str]],
             judged: dict[str, dict[str, str]], *, manifest_path: Path, freeze_manifest: Path | None, per_query: int,
             margin: float, unjudged_below_margin: str, out_dir: Path, meta: dict[str, Any],
             states: dict[str, dict[str, str] | None] | None = None) -> dict[str, Any]:
    """Stream the negative set to `out_dir` (via a temp folder) and return its NEGATIVES.json metadata.
    `states` (experiment C): query -> candidate CT-08 states, or None for a query without a hard constraint."""
    challenge = check_queries(queries, manifest_path, freeze_manifest)
    out_dir = Path(out_dir)
    tmp = out_dir.with_name(f".tmp-{out_dir.name}")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    drops, kept_counts, disagree, n_lines, n_negatives = Counter(), Counter(), [], 0, 0
    with (tmp / tb.NEGATIVES_FILE).open("w") as fh:
        for q in sorted(queries):
            candidates, score_of = ranked(queries[q])
            anchors = [s for s in map(score_of, positives.get(q, [])) if s is not None]
            q_states = (states or {}).get(q)
            kept, dropped = filter_candidates(candidates, judged.get(q, {}), anchor=min(anchors, default=-math.inf),
                                              margin=margin, unjudged_below_margin=unjudged_below_margin,
                                              states=q_states)
            disagree += [{"query_id": q, **d} for d in disagreements(candidates, judged.get(q, {}), q_states)]
            drops.update(dropped)
            if len(kept) > per_query:
                drops["per_query_cap"] += len(kept) - per_query
                kept = kept[:per_query]
            kept_counts.update(k["reason"] for k in kept if "reason" in k)
            if kept:
                fh.write(json.dumps({"query_id": q, "negatives": kept}, sort_keys=True) + "\n")
                n_lines, n_negatives = n_lines + 1, n_negatives + len(kept)
    meta = {**meta, "file": tb.NEGATIVES_FILE, "sha256": sha256_file(tmp / tb.NEGATIVES_FILE),
            "false_negative_margin": margin, "unjudged_below_margin": unjudged_below_margin, "per_query": per_query,
            "anchor": "lowest-scoring sampled positive of the query", "n_queries": len(queries),
            "n_queries_with_negatives": n_lines, "n_negatives": n_negatives,
            "drop_counts": {k: v for k, v in sorted(drops.items()) if v}, "challenge_check": challenge}
    if states is not None:
        meta.update(n_queries_with_states=sum(v is not None for v in states.values()),
                    kept_counts=dict(sorted(kept_counts.items())),
                    label_evaluator_disagreements={"n": len(disagree), "examples": disagree[:20]})
    (tmp / tb.NEGATIVES_META).write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    shutil.rmtree(out_dir, ignore_errors=True)
    tmp.rename(out_dir)
    return meta


def bm25_ranked(index: BM25Index, top_k: int) -> Ranked:
    def ranked(text: str):
        scores = index.scores(text)
        rows = top_k_rows(scores, top_k)
        return ([(index.keys[r][1], float(scores[r])) for r in rows],
                lambda pid: float(scores[index.row_of[pid]]) if pid in index.row_of else None)
    return ranked


def dense_ranked(index_dir: Path, manifest: dict[str, Any], encoder: Encoder, texts: list[str], top_k: int,
                 batch: int = 2048) -> Ranked:
    """Exact flat inner-product top-k of every text over the memory-mapped CT-10 embeddings, ties by row (AD-19),
    computed up front with faiss.knn: no second in-RAM copy of the catalog vectors as DenseIndex makes."""
    vectors = np.load(Path(index_dir) / manifest["embeddings_file"], mmap_mode="r")
    keys = read_id_map(index_dir, manifest)
    row_of = {pid: i for i, (_, pid) in enumerate(keys)}
    texts = sorted(set(texts))
    pos = {t: i for i, t in enumerate(texts)}
    qvecs = encoder.encode(texts, query=True, batch_size=256)
    k, n = min(top_k, len(keys)), min(top_k + TIE_MARGIN, len(keys))
    rows, scores = np.empty((len(texts), k), dtype=np.int64), np.empty((len(texts), k), dtype=np.float32)
    for start in range(0, len(texts), batch):
        dist, idx = faiss.knn(qvecs[start:start + batch], vectors, n, metric=faiss.METRIC_INNER_PRODUCT)
        for j, (d, i) in enumerate(zip(dist, idx)):
            order = np.lexsort((i, -d))[:k]  # score desc, then row asc, as DenseIndex.search
            rows[start + j], scores[start + j] = i[order], d[order]

    def ranked(text: str):
        i = pos[text]
        q = qvecs[i]
        return ([(keys[r][1], float(s)) for r, s in zip(rows[i], scores[i])],
                lambda pid: float(vectors[row_of[pid]] @ q) if pid in row_of else None)
    return ranked


def check_constraint_artifacts(n: dict[str, Any]) -> dict[str, Any]:
    """E03-REQ-54: E05's evaluator (CT-08), rule extractor and schema registry (CT-06) and attribute store (CT-07)
    must all be present and agree on the schema version; returns their versions and loaded modules."""
    c = n.get("constraints") or {}
    modules = {}
    for artifact, name in CONSTRAINT_MODULES.items():
        try:
            modules[artifact] = importlib.import_module(name)
        except ImportError as exc:
            raise NegativeSourceError(f"experiment C needs the E05 {artifact} ({name}): {exc}") from exc
    store, schema = Path(c.get("attribute_store") or ""), Path(c.get("schema") or "")
    if not c.get("attribute_store") or not store.is_file():
        raise NegativeSourceError(f"experiment C needs the CT-07 attribute store: {store} not found "
                                  "(python -m substituterank.constraints.attribute_store)")
    if not c.get("schema") or not schema.is_file():
        raise NegativeSourceError(f"experiment C needs the CT-06 attribute schema registry: {schema} not found")
    from substituterank.constraints.schema import load_registry

    registry = load_registry(schema)
    versions = pq.read_table(store, columns=["schema_version", "extractor_version"]).to_pandas().drop_duplicates()
    if versions["schema_version"].tolist() != [registry["schema_version"]]:
        raise NegativeSourceError(f"CT-07 store {store} has schema version(s) {versions['schema_version'].tolist()}; "
                                  f"the CT-06 registry {schema} is {registry['schema_version']}")
    query_rules = modules["CT-06 rule extractor"]
    return {"registry": registry, "evaluate": modules["CT-08 evaluator"].evaluate, "parse": query_rules.parse_query,
            "meta": {"attribute_store": str(store), "attribute_store_sha256": sha256_file(store),
                     "schema": str(schema), "schema_version": registry["schema_version"],
                     "product_extractor_version": versions["extractor_version"].tolist(),
                     "query_extractor_version": query_rules.EXTRACTOR_VERSION}}


def _previous_index(cfg: dict[str, Any], n: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Experiment C: the index_id the previous round's training run built (E03-REQ-51)."""
    if not n.get("previous_run"):
        raise NegativeSourceError("negatives.previous_run is unset: name the previous round's training run")
    path = Path(n["previous_run"]) / "run.json"
    if not path.is_file():
        raise NegativeSourceError(f"negatives.previous_run: {path} not found")
    record = json.loads(path.read_text())
    if not record.get("index_id"):
        raise NegativeSourceError(f"negatives.previous_run {record.get('run_id')} names no index_id")
    if n.get("index_id") and n["index_id"] != record["index_id"]:
        raise NegativeSourceError(f"negatives.index_id {n['index_id']} differs from the previous run's "
                                  f"{record['index_id']}")
    return record["index_id"], record


def negative_source(cfg: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
    """The index folder and CT-10 manifest for `negatives.source`; a wrong kind is refused (E03-REQ-48, REQ-51).
    Experiment C also refuses to start without E05's artifacts (REQ-54)."""
    n = cfg.get("negatives") or {}
    if n.get("source") not in SOURCES:
        raise NegativeSourceError(f"negatives.source {n.get('source')!r} is not built; only {sorted(SOURCES)}")
    required = ("dir", "top_k", "per_query", "margin_grid", "round") + (("index_id",) if n["source"] == "bm25" else ())
    for key in required:
        if n.get(key) in (None, []):
            raise NegativeSourceError(f"negatives.{key} is unset")
    if n.get("unjudged_below_margin") not in POLICIES:
        raise NegativeSourceError(f"negatives.unjudged_below_margin must be one of {POLICIES}")
    index_id = _previous_index(cfg, n)[0] if n["source"] == "dense" else n["index_id"]
    directory = Path(cfg.get("indexes_dir", "indexes")) / index_id
    try:
        manifest = read_manifest(directory)
    except ManifestError as exc:
        raise NegativeSourceError(f"negatives index {index_id}: {exc}") from exc
    kind = SOURCES[n["source"]]
    if manifest.get("index_kind") != kind:
        raise NegativeSourceError(f"index {index_id} has index_kind {manifest.get('index_kind')!r}; "
                                  f"negatives.source {n['source']} needs {kind}")
    return directory, manifest


def _dense_encoder(cfg: dict[str, Any], index_m: dict[str, Any]) -> Encoder:
    """The fine-tuned encoder that built the index (CT-09 artifact named by its CT-10 manifest)."""
    d = cfg["dense"]
    path = Path(cfg.get("models_dir", "models")) / index_m["model_artifact_id"]
    try:
        artifact = read_manifest(path)["artifact_id"]
    except ManifestError as exc:
        raise NegativeSourceError(f"index {index_m['index_id']} needs model {index_m['model_artifact_id']}: {exc}") from exc
    if artifact != index_m["model_artifact_id"]:
        raise NegativeSourceError(f"model {path} is {artifact}, index {index_m['index_id']} needs "
                                  f"{index_m['model_artifact_id']}")
    device = "cuda" if torch.cuda.is_available() else "cpu"  # a pod encodes on its GPU, as the index was
    return Encoder(path, max_seq_length=d["max_seq_length"], query_prefix=d["query_prefix"] or "",
                   pooling=d["pooling"], device=device, amp=device == "cuda")


def query_states(e05: dict[str, Any], queries: dict[str, str], ranked: Ranked
                 ) -> tuple[dict[str, dict[str, str] | None], dict[str, int]]:
    """CT-08 states of every candidate of every query the rule extractor parses with a hard constraint."""
    parses = {q: e05["parse"](text, registry=e05["registry"]) for q, text in queries.items()}
    status = Counter(p["parse_status"] for p in parses.values())
    constrained = {q for q, p in parses.items()
                   if p["parse_status"] == "parsed" and any(c.get("hard", True) for c in p["constraints"])}
    cands = {q: [pid for pid, _ in ranked(queries[q])[0]] for q in sorted(constrained)}
    from substituterank.constraints.challenge import store_rows

    rows = store_rows(Path(e05["meta"]["attribute_store"]), sorted({p for ps in cands.values() for p in ps}))
    states = {q: (candidate_states(parses[q], rows, cands[q], e05["registry"], e05["evaluate"])
                  if q in constrained else None) for q in queries}
    return states, {**dict(sorted(status.items())), "with_hard_constraint": len(constrained)}


def run(cfg_path: Path, experiments: Path, *, tracker: str | None = None, argv: list[str] | None = None) -> Path:
    """One mining run end to end; a CT-11 record is written whatever the outcome."""
    cfg = load_config(cfg_path)
    t, n = cfg["train"], cfg.get("negatives") or {}
    index_dir, index_m = negative_source(cfg)
    e05 = check_constraint_artifacts(n) if n["source"] == "dense" else None  # E03-REQ-54, before any write
    tb.validate_train_config(t)
    eval_cfg = load_config(cfg["evaluation_config"])
    ledger, seed = Path(eval_cfg["frozen_ledger"]), int(cfg["seed"])
    _, manifest_path = data_dirs(cfg)
    split_m = read_split_manifest(manifest_path)
    ctx = RunContext.start(experiments_root=experiments, capability="retrieval",
                           name=f"{EXPERIMENT[n['source']]}-mine-{n['source']}-r{n['round']}", seed=seed, config=cfg,
                           config_file=str(cfg_path), tracker=tracker or "none", hardware=probe(),
                           command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    ctx.record.update(split_manifest_sha256=split_m["split_manifest_sha256"], index_id=index_m["index_id"],
                      negative_source=n["source"], unjudged_below_margin=n["unjudged_below_margin"])
    if n["source"] == "dense":
        ctx.record.update(previous_run=str(n["previous_run"]), constraint_artifacts=e05["meta"])
    try:
        # The trainer's own sample under this config and seed: the miner sees the queries B will train on.
        data = tb.build_train_data(tb.load_train_rows(cfg, manifest_path, ledger, caller=CALLER), lambda ids: {},
                                   t, seed)
        positives: dict[str, list[str]] = {}
        for q, p, _ in data.pairs:
            positives.setdefault(q, []).append(p)
        freeze = t.get("challenge_freeze_manifest") or split_m["splits"]["challenge"].get("freeze_manifest")
        freeze = Path(freeze) if freeze else None
        check_queries(data.queries, manifest_path, freeze)  # fail before the index loads
        ctx.log(f"{len(data.queries)} train queries, {len(data.pairs)} positive rows")
        val = load_eval_data(cfg, "validation", ledger)
        if n["source"] == "dense":
            ranked = dense_ranked(index_dir, index_m, _dense_encoder(cfg, index_m),
                                  list(data.queries.values()) + list(val.queries.values()), int(n["top_k"]))
            states, parse_counts = query_states(e05, data.queries, ranked)
            ctx.log(f"CT-06 parses of the train queries: {parse_counts}")
        else:
            ranked, states, parse_counts = bm25_ranked(BM25Index.load(index_dir), int(n["top_k"])), None, None
        us = val.judgments[val.judgments["product_locale"] == "us"]
        val_judged: dict[str, dict[str, str]] = {}
        for q, p, label in us[["query_id", "product_id", "esci_label"]].itertuples(index=False):
            val_judged.setdefault(q, {})[p] = label
        grid = [float(m) for m in n["margin_grid"]]
        positive_labels = {label for label, w in tb.label_weights(t).items() if w > 0}
        sweep = margin_sweep(ranked, val.queries, val_judged, positive_labels=positive_labels, grid=grid)
        margin, reason, values = choose_margin(grid, sweep.get, metric=MARGIN_METRIC)
        ctx.log(reason)
        meta = mine_set(ranked, data.queries, positives, data.judged, manifest_path=manifest_path,
                        freeze_manifest=freeze, per_query=int(n["per_query"]), margin=margin,
                        unjudged_below_margin=n["unjudged_below_margin"], out_dir=Path(n["dir"]), states=states,
                        meta={"round": int(n["round"]), "source": n["source"], "index_id": index_m["index_id"],
                              "index_id_map_sha256": index_m["id_map_sha256"],
                              "catalog_sha256": index_m["catalog_sha256"], "top_k": int(n["top_k"]),
                              "split_manifest_sha256": split_m["split_manifest_sha256"],
                              "selection_reason": reason, "run_id": ctx.record["run_id"],
                              "config_sha256": config_sha256(cfg),
                              **({"previous_run_id": Path(n["previous_run"]).name, "constraints": e05["meta"],
                                  "parse_status_counts": parse_counts} if e05 else {})})
        ctx.record.update(false_negative_margin=margin, selection_reason=reason,
                          validation_metrics={MARGIN_METRIC: {str(m): v for m, v in values.items()}},
                          negative_set=str(n["dir"]), negative_set_sha256=meta["sha256"],
                          drop_counts=meta["drop_counts"], n_negatives=meta["n_negatives"],
                          n_queries=meta["n_queries"], n_queries_with_negatives=meta["n_queries_with_negatives"],
                          challenge_check=meta["challenge_check"], splits_read=["train", "validation"],
                          **{k: meta[k] for k in ("kept_counts", "label_evaluator_disagreements") if k in meta})
        check_mining_record(ctx.record)
        return ctx.finish(outcome="success", metrics={"negative_set": meta, MARGIN_METRIC: ctx.record[
            "validation_metrics"][MARGIN_METRIC]})
    except BaseException as exc:
        ctx.record["error"] = f"{type(exc).__name__}: {exc}"
        ctx.finish(outcome="failed")
        raise


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--experiments", default=Path("experiments"), type=Path)
    parser.add_argument("--tracker", default=None)
    args = parser.parse_args(argv)
    tracker = args.tracker or load_config(args.config).get("tracker", "none")
    try:
        run_dir = run(args.config, args.experiments, tracker=tracker, argv=argv)
    except (NegativeSourceError, MiningRecordError, tb.TrainConfigError, tb.SplitAccessError,
            tb.ChallengeLeakError, FrozenSplitError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run record: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
