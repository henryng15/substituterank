"""P-F latency harness (E06 story 1): seeded validation trace, replay through `SearchPipeline`, CT-18 rows, P-F report.

CLI: `benchmarks/pf.py`. Only the local serving machine writes P-F numbers (AD-22, D-013): a RunPod pod
(`RUNPOD_POD_ID`) or a CPU unlike the S0 hardware record is refused before the first request. Every timed path is
`SearchPipeline.search` (AD-2); this module reaches no retrieval, model, training or evaluation code itself.
Quality (validation nDCG@10, Recall@100) is read from the evaluation run that measured it, never recomputed here.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from substituterank.common.config import config_sha256, load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.data_processing.split import read_split_manifest
from substituterank.inference.pipeline import RERANK_STAGE, STAGES, SearchPipeline, SearchRequest

RERANK_K_SET = (10, 20, 50, 100)  # BENCHMARK_PLAN §3.1, CT-15
HARDWARE_FIELDS = ("cpu_model", "logical_cpus")  # compared with the S0 serving-machine record
CT18_FIELDS = ["request_id", "query_id", "phase", "concurrency", "stage_ms", "routed_to_teacher", "degraded",
               "rerank_k", "config_sha256", "hardware"]
PF_LABELS = ["protocol", "split_manifest_sha256", "command", "config_sha256", "seed", "hardware", "trace_sha256",
             "raw_trace_paths"]  # E06-REQ-12 (INV-22)
QUALITY = ("ndcg@10", "recall@100")


class PFRefused(RuntimeError):
    """The harness refuses to run; `code` is one of training_pod, hardware_mismatch, machine_busy, frozen_query,
    config, unsupported, report_labels (epic working names)."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --- trace -----------------------------------------------------------------------------------------------------

def validation_queries(data_config: str | Path) -> tuple[dict[str, str], str]:
    """({validation query_id: text}, split manifest hash). Reads the validation ID file only, never a frozen split."""
    data_cfg = load_config(data_config)
    processed = Path(data_cfg.get("processed_dir", "data/processed"))
    path = Path(data_cfg.get("splits_dir", processed / "splits")) / "MANIFEST.json"
    manifest = read_split_manifest(path)
    ids = set((path.parent / manifest["splits"]["validation"]["query_ids_file"]).read_text().split())
    rows = pd.read_parquet(processed / "examples.parquet", columns=["query_id", "query"],
                           filters=[("split", "==", "train")]).drop_duplicates("query_id")
    rows["query_id"] = rows["query_id"].astype(str)
    rows = rows[rows["query_id"].isin(ids)]
    return dict(zip(rows["query_id"], rows["query"])), manifest["split_manifest_sha256"]


def build_trace(queries: dict[str, str], seed: int, out: Path, *, n_queries: int | None = None,
                split_manifest_sha256: str | None = None) -> dict[str, Any]:
    """E06-REQ-01: sorted IDs, seeded permutation, first `n_queries`; writes the JSONL trace and `<file>.meta.json`."""
    ids = sorted(queries)
    order = [ids[i] for i in np.random.default_rng(seed).permutation(len(ids))][:n_queries]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps({"query_id": q, "query": queries[q]}) + "\n" for q in order))
    meta = {"seed": seed, "n_queries": len(order), "split": "validation", "sha256": sha256_file(out),
            "split_manifest_sha256": split_manifest_sha256}
    Path(f"{out}.meta.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    return meta


def read_trace(path: Path) -> tuple[list[tuple[str, str]], dict[str, Any]]:
    """Trace lines in file order and the meta, after checking the file still hashes to the meta."""
    meta = json.loads(Path(f"{path}.meta.json").read_text())
    if sha256_file(path) != meta["sha256"]:
        raise PFRefused("config", f"{path} does not hash to its meta {meta['sha256']}")
    lines = [json.loads(ln) for ln in Path(path).read_text().splitlines() if ln.strip()]
    return [(ln["query_id"], ln["query"]) for ln in lines], meta


def check_trace(query_ids: list[str], validation_ids: set[str]) -> None:
    """E06-REQ-02 (INV-2, INV-3): every trace query must be a validation query; stop naming the first that is not."""
    for q in query_ids:
        if q not in validation_ids:
            raise PFRefused("frozen_query", f"trace query {q} is not a validation query (frozen or unknown split)")


# --- gates -----------------------------------------------------------------------------------------------------

def check_serving_machine(s0_run: Path, here: dict[str, Any], env: dict[str, str] | None = None) -> str:
    """E06-REQ-11 (AD-22): refuse a RunPod pod or a CPU unlike the S0 record; returns the hardware reference."""
    env = os.environ if env is None else env
    if env.get("RUNPOD_POD_ID"):
        raise PFRefused("training_pod", "P-F numbers are never measured on a RunPod pod (AD-22)")
    s0 = json.loads((Path(s0_run) / "run.json").read_text())["hardware"]
    diff = [f for f in HARDWARE_FIELDS if s0.get(f) != here.get(f)]
    if diff:
        raise PFRefused("hardware_mismatch", ", ".join(f"{f}: {here.get(f)!r} vs S0 {s0.get(f)!r}" for f in diff))
    return Path(s0_run).name


def check_quiet(max_load_1m: float | None, loadavg: Callable[[], tuple[float, float, float]] = os.getloadavg) -> float:
    """Refuse a busy machine (another CPU job contaminates every percentile); returns the 1-minute load."""
    load = loadavg()[0]
    if max_load_1m is not None and load > max_load_1m:
        raise PFRefused("machine_busy", f"1-minute load {load:.2f} > replay.max_load_1m {max_load_1m}")
    return load


def check_replay(replay: dict[str, Any]) -> None:
    """E06-REQ-14: rerank K in {10, 20, 50, 100}; concurrency a positive integer (in-process client threads)."""
    if replay.get("rerank_k") not in RERANK_K_SET:
        raise PFRefused("config", f"rerank_k {replay.get('rerank_k')} is outside {list(RERANK_K_SET)}")
    n = replay.get("concurrency", 1)
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise PFRefused("config", f"concurrency {n!r} is not a positive integer")


# --- replay ----------------------------------------------------------------------------------------------------

def worker_threads() -> int | None:
    """torch intra-op threads seen by the calling thread (None when torch is not loaded, e.g. stub pipelines)."""
    torch = sys.modules.get("torch")
    return int(torch.get_num_threads()) if torch is not None else None


def replay(pipeline: Any, trace: list[tuple[str, str]], replay_cfg: dict[str, Any], out: Path, *,
           config_sha256: str, hardware: str, validation_ids: set[str],
           clock: Callable[[], float] = time.perf_counter) -> dict[str, Any]:
    """E06-REQ-03/05/06/08: each trace query through `pipeline.search`, one CT-18 row appended per request. The first
    request of the (fresh) pipeline is `cold`; `stage_ms.total` is client-observed.

    Concurrency 1 replays in file order. Concurrency N > 1: the cold and warm-up requests still run one by one (the
    pipeline settles before threads share it), then N client threads share the one pipeline and take the counted
    requests in file order; rows are written in completion order and returned in file order. `warm_wall_s` runs from
    the first counted request's start to the last one's end, so qps = counted requests / that wall."""
    check_trace([q for q, _ in trace], validation_ids)
    check_replay(replay_cfg)
    system = replay_cfg["system"]
    rerank_k = replay_cfg["rerank_k"] if system in RERANK_STAGE else None
    concurrency = int(replay_cfg.get("concurrency", 1))
    first_counted = 1 + int(replay_cfg.get("warmup_requests", 0))
    rows: list[dict[str, Any] | None] = [None] * len(trace)
    threads: dict[int, int | None] = {}  # client thread id -> torch intra-op threads it saw
    lock = threading.Lock()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x") as fh:  # never overwrite a raw trace

        def one(i: int) -> None:
            qid, text = trace[i]
            request = SearchRequest(query=text, system=system, top_k=int(replay_cfg["top_k"]), rerank_k=rerank_k)
            start = clock()
            response = pipeline.search(request)
            total_ms = (clock() - start) * 1000
            row = {"request_id": response.request_id, "query_id": qid, "phase": "cold" if i == 0 else "warm",
                   "concurrency": concurrency if i >= first_counted else 1,
                   "stage_ms": {**response.timings_ms, "total": total_ms},
                   "routed_to_teacher": "rerank_teacher" in response.timings_ms, "degraded": list(response.degraded),
                   "rerank_k": rerank_k, "config_sha256": config_sha256, "hardware": hardware}
            with lock:
                threads.setdefault(threading.get_ident(), worker_threads())
                fh.write(json.dumps(row, sort_keys=True) + "\n")
                fh.flush()
                rows[i] = row

        counted = range(min(first_counted, len(trace)), len(trace))
        for i in range(min(first_counted, len(trace))):
            one(i)
        warm_start = clock()
        if concurrency == 1:
            for i in counted:
                one(i)
        else:
            with ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix="pf-client") as pool:
                list(pool.map(one, counted))  # re-raises the first request error
        warm_wall_s = clock() - warm_start if len(counted) else 0.0
    return {"rows": rows, "warm_wall_s": warm_wall_s, "concurrency": concurrency,
            "torch_threads": sorted({t for t in threads.values() if t is not None})}


# --- metrics ---------------------------------------------------------------------------------------------------

def percentiles(values: list[float]) -> dict[str, float | None]:
    """p50 / p95 / p99 with linear interpolation (NumPy default; epic Assumption)."""
    if not values:
        return {"p50": None, "p95": None, "p99": None}
    p = np.percentile(np.asarray(values, dtype=float), [50, 95, 99])
    return {"p50": round(float(p[0]), 4), "p95": round(float(p[1]), 4), "p99": round(float(p[2]), 4)}


def throughput(n_requests: int, wall_s: float, concurrency: int = 1) -> dict[str, Any]:
    return {"qps": round(n_requests / wall_s, 4) if wall_s > 0 else None, "concurrency": concurrency}


def summarize(rows: list[dict[str, Any]], warmup_requests: int, warm_wall_s: float,
              concurrency: int = 1) -> dict[str, Any]:
    """E06-REQ-07/08/09: warm percentiles after the warm-up, the cold request apart, per-stage percentiles."""
    cold = [r for r in rows if r["phase"] == "cold"]
    warm = [r for r in rows if r["phase"] == "warm"][warmup_requests:]
    present = {s for r in warm for s in r["stage_ms"]}
    total = percentiles([r["stage_ms"]["total"] for r in warm])
    return {"n_requests": len(rows), "n_warm": len(warm), "warmup_requests": warmup_requests,
            "cold_start_ms": round(cold[0]["stage_ms"]["total"], 4) if cold else None,
            "total_ms": total, "p95_ms": total["p95"],
            "mean_ms": round(float(np.mean([r["stage_ms"]["total"] for r in warm])), 4) if warm else None,
            "stage_ms": {s: percentiles([r["stage_ms"][s] for r in warm if s in r["stage_ms"]])
                         for s in STAGES if s in present},
            **throughput(len(warm), warm_wall_s, concurrency),
            "routed_to_teacher_fraction": round(sum(r["routed_to_teacher"] for r in warm) / len(warm), 4)
            if warm else None,
            "degraded_counts": dict(Counter(d for r in warm for d in r["degraded"]))}


def size_mb(paths: list[Path]) -> float:
    """Decimal MB (bytes ÷ 1,000,000) of files and folders on disk."""
    total = 0
    for p in map(Path, paths):
        total += p.stat().st_size if p.is_file() else sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    return round(total / 1e6, 3)


def peak_rss_mb(reset: bool = False) -> float | None:
    """Peak RSS (VmHWM) in MB; `reset` restarts the peak (Linux clear_refs 5), so each variant reads its own."""
    try:
        if reset:
            Path("/proc/self/clear_refs").write_text("5")
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmHWM:"):
                return round(int(line.split()[1]) * 1024 / 1e6, 3)
    except OSError:
        pass
    import resource  # fallback: process-lifetime peak

    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024 / 1e6, 3)


def model_paths(pipeline_cfg: dict[str, Any], loaded: list[str]) -> list[Path]:
    """Folders of the models the pipeline loaded (dense encoder, teacher, student)."""
    paths, dense, rr = [], pipeline_cfg["dense"], pipeline_cfg.get("rerank") or {}
    if "retrieve_dense" in loaded:
        paths.append(Path(dense.get("model_dir") or Path(pipeline_cfg.get("models_dir", "models"))
                          / dense["artifact_id"]))
    paths += [Path(rr[key]) for stage, key in (("rerank_teacher", "teacher_dir"), ("rerank_student", "student_dir"))
              if stage in loaded]
    return paths


def resources(pipeline: Any, models: list[Path]) -> dict[str, Any]:
    """E06-REQ-10: peak RSS, model MB, and size and build time of each loaded index (CT-10 fields)."""
    indexes = {idx.manifest["index_id"]: {"index_type": idx.manifest.get("index_type"),
                                          "embedding_dim": idx.manifest.get("embedding_dim"),
                                          "size_mb": round(idx.manifest.get("size_bytes", 0) / 1e6, 3),
                                          "build_seconds": idx.manifest.get("build_seconds"),
                                          "ann_recall": idx.manifest.get("ann_recall")}
               for idx in (pipeline.bm25, pipeline.dense) if idx is not None}
    return {"peak_rss_mb": peak_rss_mb(), "model_mb": size_mb(models), "model_paths": [str(p) for p in models],
            "indexes": indexes, "index_size_mb": round(sum(i["size_mb"] for i in indexes.values()), 3)}


def quality(spec: dict[str, Any] | None) -> dict[str, Any]:
    """Validation quality read from the evaluation run that measured it: `file` plus a dotted key per metric."""
    if not spec:
        return {**dict.fromkeys(QUALITY), "quality_source": None}
    data = json.loads(Path(spec["file"]).read_text())

    def pick(key: str | None) -> Any:
        value: Any = data
        for part in key.split(".") if key else []:
            value = value[part]
        return value if key else None

    return {**{m: pick(spec.get(m)) for m in QUALITY}, "quality_source": str(spec["file"])}


# --- report ----------------------------------------------------------------------------------------------------

def build_pf_report(header: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """E06-REQ-12: a P-F report names its 8 labels or is not built (the run writes it as `metrics.json`)."""
    missing = [k for k in PF_LABELS if header.get(k) in (None, "", [], {})]
    if missing:
        raise PFRefused("report_labels", f"P-F report lacks label(s): {', '.join(missing)}")
    if header["protocol"] != "P-F":
        raise PFRefused("report_labels", f"protocol {header['protocol']!r} is not P-F")
    ref = [r for r in rows if r.get("reference")]
    for r in rows:  # E06-REQ-38/39: reference p95 / row p95, only on the reference's hardware record
        same = len(ref) == 1 and r.get("hardware") == ref[0].get("hardware") and r.get("p95_ms")
        r["p95_speedup_vs_reference"] = round(ref[0]["p95_ms"] / r["p95_ms"], 3) if same else None
    report = {"schema_version": 1, "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
              "evidence_label": "MEASURED", "limitations": [], **header, "rows": rows}
    report["limitations"] = list(report["limitations"]) + [
        (f"{r['label']}: validation quality not linked yet (set its `quality` source, then run `report`)")
        for r in rows if r.get("ndcg@10") is None]
    return report


def render_table(report: dict[str, Any]) -> str:
    cols = ["label", "system", "rerank_k", "embedding_dim", "ndcg@10", "recall@100", "p50", "p95", "p99",
            "cold_start_ms", "qps", "concurrency", "peak_rss_mb", "model_mb", "index_size_mb", "reference",
            "p95_speedup_vs_reference"]
    title = (f"P-F `{report['experiment']}` on {report['hardware'].get('cpu_model')} · trace "
             f"{report['trace_sha256'][:12]} · seed {report['seed']} · split {report['split_manifest_sha256'][:12]}")
    lines = [title, "", "| " + " | ".join(cols) + " |", "|" + " --- |" * len(cols)]
    for r in report["rows"]:
        vals = {**r, **r["total_ms"]}
        lines.append("| " + " | ".join("" if vals.get(c) is None else str(vals[c]) for c in cols) + " |")
    stages = sorted({s for r in report["rows"] for s in r["stage_ms"]}, key=STAGES.index)
    lines += ["", "Per-stage warm p50 / p95 / p99 (ms):", "", "| label | " + " | ".join(stages) + " |",
              "|" + " --- |" * (len(stages) + 1)]
    for r in report["rows"]:
        cells = [("/".join(str(v) for v in r["stage_ms"][s].values()) if s in r["stage_ms"] else "") for s in stages]
        lines.append(f"| {r['label']} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


# --- experiments -----------------------------------------------------------------------------------------------

def merge(base: dict[str, Any], over: dict[str, Any] | None) -> dict[str, Any]:
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def frozen_sha256(doc: dict[str, Any]) -> str:
    """SHA-256 of a frozen cascade config (E06-REQ-69): canonical JSON of every key but `config_sha256`."""
    return config_sha256({k: v for k, v in doc.items() if k != "config_sha256"})


def frozen_variant(cfg: dict[str, Any], exp: dict[str, Any]) -> dict[str, Any]:
    """E06-REQ-70: the frozen S6 configuration replayed as it is; its SHA-256 is checked and stamps every CT-18 row."""
    doc = load_config(exp["frozen"])
    if frozen_sha256(doc) != doc.get("config_sha256"):
        raise PFRefused("config", f"{exp['frozen']} does not hash to its config_sha256 (edited after the freeze)")
    f = doc["frozen"]
    v = {"pipeline": doc, "replay": merge(cfg["replay"], {"system": f["system"], "rerank_k": f["rerank_k"]}),
         "quality": exp.get("quality") or f.get("quality"), "reference": False, "frozen_sha256": doc["config_sha256"]}
    check_replay(v["replay"])
    return v


def variants(cfg: dict[str, Any], experiment: str) -> dict[str, dict[str, Any]]:
    """{label: {pipeline, replay, quality, reference}}; `rerank_k: [...]` expands to one variant per K (REQ-13);
    `frozen: <file>` is the one frozen configuration, and with `concurrency: [...]` one variant `c<N>` per client
    count. Every variant config is validated before any pipeline is built (REQ-14)."""
    exp = cfg["experiments"][experiment]
    if exp.get("frozen"):
        final = frozen_variant(cfg, exp)
        if not exp.get("concurrency"):
            return {"final": final}
        out = {f"c{n}": {**final, "replay": merge(final["replay"], {"concurrency": n})} for n in exp["concurrency"]}
        for v in out.values():
            check_replay(v["replay"])
        return out
    base_pipeline = merge(load_config(cfg["pipeline_config"]), cfg.get("pipeline"))
    raw = dict(exp.get("variants") or {})
    for k in exp.get("rerank_k") or []:
        spec = exp.get("quality")
        raw[f"k{k}"] = {"replay": {"rerank_k": k},
                        "quality": {m: (v.format(k=k) if isinstance(v, str) else v) for m, v in spec.items()}
                        if spec else None}
    out = {}
    for label, v in raw.items():
        v = v or {}
        out[label] = {"pipeline": merge(base_pipeline, v.get("pipeline")), "replay": merge(cfg["replay"], v.get("replay")),
                      "quality": v.get("quality"), "reference": label == exp.get("reference")}
        check_replay(out[label]["replay"])
    return out


def run_variant(cfg: dict[str, Any], cfg_path: Path, experiment: str, label: str, v: dict[str, Any], *,
                trace_file: Path, trace: list[tuple[str, str]], meta: dict[str, Any], validation_ids: set[str],
                hardware: dict[str, Any], hardware_ref: str, experiments_root: Path, traces_root: Path,
                make_pipeline: Callable[[Path], Any], argv: list[str], clock: Callable[[], float]) -> dict:
    """One replay = one `run_id`: CT-11 in `experiments/<run_id>/`, CT-18 in `<traces_root>/<run_id>/` (REQ-20)."""
    run_cfg = {"pipeline": v["pipeline"], "replay": v["replay"],
               "trace": {"file": str(trace_file), "sha256": meta["sha256"]}}
    ctx = RunContext.start(experiments_root=experiments_root, capability="bench", name=f"pf-{experiment}-{label}",
                           seed=int(cfg["seed"]), config=run_cfg, config_file=str(cfg_path), hardware=hardware,
                           command=argv)
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    resolved = ctx.run_dir / "pipeline.resolved.yaml"  # also the config of this variant's quality run
    resolved.write_text(yaml.safe_dump(v["pipeline"], sort_keys=True))
    if v["replay"].get("num_threads"):
        import torch

        torch.set_num_threads(int(v["replay"]["num_threads"]))
    peak_rss_mb(reset=True)
    t0 = time.monotonic()
    pipeline = make_pipeline(resolved)
    startup_s = round(time.monotonic() - t0, 3)
    trace_dir = Path(traces_root) / ctx.record["run_id"]
    trace_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(trace_file, trace_dir / "queries.jsonl")
    served_sha = v.get("frozen_sha256") or ctx.record["config_sha256"]  # the frozen config's hash on its replay
    out = replay(pipeline, trace, v["replay"], trace_dir / "trace.jsonl", config_sha256=served_sha,
                 hardware=hardware_ref, validation_ids=validation_ids, clock=clock)
    summary = summarize(out["rows"], int(v["replay"].get("warmup_requests", 0)), out["warm_wall_s"],
                        out["concurrency"])
    row = {"label": label, "run_id": ctx.record["run_id"], "raw_trace_path": str(trace_dir / "trace.jsonl"),
           "system": v["replay"]["system"], "rerank_k": out["rows"][0]["rerank_k"] if out["rows"] else None,
           "config_sha256": served_sha, "reference": v["reference"], "hardware": hardware_ref,
           "embedding_dim": (pipeline.dense.manifest.get("embedding_dim") if pipeline.dense is not None else None),
           "startup_s": startup_s, "health": pipeline.health["degraded"], **summary,
           "torch_threads_per_client": out["torch_threads"],
           **resources(pipeline, model_paths(v["pipeline"], pipeline.health["loaded_stages"])),
           **quality(v["quality"])}
    ctx.record.update(split_manifest_sha256=meta["split_manifest_sha256"], per_query_outputs=row["raw_trace_path"],
                      protocol="P-F", trace_sha256=meta["sha256"], hardware_ref=hardware_ref,
                      pipeline_health=pipeline.health, experiment=experiment, variant=label,
                      num_threads=v["replay"].get("num_threads"), load_1m_after=os.getloadavg()[0],
                      frozen_config_sha256=v.get("frozen_sha256"))
    ctx.finish(outcome="success", metrics=row)
    return row


def run_experiment(cfg_path: Path, experiment: str, *, experiments_root: Path = Path("experiments"),
                   make_pipeline: Callable[[Path], Any] = SearchPipeline.from_config,
                   hardware: dict[str, Any] | None = None, env: dict[str, str] | None = None,
                   loadavg: Callable[[], tuple[float, float, float]] = os.getloadavg,
                   argv: list[str] | None = None, clock: Callable[[], float] = time.perf_counter) -> Path:
    """Gate, validate, replay every variant on a fresh pipeline, then write the P-F report run; returns its folder."""
    cfg = load_config(cfg_path)
    argv = argv or [sys.executable, *sys.argv]
    here = hardware or probe()
    hardware_ref = check_serving_machine(Path(cfg["serving_hardware_run"]), here, env)
    load = check_quiet(cfg["replay"].get("max_load_1m"), loadavg)
    vs = variants(cfg, experiment)
    trace_file = Path(cfg["trace"]["file"])
    trace, meta = read_trace(trace_file)
    queries, split_hash = validation_queries(cfg["data_config"])
    if meta["split_manifest_sha256"] != split_hash:
        raise PFRefused("config", f"trace built on split manifest {meta['split_manifest_sha256']}, data has {split_hash}")
    check_trace([q for q, _ in trace], set(queries))
    rows = [run_variant(cfg, Path(cfg_path), experiment, label, v, trace_file=trace_file, trace=trace, meta=meta,
                        validation_ids=set(queries), hardware=here, hardware_ref=hardware_ref,
                        experiments_root=experiments_root, traces_root=Path(cfg.get("traces_dir", "benchmarks/traces")),
                        make_pipeline=make_pipeline, argv=argv, clock=clock) for label, v in vs.items()]
    return write_report(cfg, Path(cfg_path), experiment, rows, here, argv, experiments_root, load_1m=load)


def limitation(levels: list[int]) -> str:
    if levels == [1]:
        return "concurrency 1 only (sequential in-process replay, client-observed = around SearchPipeline.search)"
    return (f"concurrency {levels}: in-process client threads share one SearchPipeline (no HTTP, no network); "
            "cold and warm-up requests run sequentially; client-observed = around SearchPipeline.search")


def write_report(cfg: dict[str, Any], cfg_path: Path, experiment: str, rows: list[dict[str, Any]],
                 hardware: dict[str, Any], argv: list[str], experiments_root: Path, **extra: Any) -> Path:
    """The P-F report run (CT-13 P-F): one row per variant run, header with the 8 labels."""
    meta = json.loads(Path(f"{cfg['trace']['file']}.meta.json").read_text())
    ctx = RunContext.start(experiments_root=experiments_root, capability="bench", name=f"pf-report-{experiment}",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), hardware=hardware,
                           command=argv)
    header = {"protocol": "P-F", "experiment": experiment, "split": "validation",
              "question": f"P-F latency of the `{experiment}` configurations on the serving machine",
              "split_manifest_sha256": meta["split_manifest_sha256"], "command": argv,
              "config_sha256": ctx.record["config_sha256"], "seed": cfg.get("seed"), "hardware": hardware,
              "trace_sha256": meta["sha256"], "trace_path": cfg["trace"]["file"], "n_queries": meta["n_queries"],
              "raw_trace_paths": {r["label"]: r["raw_trace_path"] for r in rows},
              "run_ids": [r["run_id"] for r in rows], "systems": sorted({r["system"] for r in rows}),
              "limitations": [limitation(sorted({r["concurrency"] for r in rows}))], **extra}
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    report = build_pf_report(header, rows)
    (ctx.run_dir / "pf_table.md").write_text(render_table(report))
    ctx.record.update(split_manifest_sha256=meta["split_manifest_sha256"], protocol="P-F", experiment=experiment,
                      per_query_outputs=header["raw_trace_paths"], trace_sha256=meta["sha256"])
    return ctx.finish(outcome="success", metrics=report)


def rebuild_report(cfg_path: Path, experiment: str, run_ids: list[str], *,
                   experiments_root: Path = Path("experiments"), argv: list[str] | None = None) -> Path:
    """Re-join finished variant runs with their (now set) `quality` sources; no request is replayed."""
    cfg = load_config(cfg_path)
    vs = variants(cfg, experiment)
    rows, hardware = [], None
    for run_id in run_ids:
        run = json.loads((Path(experiments_root) / run_id / "run.json").read_text())
        row = json.loads((Path(experiments_root) / run_id / "metrics.json").read_text())
        rows.append({**row, **quality(vs[run["variant"]]["quality"]), "reference": vs[run["variant"]]["reference"]})
        hardware = run["hardware"]
    return write_report(cfg, Path(cfg_path), experiment, rows, hardware or {}, argv or [sys.executable, *sys.argv],
                        experiments_root)
