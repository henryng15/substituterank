"""E07 story 2: the technical report, cards, training instructions and drafted evidence, every number traced.

  uv run python -m substituterank.evaluation.final_report --spec configs/report.yaml [--repo .] [--out .]

Reads only what earlier stories wrote: CT-11 run records, CT-12 per-query files, CT-13 reports (E02 P-A … P-E,
E06 P-F), CT-18 traces, and the CT-01, CT-04, CT-09 and CT-16 manifests the spec names. Every reported number links
to its run record and its raw output (INV-22); any failed check raises `ReportError` before a file is written.
Outputs go to docs/reports, docs/cards and docs/environment only (D-012, AD-18). The build opens no split,
downloads nothing, trains nothing and starts no process; the owner applies the drafted evidence (INV-24).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from pathlib import Path
from typing import Any

from substituterank.common.config import load_config
from substituterank.evaluation.protocols import read_per_query
from substituterank.evaluation.report import (
    REQUIRED_METRICS,
    TEMPLATE_FIELDS,
    ReportError,
    check_template_fields,
    run_record_path,
)

TEST_SPLITS = ("test_official", "test_unseen_product")
FIELD_LABELS = dict(zip(TEMPLATE_FIELDS, [
    "Question", "Systems", "Protocol", "Split manifest hash", "Model and data revisions", "Command and config",
    "Seeds", "Hardware", "Values (units, n)", "Paired 95% CI", "Per-query paths", "Wins and losses", "Decision",
    "Limitations"]))
_NOTE = ("protocol difference: dataset version, locale, test split and protocol may differ from this project's "
         "P-A/P-C runs (US only, own splits); shown for context, never compared (BENCHMARK_PLAN §7)")
REFERENCES = [  # BENCHMARK_PLAN §7
    ("Query–product ranking", "nDCG", "0.83", "Amazon ESCI repository baseline"),
    ("ESCI classification", "Macro F1 / Micro F1", "0.23/0.62", "Amazon ESCI repository baseline"),
    ("Substitute identification", "Macro F1 / Micro F1", "0.44/0.76", "Amazon ESCI repository baseline"),
    ("Task 1 winner (KDD Cup 2022)", "nDCG", "0.9043", "Zhang et al., arXiv:2208.02958; a large-model ensemble"),
]
SPLIT_DEFINITIONS = {  # CT-04
    "train": "official-train queries minus validation",
    "validation": "about 10% of official-train queries, grouped by query, near-duplicates kept together",
    "test_official": "official `split == test`, US; frozen",
    "test_unseen_product": "test queries whose products never appear in a training query's candidates; frozen",
    "challenge": "pointer to the CT-16 freeze manifest; frozen",
}
LABEL_LIMITATIONS = [
    "unjudged is not irrelevant: ESCI judges a candidate list per query, so retrieval recall is a lower bound",
    "no price field: the product table has no price, so price constraints cannot be verified",
]
TECH_LIBS = {"Python": "python", "PyTorch": "torch", "Hugging Face Transformers": "transformers",
             "Sentence Transformers": "sentence-transformers", "FAISS": "faiss-cpu", "ONNX Runtime": "onnxruntime",
             "FastAPI": "fastapi", "MLflow": "mlflow"}
APPROVAL = "Needs the owner's approval"


def _load(path: Path) -> Any:
    return json.loads(Path(path).read_text())


def _fmt(value: float) -> str:
    return f"{int(value):,}" if float(value).is_integer() else f"{value:.4f}"


def _slug(*parts: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", "-".join(parts).lower()).strip("-")


def _txt(value: Any) -> str:
    if isinstance(value, dict):
        return json.dumps(value, sort_keys=True)
    if isinstance(value, list):
        return ", ".join(_txt(v) for v in value)
    return str(value)


def _hw(h: Any) -> str:
    if not isinstance(h, dict):
        return str(h)
    gpu = h.get("gpu")
    gpu = f", GPU {gpu.get('name') if isinstance(gpu, dict) else gpu}" if gpu else ""
    return f"{h.get('cpu_model')}, {h.get('logical_cpus')} logical CPUs, {h.get('ram_gb')} GB RAM{gpu}"


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    return "\n".join(lines + ["| " + " | ".join(r) + " |" for r in rows]) + "\n"


def all_records(experiments: Path) -> list[dict[str, Any]]:
    """Every CT-11 record: `<run>/run.json` and the copies pulled back under a pod job."""
    root = Path(experiments)
    return [_load(p) for p in sorted(root.glob("*/run.json")) + sorted(root.glob("*/pod/experiments/*/run.json"))]


def pareto_svg(rows: list[dict[str, Any]], chosen: str) -> str:
    """nDCG@10 (up) against p95 ms (right), one labelled point per P-F row that has both; the chosen one filled."""
    pts = [(r["total_ms"]["p95"], r["ndcg@10"], r["label"]) for r in rows if r.get("ndcg@10") is not None]
    (x0, x1), (y0, y1) = ((min(v), max(v)) for v in ([p[0] for p in pts], [p[1] for p in pts]))
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="760" height="420" font-family="sans-serif" font-size="11">',
           '<rect width="760" height="420" fill="white"/>', '<path d="M70 20V370H640" fill="none" stroke="black"/>',
           f'<text x="330" y="405">p95 ms ({x0:,.0f} to {x1:,.0f})</text>',
           f'<text transform="translate(20 260) rotate(-90)">nDCG@10 ({y0:.4f} to {y1:.4f})</text>']
    for x, y, label in pts:
        cx, cy = 80 + 540 * (x - x0) / ((x1 - x0) or 1), 360 - 330 * (y - y0) / ((y1 - y0) or 1)
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="{"black" if label == chosen else "white"}" '
                   f'stroke="black"/><text x="{cx + 6:.1f}" y="{cy + 4:.1f}">{label}</text>')
    return "\n".join([*out, "</svg>", ""])


def frozen_openings(experiments: Path) -> dict[str, list[str]]:
    """{test split: run IDs of every recorded opening} from the run records (AD-7)."""
    out: dict[str, list[str]] = {}
    for rec in all_records(experiments):
        for line in rec.get("frozen_openings") or []:
            if line["split"] in TEST_SPLITS:
                out.setdefault(line["split"], []).append(line.get("run_id") or rec["run_id"])
    return out


def rerun_command(argv: list[str], capability: str) -> str:
    """A recorded CT-11 argv as it reruns from the repo root: the recording machine's interpreter and checkout paths
    are dropped, and the `-m __main__` of old records becomes the module that wrote them."""
    head, rest = argv[0], argv[1:]
    if "/src/substituterank/" in head and head.endswith(".py"):
        rest, head = ["-m", "substituterank." + head.split("/src/substituterank/", 1)[1][:-3].replace("/", "."),
                      *rest], "python"
    if rest[:2] == ["-m", "__main__"]:
        module = ("evaluation.run_baselines" if rest[2].startswith("build-") or rest[2] in ("benchmark", "rrf") else
                  "retrieval.train_biencoder" if capability == "retrieval" else None)
        if module is None:
            raise ReportError(f"recorded command names no module: {shlex.join(argv)}")
        rest = ["-m", f"substituterank.{module}", *rest[2:]]
    if Path(head).name.startswith("python"):
        head = "python"
    return "uv run " + shlex.join([head, *rest])


class Build:
    """Reads the sources once, validates them and renders the documents; `build` writes them."""

    def __init__(self, repo: Path, spec: dict[str, Any], out_root: Path):
        self.repo, self.spec = Path(repo), spec
        self.experiments = self.repo / spec.get("experiments", "experiments")
        self.out_dir = Path(out_root) / "docs" / "reports"
        self.numbers: list[dict[str, Any]] = []
        self.plots: dict[str, str] = {}   # generated files, written with the documents
        self._records: dict[str, dict[str, Any]] = {}
        self._lines: dict[Path, list[dict[str, Any]]] = {}
        self.tables = {t: [r for run in spec.get(t) or [] for r in self.reports(run)]
                       for t in ("systems", "ablation", "sensitivity")}

    # --- sources -----------------------------------------------------------------------------------------------

    def path(self, p: str | Path) -> Path:
        return Path(p) if Path(p).is_absolute() else self.repo / p

    def local(self, text: str) -> str:
        """Recorded argv hold this checkout's absolute path; printed commands drop it."""
        return text.replace(f"{self.repo.resolve()}/", "")

    def link(self, p: Path) -> str:
        return os.path.relpath(p, self.out_dir).replace(os.sep, "/")

    def record(self, run_id: str) -> dict[str, Any]:
        if run_id not in self._records:
            path = run_record_path(self.experiments, run_id)
            if not path.is_file():
                raise ReportError(f"run {run_id}: no run record at {path}")
            self._records[run_id] = _load(path)
        return self._records[run_id]

    def reports(self, run_id: str) -> list[dict[str, Any]]:
        """The CT-13 reports in a run's `metrics.json` (one report, or several keyed like `P-B/e`)."""
        data = _load(run_record_path(self.experiments, run_id).parent / "metrics.json")
        found = [(data["protocol"], data)] if "protocol" in data else [
            (k, v) for k, v in data.items() if isinstance(v, dict) and "protocol" in v]
        return [{**rep, "_source": run_id, "_key": key} for key, rep in found]

    def system_run(self, rep: dict[str, Any], system: str) -> str:
        ids = rep.get("run_ids") or []
        if len(ids) == len(rep["systems"]):
            return ids[rep["systems"].index(system)]
        return ids[0] if len(ids) == 1 else rep["_source"]

    def per_query(self, path: Path) -> list[dict[str, Any]]:
        if path not in self._lines:
            self._lines[path] = read_per_query(path)
        return self._lines[path]

    def cite(self, value: float, run_id: str, raw: list[str | Path], *, anchor: str, column: str,
             rep: dict[str, Any]) -> str:
        """`[value](run.json) ([raw](file), …)`; fails naming the number when a linked file is missing (REQ-33)."""
        paths = [run_record_path(self.experiments, run_id), *(self.path(p) for p in raw)]
        number = f"{anchor}/{column}"
        for p in paths:
            if not p.is_file():
                raise ReportError(f"number {number} = {_fmt(value)}: missing {p}")
        self.numbers.append({"id": number, "anchor": anchor, "column": column, "value": value, "run_id": run_id,
                             "raw": [str(p) for p in paths[1:]], "protocol": rep["protocol"], "split": rep["split"]})
        raws = ", ".join(f"[raw]({self.link(p)})" for p in paths[1:])
        return f"[{_fmt(value)}]({self.link(paths[0])}) ({raws})"

    # --- checks ------------------------------------------------------------------------------------------------

    def check_test_numbers(self) -> dict[str, Any] | None:
        """REQ-26 … REQ-28 (INV-3): one opening per test split, and every test number from that run and hash."""
        openings = frozen_openings(self.experiments)
        final, sessions = self.opening_campaign(openings)
        tests = [r for t in self.tables.values() for r in t if r["split"] in TEST_SPLITS]
        if not tests:
            return None
        if final is None:
            raise ReportError("test numbers need one frozen-evaluation opening run; found none")
        runs = [final]
        opening = self.record(final)
        frozen = sorted({ln["config_sha256"] for ln in opening["frozen_openings"]})
        if not opening.get("frozen_evaluation") or len(frozen) != 1:
            raise ReportError(f"run {runs[0]}: not one frozen evaluation under one config hash ({frozen})")
        for rep in tests:
            for run_id in sorted({rep["_source"], *(self.system_run(rep, s) for s in rep["systems"])}):
                got = self.record(run_id)["config_sha256"]
                if got != frozen[0]:
                    raise ReportError(f"test number from run {run_id}: config_sha256 {got} is not the frozen "
                                      f"{frozen[0]}")
                if run_id != runs[0] or rep["split"] not in openings:
                    raise ReportError(f"test number from run {run_id}, not the single opening run {runs[0]} (AD-7)")
        return {"run_id": runs[0], "sessions": sessions, "config_sha256": frozen[0], "splits": sorted(openings),
                "split_manifest_sha256": opening["split_manifest_sha256"]}

    def opening_campaign(self, openings: dict[str, list[str]]) -> tuple[str | None, list[str]]:
        """(run holding the test numbers, its sessions). Several opening runs are one opening only as the planned
        campaign (D-043): `partial` sessions under one config, all merged by the single `success` run that resumed
        them, no (system, protocol) scored twice. Anything else is a second opening."""
        runs = sorted({r for rs in openings.values() for r in rs})
        repeated = any(len(rs) != len(set(rs)) for rs in openings.values())
        if len(runs) <= 1 and not repeated:
            return (runs[0] if runs else None), []
        refused = ReportError(f"test splits opened by {len(runs)} runs, not one opening or one merged campaign "
                              f"(INV-3): {', '.join(runs)}")
        records = {r: self.record(r) for r in runs}
        finals = [r for r, rec in records.items() if rec.get("outcome") == "success" and rec.get("resumed_from")]
        if repeated or len(finals) != 1:
            raise refused
        final = finals[0]
        sessions = [r for r in runs if r != final]
        merged = {Path(p).name for p in records[final]["resumed_from"]}
        hashes = {records[r].get("config_sha256") for r in runs}
        if (not set(sessions) <= merged or len(hashes) != 1
                or any(records[r].get("outcome") != "partial" for r in sessions)):
            raise refused
        seen: dict[tuple[str, str], str] = {}
        for run_id in sessions:
            done = _load(run_record_path(self.experiments, run_id).parent / "metrics.json")["protocols_done"]
            for system, protocols in done.items():
                for protocol in protocols:
                    if (system, protocol) in seen:
                        raise ReportError(f"{system} {protocol} scored twice (INV-3): {seen[system, protocol]} "
                                          f"and {run_id}")
                    seen[system, protocol] = run_id
        return final, sessions

    def comparisons(self) -> list[tuple[dict[str, Any], dict[str, Any], str]]:
        """(report, comparison, ID) for every comparison of every table; REQ-31 and REQ-36 (AD-16) checked."""
        out, seen = [], set()
        for rep in (r for t in self.tables.values() for r in t):
            if (rep["_source"], rep["_key"]) in seen:
                continue
            seen.add((rep["_source"], rep["_key"]))
            for c in rep.get("comparisons") or []:
                cid = c.get("id") or f"{' vs '.join(c.get('systems') or [])} {c.get('protocol')} {c.get('metric')}"
                protocols = sorted({rep["protocol"], c.get("protocol"), *(c.get("protocols") or [])} - {None})
                if len(protocols) > 1:
                    raise ReportError(f"comparison {cid} mixes protocols {' and '.join(protocols)} (AD-16)")
                try:
                    check_template_fields(c)
                except ReportError as exc:
                    raise ReportError(f"comparison {cid}: {exc}") from None
                out.append((rep, c, cid))
        return out

    # --- report sections ---------------------------------------------------------------------------------------

    def final_table(self, title: str, reps: list[dict[str, Any]], opening: dict[str, Any] | None) -> str:
        """REQ-35, REQ-37, REQ-39: one row per system with protocol label, P-E beside official test, seed notes."""
        pe = {s: r for r in reps if r["protocol"] == "P-E" for s in r["systems"]}
        rows, used_pe = [], set()
        for rep in (r for r in reps if r["protocol"] != "P-E"):
            label = rep["_key"].split("/", 1)[1].upper() if "/" in rep["_key"] else ""
            for s in rep["systems"]:
                anchor = _slug("row", s, rep["_key"], rep["split"])
                run, pq = self.system_run(rep, s), (rep.get("per_query_paths") or {}).get(s)
                cells = [f"{m} {self.cite(rep['metrics'][m][s], run, [pq], anchor=anchor, column=m, rep=rep)}"
                         for m in REQUIRED_METRICS[rep["protocol"]]
                         if isinstance((rep["metrics"].get(m) or {}).get(s), (int, float))]
                pe_cell = ""
                if rep["protocol"] == "P-A" and rep["split"] == "test_official" and s in pe:
                    e, used_pe = pe[s], used_pe | {s}
                    pe_cell = self.cite(e["metrics"]["ndcg@10"][s], self.system_run(e, s), [e["per_query_paths"][s]],
                                        anchor=anchor, column="P-E ndcg@10", rep=e)
                n_seeds = ((rep.get("seed_summary") or {}).get(s) or {}).get("n_seeds") or len(rep["seeds"])
                note = f"single-seed limitation: {n_seeds} seed(s), fewer than 3" if n_seeds < 3 else ""
                rows.append([f'<a id="{anchor}"></a>{s}', rep["protocol"] + (f" ({label})" if label else ""),
                             rep["split"], " · ".join(cells), pe_cell, _txt(rep["seeds"]), note])
        if set(pe) - used_pe:
            raise ReportError(f"P-E result(s) {sorted(set(pe) - used_pe)} have no official-test P-A row (REQ-37)")
        hashes = ", ".join(f"`{h}`" for h in sorted({r["split_manifest_sha256"] for r in reps}))
        caption = f"Split manifest {hashes}."
        if opening and any(r["split"] in TEST_SPLITS for r in reps):
            caption = (f"Test rows: frozen opening `{opening['run_id']}` · config_sha256 `{opening['config_sha256']}` "
                       f"· split_manifest_sha256 `{opening['split_manifest_sha256']}`. {caption}")
        header = ["System", "Protocol", "Split", "Metrics", "P-E nDCG@10 (test_unseen_product)", "Seeds", "Notes"]
        return f"### {title}\n\n{caption}\n\n{_table(header, rows)}"

    def comparison_block(self, rep: dict[str, Any], c: dict[str, Any], cid: str) -> str:
        """REQ-30, REQ-38, REQ-42: the 14 §9 fields, the paired CI and the keep or drop decision."""
        ci, (a, b), src, pq = c["paired_ci"], c["systems"], rep["_source"], c["per_query_paths"]
        anchor = _slug("cmp", src, rep["_key"], a, b, c["metric"])

        def cite(v: float, col: str, raw: list[str]) -> str:
            return self.cite(v, src, raw, anchor=anchor, column=col, rep=rep)

        ex = c["error_examples"]
        values = {
            "metrics": f"{a} {cite(ci['mean_a'], 'mean_a', [pq[0]])} · {b} {cite(ci['mean_b'], 'mean_b', [pq[1]])} "
                       f"({c['metric']}, unitless, n = {ci['n_queries']} queries)",
            "paired_ci": f"delta {cite(ci['delta'], 'delta', pq)} · ci95_low {cite(ci['ci95_low'], 'ci95_low', pq)} "
                         f"· ci95_high {cite(ci['ci95_high'], 'ci95_high', pq)} · paired bootstrap over queries "
                         f"(paired {str(ci.get('paired', True)).lower()}) · n_resamples {ci['n_resamples']} "
                         f"· seed {ci.get('seed')}",
            "per_query_paths": ", ".join(f"[{Path(p).name}]({self.link(self.path(p))})" for p in pq),
            "error_examples": (f"wins: {', '.join(w['query_id'] for w in ex.get('wins', [])) or 'none'}; "
                               f"losses: {', '.join(x['query_id'] for x in ex.get('losses', [])) or 'none'}"),
            "decision": c["decision"] + (f" (outcome: {c['outcome']})" if c.get("outcome") else ""),
            "protocol": f"{c['protocol']} ({rep['split']})", "hardware": _hw(c["hardware"]),
        }
        rows = [[FIELD_LABELS[f], values.get(f) or self.local(_txt(c[f])).replace("|", "/")] for f in TEMPLATE_FIELDS]
        return f'### {cid}\n\n<a id="{anchor}"></a>\n\n{_table(["Field", "Value"], rows)}'

    def negatives(self, comps: list[tuple[dict[str, Any], dict[str, Any], str]]) -> str:
        """REQ-42: every flat, negative or inconclusive comparison, and every flat or negative run one cites."""
        lines = [f"- {cid}: outcome {c['outcome']}, decision {c['decision']}" for _, c, cid in comps
                 if c.get("outcome") in ("flat", "negative", "inconclusive")]
        cited: dict[str, list[str]] = {}
        for rep, c, cid in comps:
            for run_id in sorted({rep["_source"], *(self.system_run(rep, s) for s in c["systems"])}):
                cited.setdefault(run_id, []).append(cid)
        for run_id, cids in cited.items():
            outcome = self.record(run_id).get("outcome")
            if outcome in ("flat", "negative"):
                lines.append(f"- run `{run_id}`: outcome {outcome}, cited by {'; '.join(cids)}")
        return "\n".join(lines or ["- none"]) + "\n"

    def error_analysis(self) -> str:
        """REQ-40: query counts and mean per-query nDCG@10 by product category and query source bucket (CT-12)."""
        reps = [r for r in self.tables["systems"] if r["protocol"] == "P-A" and r["split"] == "test_official"]
        if not reps:
            return "No official-test P-A rows yet: error analysis runs on the frozen test outputs only.\n"
        out = []
        for field, title in (("category", "By product category"), ("source_bucket", "By query source bucket")):
            rows = []
            for rep in reps:
                for s in rep["systems"]:
                    pq, run = self.path(rep["per_query_paths"][s]), self.system_run(rep, s)
                    groups: dict[str, list[dict[str, Any]]] = {}
                    for ln in (x for x in self.per_query(pq) if x.get("system_id") == s):
                        groups.setdefault(str(ln.get(field, "(none)")), []).append(ln)
                    for bucket, lns in sorted(groups.items()):
                        anchor = _slug("err", field, bucket, s)
                        vals = [ln.get("metrics", {}).get("ndcg@10") for ln in lns]
                        mean = (self.cite(sum(vals) / len(vals), run, [pq], anchor=anchor, column="ndcg@10", rep=rep)
                                if None not in vals else "not in CT-12")
                        count = self.cite(len(lns), run, [pq], anchor=anchor, column="queries", rep=rep)
                        rows.append([bucket, s, count, mean])
            out.append(f"### {title}\n\n{_table(['Bucket', 'System', 'Queries', 'nDCG@10 (mean)'], rows)}")
        return "\n".join(out)

    def latency(self) -> str:
        """REQ-43 … REQ-46 (OKR-8): Pareto plot and table, warm and cold latency, the budget read."""
        spec = self.spec["latency"]
        rep = {**self.reports(spec["run"])[0]}
        if spec.get("plot"):
            plot = self.path(spec["plot"])
        else:
            plot = self.out_dir / "pf-pareto.svg"
            self.plots["reports/pf-pareto.svg"] = pareto_svg(rep["rows"], spec["chosen"])
        if spec.get("plot") and not plot.is_file():
            raise ReportError(f"Pareto plot {plot} does not exist (REQ-43)")
        for r in rep["rows"]:
            trace = r.get("raw_trace_path")
            if not trace or not self.path(trace).is_file():
                raise ReportError(f"latency number {r['label']} p95: no CT-18 trace at {trace} (REQ-45)")
            if (self.record(r["run_id"]).get("compute") or {}).get("provider") == "runpod":
                raise ReportError(f"latency number {r['label']} p95: run {r['run_id']} ran on a RunPod pod; "
                                  "latency is measured on the serving machine only (AD-22)")
            for idx_id, idx in (r.get("indexes") or {}).items():
                if idx.get("index_type") == "hnsw" and not idx.get("ann_recall"):
                    raise ReportError(f"Pareto point {r['label']}: HNSW index {idx_id} lacks its approximate-index "
                                      "recall (ann_recall) (REQ-46)")
        rows = []
        for r in rep["rows"]:
            anchor, trace = _slug("latency", r["label"]), [r["raw_trace_path"]]
            nd = (self.cite(r["ndcg@10"], r["run_id"], [r["quality_source"]], anchor=anchor, column="ndcg@10", rep=rep)
                  if r.get("ndcg@10") is not None else "not linked")
            hnsw = [i["ann_recall"] for i in (r.get("indexes") or {}).values() if i.get("index_type") == "hnsw"]
            recorded = [run_record_path(self.experiments, r["run_id"]).parent / "metrics.json"]  # CT-10 ann_recall
            recall = " · ".join(f"recall@{x['k']} " + self.cite(x["recall"], r["run_id"], recorded, anchor=anchor,
                                                                column="ann_recall", rep=rep) for x in hnsw) or "exact"
            p95 = self.cite(r["total_ms"]["p95"], r["run_id"], trace, anchor=anchor, column="p95_table", rep=rep)
            rows.append([r["label"], nd, p95, recall, "chosen" if r["label"] == spec["chosen"] else ""])
        chosen = next((r for r in rep["rows"] if r["label"] == spec["chosen"]), None)
        if chosen is None:
            raise ReportError(f"chosen configuration {spec['chosen']!r} is not a Pareto point of {spec['run']}")
        anchor, trace, run, ms = _slug("latency", chosen["label"]), [chosen["raw_trace_path"]], chosen["run_id"], \
            chosen["total_ms"]

        def cite(v: float, col: str) -> str:
            return self.cite(v, run, trace, anchor=anchor, column=col, rep=rep)

        p95, budget = ms["p95"], spec["budget_ms"]
        verdict = "meets" if p95 <= budget else "misses"
        lines = [f"![Pareto front: nDCG@10 versus p95]({self.link(plot)})", "",
                 _table(["Point", "nDCG@10 (validation)", "p95 (ms)", "Approx. recall", "Chosen"], rows),
                 f'<a id="{anchor}"></a>', "", f"Serving hardware: {chosen['hardware']}", "",
                 f"Warm (chosen `{chosen['label']}`, concurrency 1): p50 {cite(ms['p50'], 'p50')} ms · "
                 f"p95 {cite(p95, 'p95')} ms · p99 {cite(ms['p99'], 'p99')} ms", "",
                 f"Cold start (reported separately): {cite(chosen['cold_start_ms'], 'cold_start')} ms", "",
                 f"p95 {_fmt(p95)} ms {'≤' if p95 <= budget else '>'} L {_fmt(budget)} ms: {verdict} "
                 f"(on {chosen['hardware']})", ""]
        if chosen.get("retained_quality") is not None:
            recorded = [run_record_path(self.experiments, run).parent / "metrics.json"]
            lines += ["Retained quality (student ÷ teacher nDCG@10): " + self.cite(
                chosen["retained_quality"], run, recorded, anchor=anchor, column="retained_quality", rep=rep), ""]
        return "\n".join(lines)

    def provenance(self) -> str:
        """REQ-32 (INV-22): each cited run's protocol, split hash, command, config, seed and hardware."""
        rows = []
        for run_id in dict.fromkeys(n["run_id"] for n in self.numbers):
            rec = self.record(run_id)
            protocols = ", ".join(sorted({n["protocol"] for n in self.numbers if n["run_id"] == run_id}))
            rows.append([f"`{run_id}`", protocols, f"`{rec.get('split_manifest_sha256')}`",
                         f"`{self.local(shlex.join(rec['command']))}`", f"`{rec.get('config_file')}` `{rec['config_sha256']}`",
                         str(rec["seed"]), _hw(rec.get("hardware")), str(rec.get("evidence_label"))])
        return _table(["Run", "Protocols", "Split manifest", "Command", "Config", "Seed", "Hardware", "Label"], rows)

    def technical_report(self) -> str:
        opening = self.check_test_numbers()
        comps = self.comparisons()
        titles = {"systems": "System table (B0–B8)", "ablation": "Ablations", "sensitivity": "Sensitivity"}
        tables = "\n".join(self.final_table(titles[t], reps, opening) for t, reps in self.tables.items() if reps)
        refs = _table(["Task", "Metric", "Value", "Source", "Label"],
                      [[t, m, v, src, f"published reference; {_NOTE}"] for t, m, v, src in REFERENCES])
        parts = ["# SubstituteRank technical report", "",
                 "Every number links to its CT-11 run record and its raw output (CT-12 per-query file, CT-18 "
                 "trace, or the run's recorded metrics). Built by `substituterank.evaluation.final_report`.", ""]
        if opening:
            parts += ["## Frozen test opening", "",
                      f"Run `{opening['run_id']}` opened {', '.join(opening['splits'])} once each (INV-3) · "
                      f"config_sha256 `{opening['config_sha256']}` · split_manifest_sha256 "
                      f"`{opening['split_manifest_sha256']}`.", ""]
            if opening["sessions"]:
                parts += ["The opening ran as one planned campaign (D-043). This run merged, and evaluated nothing "
                          "twice from, these sessions: " + ", ".join(f"`{r}`" for r in opening["sessions"]) + ".", ""]
        parts += ["## Final tables", "", tables,
                  "## Comparisons", "", "\n".join(self.comparison_block(r, c, cid) for r, c, cid in comps),
                  "## Negative and flat results", "", self.negatives(comps),
                  "## Error analysis", "", self.error_analysis(),
                  "## Published reference points", "", refs]
        if self.spec.get("latency"):
            parts += ["## Latency and Pareto front (P-F)", "", self.latency()]
        if self.spec.get("limitations"):
            parts += ["## Known limitations and unmet goals", "",
                      *(f"- {x}" for x in self.spec["limitations"]), ""]
        parts += ["## Runs cited", "", self.provenance(), f"Linked numbers: {len(self.numbers)} of {len(self.numbers)}"]
        return "\n".join(parts) + "\n"

    # --- cards, instructions, evidence --------------------------------------------------------------------------

    def model_card(self, models: list[dict[str, Any]]) -> str:
        """REQ-47: per served model, its CT-09 revision, run, split hash, evaluated protocols and limitations."""
        reps = [r for t in self.tables.values() for r in t]
        out = ["# Model card", ""]
        for m in models:
            used = [r for r in reps if m["artifact_id"] in (r.get("model_artifact_ids") or [])]
            protocols = ", ".join(sorted({r["protocol"] for r in used})) or "none in this report"
            base = m["base_checkpoint"]
            limits = dict.fromkeys(["trained and evaluated on US ESCI only (D-004)",
                                    "does not enforce query constraints (negation, sizes, materials)",
                                    *(x for r in used for x in r.get("limitations") or [])])
            out += [f"## {m['artifact_id']}", "", f"- Role: {m['role']}",
                    f"- Base checkpoint: {base['model_id']} @ `{base['revision']}`" if isinstance(base, dict)
                    else f"- Base checkpoint: {base} @ `{m.get('base_checkpoint_revision')}`",
                    f"- Run ID: `{m['run_id']}`", f"- Split manifest: `{m['split_manifest_sha256']}`",
                    f"- Evaluated protocols: {protocols}",
                    "", "### Limitations", "", *(f"- {x}" for x in limits), ""]
        return "\n".join(out)

    def data_card(self) -> str:
        """REQ-48: ESCI source, license, file hashes, US counts, split definitions, freeze hash, label limits."""
        raw, splits = _load(self.path(self.spec["raw_manifest"])), _load(self.path(self.spec["split_manifest"]))
        rows = [[name, SPLIT_DEFINITIONS.get(name, ""), str(e.get("n_queries", "")), str(e.get("n_pairs", "")),
                 "/".join(str(e.get("label_distribution", {}).get(k, "")) for k in "ESCI") if "n_queries" in e else "",
                 str(e.get("frozen", False)).lower()] for name, e in splits["splits"].items()]
        out = ["# Data card: Amazon ESCI (US)", "",
               f"- Source: {raw['source_url']} at revision `{raw['source_revision']}`",
               f"- License: {raw['license']}", f"- Split manifest: `{splits['split_manifest_sha256']}`", "",
               "## Files (CT-01)", "",
               _table(["File", "SHA-256", "Rows"], [[f["name"], f"`{f['sha256']}`", str(f.get("rows"))]
                                                   for f in raw["files"]]),
               "## US counts and splits (CT-04)", "",
               _table(["Split", "Definition", "Queries", "Pairs", "E/S/C/I", "Frozen"], rows)]
        if self.spec.get("challenge_freeze"):
            f = _load(self.path(self.spec["challenge_freeze"]))
            out += ["## Challenge set (CT-16)", "", f"- Version {f['version']}, {f['n_items']} items, "
                    f"freeze sha256 `{f['sha256']}`, guidelines sha256 `{f.get('guidelines_sha256')}`", ""]
        return "\n".join(out + ["## Label limitations", "", *(f"- {x}" for x in LABEL_LIMITATIONS), ""])

    def training_instructions(self, models: list[dict[str, Any]]) -> str:
        """REQ-52 … REQ-54: per trained artifact, its exact CT-11 argv and provenance; gated steps marked."""
        out = ["# Reproducible training instructions", "",
               "Pod runs read the RunPod credential only from `RUNPOD_API_KEY` in this repo's git-ignored `.env` "
               "(D-011, D-022); never write its value into a command, document or record.", "",
               "Every download, training run and pod rental below needs the owner's approval (INV-24). The raw "
               "ESCI data must already be downloaded with the owner's approval (CT-01).", "",
               "Commands are the recorded ones with the recording machine's interpreter and checkout paths removed; "
               "each run record holds the argv as it ran. Run them from the repository root.", ""]
        for m in models:
            path = run_record_path(self.experiments, m["run_id"])
            rec = self.record(m["run_id"])
            out += [f"## {m['artifact_id']} ({m['role']})", "",
                    f"- Run record: `{path.relative_to(self.repo).as_posix()}`",
                    f"- Config: `{rec.get('config_file')}` (config_sha256 `{rec['config_sha256']}`)",
                    f"- Seed: {rec['seed']}", f"- Split manifest: `{rec.get('split_manifest_sha256')}`",
                    f"- Hardware: {_hw(rec.get('hardware'))}", "", APPROVAL, "",
                    "```bash", rerun_command(rec["command"], rec.get("capability", "")), "```", ""]
            if path.parent.parent.name == "experiments" and path.parent.parent.parent.name == "pod":
                job = self.record(path.parents[3].name)
                gpu = (job.get("compute") or {}).get("gpu_type")
                out += [f"Trained on a RunPod pod ({gpu}) rented by pod job `{job['run_id']}`:", "", APPROVAL, "",
                        "```bash", rerun_command(job["command"], "compute"), "```", ""]
        return "\n".join(out)

    def evidence_rows(self) -> dict[str, Any]:
        """REQ-55: one drafted register row per number whose run is MEASURED (BUILD_PLAN.md §5 fields)."""
        revision = _load(self.path(self.spec["raw_manifest"])).get("source_revision") \
            if self.spec.get("raw_manifest") else None
        rows = []
        for n in self.numbers:
            rec = self.record(n["run_id"])
            if rec.get("evidence_label") != "MEASURED":
                continue
            rows.append({"number": n["id"], "value": n["value"], "protocol": n["protocol"], "split": n["split"],
                         "run_id": n["run_id"], "command": rec["command"],
                         "config": f"{rec.get('config_file')} ({rec['config_sha256']})", "seed": rec["seed"],
                         "dataset_revision": revision, "split_manifest_sha256": rec.get("split_manifest_sha256"),
                         "hardware": rec.get("hardware"), "raw_log_path": n["raw"][0], "date": rec.get("ended_at"),
                         "report_row": f"technical-report.md#{n['anchor']}", "current_label": rec["evidence_label"],
                         "status": "proposed: awaiting owner approval"})
        return {"rows": rows}


def update_claims(text: str, measured: dict[str, list[tuple[str, str]]]) -> str:
    """REQ-56 … REQ-58: a claim whose every `[X]` has a measured number becomes MEASURED, each number linked to its
    report row; any other claim stays TARGET_ONLY with its placeholders. VERIFIED is never set here:
    only the owner sets it, by hand, after passing the CLAIMS.md checklist."""
    out = []
    for line in text.splitlines():
        m = re.match(r"\| (SR-T\d+) \|", line)
        nums = measured.get(m.group(1)) if m else None
        if nums and line.count("[X]") == len(nums):
            for value, link in nums:
                line = line.replace("[X]", f"[{value}]({link})", 1)
            line = line.replace(f"| {m.group(1)} |", f"| {m.group(1)} · MEASURED |", 1)
        out.append(line)
    return "\n".join(out) + "\n"


def check_technologies(text: str, records: list[dict[str, Any]]) -> None:
    """REQ-59: each technology in the entry heading appears in some CT-11 `library_versions`."""
    heading = re.search(r"^\*\*SubstituteRank:.*\|\s*([^|*]+)\*\*\s*$", text, re.MULTILINE)
    listed = [t.strip() for t in heading.group(1).split(",")] if heading else []
    used = {lib for r in records for lib, v in (r.get("library_versions") or {}).items() if v}
    missing = [t for t in listed if TECH_LIBS.get(t) not in used]
    if missing:
        raise ReportError(f"technology listed without a run record using it: {', '.join(missing)} (E07-REQ-59)")


def build(repo: Path, spec_path: Path, *, out_root: Path | None = None) -> dict[str, Any]:
    """Validate and render everything, then write it under `<out_root>/docs/` (default: the repo)."""
    repo = Path(repo)
    out_root = Path(out_root or repo)
    spec = load_config(spec_path)
    b = Build(repo, spec, out_root)
    docs = {"reports/technical-report.md": b.technical_report()}
    docs.update(b.plots)
    models = [_load(b.path(p)) for p in spec.get("models") or []]
    if models:
        docs["reports/training-instructions.md"] = b.training_instructions(models)
        docs["cards/model-card.md"] = b.model_card(models)
    if spec.get("raw_manifest") and spec.get("split_manifest"):
        docs["cards/data-card.md"] = b.data_card()
    docs["reports/evidence-rows.draft.json"] = json.dumps(b.evidence_rows(), indent=2, sort_keys=True) + "\n"
    if spec.get("claims"):
        by_id = {n["id"]: n for n in b.numbers}
        missing = [i for ids in spec["claims"].values() for i in ids if i not in by_id]
        if missing:
            raise ReportError(f"claim number(s) not in the report: {', '.join(missing)}")
        measured = {c: [(_fmt(by_id[i]["value"]), f"technical-report.md#{by_id[i]['anchor']}") for i in ids]
                    for c, ids in spec["claims"].items()}
        draft = update_claims(b.path(spec["claims_check"]).read_text(), measured)
        check_technologies(draft, all_records(b.experiments))
        docs["reports/claims-check.draft.md"] = draft
    env = {r: {"library_versions": b.record(r).get("library_versions"), "hardware": b.record(r).get("hardware")}
           for r in dict.fromkeys(n["run_id"] for n in b.numbers)}
    docs["environment/report-environment.json"] = json.dumps(env, indent=2, sort_keys=True) + "\n"
    outputs = []
    for rel, content in docs.items():
        path = out_root / "docs" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        outputs.append(path)
    return {"numbers": b.numbers, "outputs": outputs, "linked": len(b.numbers)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--repo", default=Path("."), type=Path)
    parser.add_argument("--out", default=None, type=Path, help="write docs/ here instead of the repo")
    args = parser.parse_args(argv)
    try:
        result = build(args.repo, args.spec, out_root=args.out)
    except (ReportError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"Linked numbers: {len(result['numbers'])} of {result['linked']}")
    for path in result["outputs"]:
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
