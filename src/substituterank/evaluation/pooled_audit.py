"""Pooled audit of unjudged P-B results: how far judged recall under-counts (E02-REQ-95 … REQ-101).

`sheet` samples validation queries, pools the unjudged products inside each listed system's top K and writes a
blind label sheet (no system, rank or score). The owner fills `label` with E, S, C or I. `score` checks the
sheet and reports each system's share of its pooled unjudged top-K products labelled E or S, with a 95% CI
over whole queries, then attaches it as `pooled_audit` to the P-B reports. Audit labels never become judgments.

Usage:
  python -m substituterank.evaluation.pooled_audit sheet --config configs/audit.yaml
  python -m substituterank.evaluation.pooled_audit score --config configs/audit.yaml \
      --sheet data/audit/pooled-audit-validation.csv --pool experiments/<sheet run>/pool.json
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from substituterank.common.config import load_config
from substituterank.common.run_record import RunContext
from substituterank.common.seeding import seed_everything
from substituterank.evaluation.bootstrap import resample_query_ids
from substituterank.evaluation.eval_data import data_dirs, load_eval_data
from substituterank.evaluation.protocols import judged_lists, read_per_query
from substituterank.evaluation.report import attach_pooled_audit
from substituterank.retrieval.manifests import sha256_file

DEFAULT_N_QUERIES = 50
SHEET_COLUMNS = ["query_id", "query", "product_locale", "product_id", "product_text", "label"]
LABELS = ("E", "S", "C", "I")
RELEVANT = ("E", "S")
Key = tuple[str, str]  # (product_locale, product_id)
Pool = dict[str, dict[Key, list[str]]]  # query_id -> product key -> systems that retrieved it


class AuditError(ValueError):
    """The audit sample, pool or label sheet breaks a rule; nothing is written."""


def sample_queries(validation_ids: list[str], n: int | None, seed: int) -> list[str]:
    """`n` distinct validation IDs (default 50), drawn with the config seed, sorted."""
    ids = sorted(set(map(str, validation_ids)))
    n = min(int(n or DEFAULT_N_QUERIES), len(ids))
    return sorted(np.random.default_rng(seed).choice(ids, size=n, replace=False).tolist())


def check_validation(sample: list[str], validation_ids: list[str]) -> None:
    """INV-3: every audited query is a validation query."""
    allowed = set(map(str, validation_ids))
    outside = [q for q in sample if str(q) not in allowed]
    if outside:
        raise AuditError(f"audit sample holds non-validation query(ies) {', '.join(map(str, outside))} (INV-3)")


def top_k(lines: list[dict[str, Any]], sample: list[str], k: int) -> dict[str, list[Key]]:
    """Product keys of each sampled query's first `k` ranked items (CT-12 P-B lines)."""
    wanted = set(sample)
    out: dict[str, list[Key]] = {}
    for ln in lines:
        if ln["query_id"] in wanted:
            ranked = sorted(ln["ranked"], key=lambda it: it["rank"])[:k]
            out[ln["query_id"]] = [(it.get("product_locale", "us"), it["product_id"]) for it in ranked]
    return out


def pool_unjudged(tops: dict[str, dict[str, list[Key]]], judged: dict[str, set[Key]], sample: list[str]) -> Pool:
    """Unjudged products of every system's top K per query, one entry per product key."""
    pool: Pool = {}
    for q in sample:
        entry: dict[Key, list[str]] = {}
        for system in sorted(tops):
            for key in tops[system].get(q, []):
                if key not in judged.get(q, set()):
                    entry.setdefault(key, []).append(system)
        pool[q] = entry
    return pool


def write_sheet(path: Path, sample: list[str], validation_ids: list[str], pool: Pool, queries: dict[str, str],
                texts: dict[Key, str]) -> str:
    """Blind CSV, rows by (query_id, product key), empty `label`; returns its SHA-256."""
    check_validation(sample, validation_ids)
    rows = [{"query_id": q, "query": queries[q], "product_locale": loc, "product_id": pid,
             "product_text": texts[(loc, pid)], "label": ""}
            for q in sorted(pool) for loc, pid in sorted(pool[q])]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=SHEET_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return sha256_file(path)


def save_pool(path: Path, pool: Pool, **meta: Any) -> Path:
    """The system membership kept away from the sheet; the scorer needs it."""
    body = {**meta, "pool": {q: [{"product_locale": loc, "product_id": pid, "systems": systems}
                                 for (loc, pid), systems in sorted(entry.items())] for q, entry in pool.items()}}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body, indent=2, sort_keys=True) + "\n")
    return path


def load_pool(path: Path) -> tuple[Pool, dict[str, Any]]:
    body = json.loads(Path(path).read_text())
    pool = {q: {(e["product_locale"], e["product_id"]): e["systems"] for e in entries}
            for q, entries in body.pop("pool").items()}
    return pool, body


def read_labels(path: Path, pool: Pool) -> dict[tuple[str, Key], str]:
    """Labels of a complete sheet; fail naming every empty or non-E/S/C/I row and any pool mismatch."""
    labels: dict[tuple[str, Key], str] = {}
    bad = []
    with Path(path).open(newline="") as fh:
        for n, row in enumerate(csv.DictReader(fh), start=2):  # line 1 is the header
            label = (row.get("label") or "").strip().upper()
            if label not in LABELS:
                bad.append(f"row {n} ({row['query_id']}, {row['product_id']}): label {row.get('label')!r}")
            labels[(row["query_id"], (row["product_locale"], row["product_id"]))] = label
    expected = {(q, key) for q, entry in pool.items() for key in entry}
    bad += [f"missing from sheet: {q}, {key[1]}" for q, key in sorted(expected - set(labels))]
    bad += [f"not in the pool: {q}, {key[1]}" for q, key in sorted(set(labels) - expected)]
    if bad:
        raise AuditError("label sheet is not complete (E/S/C/I): " + "; ".join(bad))
    return labels


def estimate(pool: Pool, labels: dict[tuple[str, Key], str], *, n_resamples: int, seed: int) -> dict[str, Any]:
    """Per system: share of pooled unjudged top-K products labelled E or S, 95% CI over whole queries."""
    qids = sorted(pool)
    systems = sorted({s for entry in pool.values() for found in entry.values() for s in found})
    draws = resample_query_ids(qids, n_resamples, seed)
    pos = {q: i for i, q in enumerate(qids)}
    rows = np.vectorize(pos.__getitem__, otypes=[int])(draws)
    out = {}
    for system in systems:
        counts = np.array([sum(system in found for found in pool[q].values()) for q in qids], dtype=float)
        hits = np.array([sum(system in found and labels[(q, key)] in RELEVANT for key, found in pool[q].items())
                         for q in qids], dtype=float)
        den = counts[rows].sum(axis=1)
        ratios = hits[rows].sum(axis=1)[den > 0] / den[den > 0]
        low, high = (np.percentile(ratios, [2.5, 97.5]) if len(ratios) else (np.nan, np.nan))
        out[system] = {"share": float(hits.sum() / counts.sum()) if counts.sum() else None,
                       "ci95": [float(low), float(high)], "n_queries": len(qids), "n_unjudged": int(counts.sum()),
                       "n_relevant": int(hits.sum()), "relevant_labels": list(RELEVANT),
                       "n_resamples": n_resamples, "bootstrap_seed": seed}
    return out


# ---------------------------------------------------------------- commands on the real workspace

def _per_query_files(acfg: dict[str, Any], experiments: Path, seed: int) -> dict[str, Path]:
    files = dict(acfg.get("per_query_files") or {})
    missing = [s for s in acfg["systems"] if s not in files]
    if missing:
        from substituterank.evaluation.run_baselines import latest_run

        bench = (Path(acfg["benchmark_run"]) if acfg.get("benchmark_run")
                 else latest_run(experiments, f"eval-s1-benchmark-validation-s{seed}"))
        paths = json.loads((bench / "metrics.json").read_text())["P-B/es"]["per_query_paths"]
        absent = [s for s in missing if s not in paths]
        if absent:
            raise AuditError(f"no P-B per-query file for {', '.join(absent)} in {bench}; set audit.per_query_files")
        files.update({s: paths[s] for s in missing})
    return {s: Path(files[s]) for s in acfg["systems"]}


def _texts(rcfg: dict[str, Any], keys: set[Key]) -> dict[Key, str]:
    from substituterank.inference.pipeline import catalog_info

    processed, _ = data_dirs(rcfg)
    version = catalog_info(processed)["serialization_version"]
    table = pd.read_parquet(processed / f"products_serialized_{version}.parquet",
                            columns=["product_locale", "product_id", "text"],
                            filters=[("product_id", "in", sorted({pid for _, pid in keys}))])
    return {(loc, pid): text for loc, pid, text in table.itertuples(index=False) if (loc, pid) in keys}


def _start(cfg_path: Path, cfg: dict[str, Any], experiments: Path, name: str, tracker: str | None,
           argv: list[str] | None) -> RunContext:
    seed = int(cfg["seed"])
    seed_everything(seed)
    return RunContext.start(experiments_root=experiments, capability="eval", name=name, seed=seed, config=cfg,
                            config_file=str(cfg_path), tracker=tracker or cfg.get("tracker", "none"),
                            command=[sys.executable, "-m", __spec__.name, *(argv or [])])


def make_sheet(cfg_path: Path, experiments: Path, *, out: Path | None = None, tracker: str | None = None,
               argv: list[str] | None = None) -> Path:
    """Sample, pool and write the blind sheet; the pool goes to the run folder. Returns the run folder."""
    cfg = load_config(cfg_path)
    acfg = cfg.get("audit") or {}
    rcfg = load_config(cfg["retrieval_config"])
    eval_cfg = load_config(rcfg["evaluation_config"])
    k = int(acfg.get("top_k", 10))
    ctx = _start(cfg_path, cfg, experiments, "pooled-audit-sheet", tracker, argv)
    data = load_eval_data(rcfg, "validation", Path(eval_cfg["frozen_ledger"]))
    sample = sample_queries(data.query_ids, acfg.get("n_queries"), int(cfg["seed"]))
    files = _per_query_files(acfg, Path(experiments), int(rcfg["seed"]))
    tops = {s: top_k(read_per_query(p), sample, k) for s, p in files.items()}
    judged = {q: {("us", p) for p in j} for q, j in judged_lists(data.judgments, sample, "large_version").items()}
    pool = pool_unjudged(tops, judged, sample)
    texts = _texts(rcfg, {key for entry in pool.values() for key in entry})
    sheet = Path(out or acfg.get("sheet", "data/audit/pooled-audit-validation.csv"))
    sha = write_sheet(sheet, sample, data.query_ids, pool, data.queries, texts)
    pool_path = save_pool(ctx.run_dir / "pool.json", pool, query_ids=sample, systems=list(files), top_k=k,
                          sheet=str(sheet), blank_sheet_sha256=sha, split_manifest_sha256=data.split_manifest_sha256,
                          per_query_files={s: str(p) for s, p in files.items()})
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read,
                      per_query_outputs={s: str(p) for s, p in files.items()}, evidence_label="IMPLEMENTED_UNVERIFIED")
    n_pooled = sum(len(e) for e in pool.values())
    print(f"sheet: {sheet} ({n_pooled} rows, {len(sample)} queries); pool: {pool_path}", file=sys.stderr)
    return ctx.finish(outcome="success", metrics={"n_queries": len(sample), "n_pooled": n_pooled, "sheet": str(sheet),
                                                  "sheet_sha256": sha, "pool": str(pool_path)})


def score_sheet(cfg_path: Path, sheet: Path, pool_path: Path, experiments: Path, *, tracker: str | None = None,
                argv: list[str] | None = None) -> Path:
    """Check the labelled sheet, estimate the bias, attach it to the benchmark's P-B reports."""
    cfg = load_config(cfg_path)
    acfg = cfg.get("audit") or {}
    rcfg = load_config(cfg["retrieval_config"])
    eval_cfg = load_config(rcfg["evaluation_config"])
    pool, meta = load_pool(pool_path)
    labels = read_labels(sheet, pool)
    est = estimate(pool, labels, n_resamples=int(eval_cfg["n_resamples"]), seed=int(eval_cfg["bootstrap_seed"]))
    sha = sha256_file(sheet)
    for entry in est.values():
        entry["sheet_sha256"] = sha
    ctx = _start(cfg_path, cfg, experiments, "pooled-audit-score", tracker, argv)
    reports: dict[str, Any] = {}
    if not acfg.get("per_query_files"):
        from substituterank.evaluation.run_baselines import latest_run

        bench = (Path(acfg["benchmark_run"]) if acfg.get("benchmark_run")
                 else latest_run(Path(experiments), f"eval-s1-benchmark-validation-s{int(rcfg['seed'])}"))
        reports = {key: attach_pooled_audit(rep, est)
                   for key, rep in json.loads((bench / "metrics.json").read_text()).items() if rep["protocol"] == "P-B"}
    ctx.record.update(split_manifest_sha256=meta["split_manifest_sha256"], splits_read=["validation"],
                      per_query_outputs=meta.get("per_query_files"), validation_metrics=est,
                      audit_sheet=str(sheet), audit_sheet_sha256=sha, audit_pool=str(pool_path))
    return ctx.finish(outcome="success", metrics={"pooled_audit": est, "reports": reports})


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["sheet", "score"])
    parser.add_argument("--config", type=Path, default=Path("configs/audit.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--tracker", default=None)
    parser.add_argument("--out", type=Path, default=None, help="sheet path (default: audit.sheet)")
    parser.add_argument("--sheet", type=Path, default=None, help="the labelled sheet")
    parser.add_argument("--pool", type=Path, default=None, help="pool.json of the sheet run")
    args = parser.parse_args(argv)
    try:
        if args.command == "sheet":
            path = make_sheet(args.config, args.experiments, out=args.out, tracker=args.tracker, argv=argv)
        else:
            if args.sheet is None or args.pool is None:
                parser.error("score needs --sheet and --pool")
            path = score_sheet(args.config, args.sheet, args.pool, args.experiments, tracker=args.tracker, argv=argv)
        print(f"run record: {path}")
    except AuditError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
