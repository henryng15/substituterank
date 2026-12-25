"""E02 story 4: CT-13 reports of the frozen opening and the final tables built from files (E02-REQ-108 … REQ-121).

`system_reports` turns the opening's CT-12 lines into one CT-13 report per protocol (P-A, P-B, P-C, P-D, P-E, and
B-A0's own P-A report with `comparable_to`), every non-baseline row with paired 95% CIs against B0 and B1 and against
its ladder predecessor. `tables` reads only the opening's files and the validation runs the config names, never a
split: the B0–B8 table with P-E beside the official rows, P-C beside Amazon's references, B-A0 beside 0.83, the
Suitable table, the ablation and sensitivity tables (missing rows name their epic), calibration on test and the
error analysis by query source. Every number must link to its CT-11 run record and raw file (INV-22), else the build
fails naming it; the evidence rows are proposed for the owner and no run record's label is touched (INV-24).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.evaluation.calibration import calibration
from substituterank.evaluation.classification import ESCI, classification_metrics, task3_metrics
from substituterank.evaluation.final_report import Build, _slug, _table
from substituterank.evaluation.protocols import read_per_query
from substituterank.evaluation.ranking import MISSING_STATES
from substituterank.evaluation.report import ReportError, build_comparison, build_report, run_record_path

BASELINES = ("B0", "B1")
LADDER = [f"B{i}" for i in range(9)]
BA0 = "B-A0"
COMPARED = {"P-A": ["ndcg@10"], "P-B": ["ndcg@10", "recall@100"], "P-E": ["ndcg@10"]}
SPLIT = {"P-A": "test_official", "P-B": "test_official", "P-C": "test_official", "P-E": "test_unseen_product",
         "P-D": "challenge"}
TEST_SPLITS = ("test_official", "test_unseen_product")
COMPARABLE_083, AMAZON_083 = "amazon-task1-baseline-0.83", 0.83
NOT_COMPARABLE = "Amazon reference, not comparable split"
PC_COLUMNS = ["macro_f1", "micro_f1", "task3_macro_f1", "task3_micro_f1"]
PC_REFERENCES = [{"row": "Amazon ESCI baseline, Task 2", "macro_f1": 0.23, "micro_f1": 0.62, "note": NOT_COMPARABLE},
                 {"row": "Amazon ESCI baseline, Task 3", "task3_macro_f1": 0.44, "task3_micro_f1": 0.76,
                  "note": NOT_COMPARABLE}]
SUITABLE = ["suitable@10", "substitute_precision@10", "substitute_recall@10"]
DECISION = "report only: test numbers choose nothing (INV-2)"
E02, E03, E04 = ("epic-evaluation-harness-and-baselines", "epic-neural-retrieval-hard-negatives",
                 "epic-multi-task-neural-reranking")
E05, E06 = "epic-constraint-intelligence-and-challenge-set", "epic-efficient-inference"
# BENCHMARK_PLAN §6: one change at a time; the owning epic is named when a row has no run (REQ-117).
ABLATION = [("B0→B1", E02), ("B1→B2", E03), ("B2→B3", E03), ("B3→B4", E04), ("B4→B5", E04), ("B5→B6", E05),
            ("B6→B7", E06), ("B7→B8", E06), ("A/B/C", E03), ("single vs multi-task", E04),
            ("title-only vs full text", E04)]
SENSITIVITY = [("lambda1", "λ₁", E04), ("lambda2", "λ₂", E04), ("alpha", "α", E06), ("T", "T", E06),
               ("cascade_threshold", "cascade threshold", E06), ("rrf_k", "RRF k", E03), ("rerank_k", "rerank K", E04)]


# --- CT-13 reports of the opening (REQ-108, REQ-111) ----------------------------------------------------------

def _mean(lines: list[dict[str, Any]], name: str) -> float | None:
    vals = [ln["metrics"][name] for ln in lines if ln["metrics"].get(name) is not None]
    return sum(vals) / len(vals) if vals else None


def _pairs(systems: list[str]) -> list[tuple[str, str]]:
    """(a, b) with delta a - b: B1 against B0, every other system against both, each B system against its
    predecessor."""
    out = [("B1", "B0")] if set(BASELINES) <= set(systems) else []
    out += [(s, b) for s in systems if s not in BASELINES for b in BASELINES if b in systems]
    for s in systems:
        if s in LADDER[2:] and LADDER[LADDER.index(s) - 1] in systems and (s, LADDER[LADDER.index(s) - 1]) not in out:
            out.append((s, LADDER[LADDER.index(s) - 1]))
    return out


def _header(protocol: str, systems: list[str], files: dict[str, dict[str, Any]], context: dict[str, Any],
            n_queries: int, **extra: Any) -> dict[str, Any]:
    frozen = context["systems"]
    return {"protocol": protocol, "question": f"How do the frozen systems compare on {SPLIT[protocol]} {protocol}?",
            "systems": systems, "split": SPLIT[protocol], "split_manifest_sha256": context["split_manifest_sha256"],
            "run_ids": [context["run_id"]], "seeds": context["seeds"], "hardware": context["hardware"],
            "n_queries": n_queries, "evidence_label": "MEASURED",
            "model_artifact_ids": sorted({i for s in systems for i in frozen[s]["model_artifact_ids"]}),
            "index_ids": sorted({i for s in systems for i in frozen[s]["index_ids"]}),
            "per_query_paths": {s: files[s]["path"] for s in systems},
            "limitations": ["single frozen opening (INV-3): one run per system, no seed variance on test"], **extra}


def ranking_report(protocol: str, files: dict[str, dict[str, Any]], context: dict[str, Any],
                   eval_cfg: dict[str, Any], systems: list[str], **extra: Any) -> dict[str, Any]:
    lines = {s: files[s]["lines"] for s in systems}
    names = list(dict.fromkeys(n for s in systems for ln in lines[s] for n in ln["metrics"]))
    metrics: dict[str, Any] = {n: {s: _mean(lines[s], n) for s in systems} for n in names}
    metrics["relevant_labels"] = list(eval_cfg["relevant_labels"])
    comparisons = []
    for a, b in _pairs(systems):
        row = {s: {"protocol": protocol, "system_id": s, "run_ids": [context["run_id"]],
                   "per_query_path": files[s]["path"]} for s in (a, b)}
        for metric in COMPARED[protocol]:
            va = {ln["query_id"]: ln["metrics"][metric] for ln in lines[a]}
            vb = {ln["query_id"]: ln["metrics"][metric] for ln in lines[b]}
            qids = [q for q in va if va[q] is not None and vb.get(q) is not None]
            if not qids:
                continue
            fields = {"question": f"Does {a} beat {b} on {SPLIT[protocol]} {protocol} {metric}?",
                      "revisions": {s: {k: context["systems"][s][k] for k in ("config_sha256", "model_artifact_ids",
                                                                              "index_ids")} for s in (a, b)},
                      "command_and_config": context["command_and_config"], "seeds": context["seeds"],
                      "hardware": context["hardware"], "split_manifest_sha256": context["split_manifest_sha256"],
                      "metrics": {metric: {a: metrics[metric][a], b: metrics[metric][b]}}, "decision": DECISION,
                      "limitations": ["paired over queries both systems scored"]}
            c = build_comparison(row[a], row[b], {q: va[q] for q in qids}, {q: vb[q] for q in qids}, fields,
                                 experiments_root=None, metric=metric, n_resamples=int(eval_cfg["n_resamples"]),
                                 seed=int(eval_cfg["bootstrap_seed"]), n_examples=int(eval_cfg["n_examples"]))
            ci = c["paired_ci"]
            c.update(system_a=a, system_b=b, delta=ci["delta"], ci95_low=ci["ci95_low"], ci95_high=ci["ci95_high"],
                     outcome="improved" if ci["ci95_low"] > 0 else "negative" if ci["ci95_high"] < 0 else "flat")
            comparisons.append(c)
    header = _header(protocol, systems, files, context, len(lines[systems[0]]), **extra)
    return build_report(header, metrics, comparisons=comparisons)


def pc_metrics(lines: list[dict[str, Any]]) -> dict[str, Any]:
    gold = [it["esci_label"] for ln in lines for it in ln["ranked"]]
    pred = [it["predicted"] for ln in lines for it in ln["ranked"]]
    m, t3 = classification_metrics(gold, pred), task3_metrics(gold, pred)
    return {**m, "task3_macro_f1": t3["macro_f1"], "task3_micro_f1": t3["micro_f1"]}


def system_reports(files: dict[str, dict[str, dict[str, Any]]], pd_metrics: dict[str, dict[str, Any]],
                   context: dict[str, Any], eval_cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """{report key: CT-13 report}; `files` is {protocol: {system: {"path", "lines"}}} of one opening."""
    reports: dict[str, dict[str, Any]] = {}
    for protocol in ("P-A", "P-B", "P-E"):
        systems = [s for s in files.get(protocol, {}) if not (protocol == "P-A" and s == BA0)]  # B-A0: own P-A
        if systems:
            reports[protocol] = ranking_report(protocol, files[protocol], context, eval_cfg, systems)
    if BA0 in files.get("P-A", {}):
        reports[f"P-A/{BA0}"] = ranking_report("P-A", files["P-A"], context, eval_cfg, [BA0],
                                               comparable_to=COMPARABLE_083)
    if files.get("P-C"):
        systems = list(files["P-C"])
        per = {s: pc_metrics(files["P-C"][s]["lines"]) for s in systems}
        names = [n for n in per[systems[0]] if n != "labels"]
        header = _header("P-C", systems, files["P-C"], context, context["n_queries"]["test_official"],
                         n_pairs={s: per[s]["n_pairs"] for s in systems})
        header["limitations"] = [*header["limitations"], f"Amazon Task 2 0.23 / 0.62 and Task 3 0.44 / 0.76 are "
                                                          f"{NOT_COMPARABLE} (BENCHMARK_PLAN §7)"]
        reports["P-C"] = build_report(header, {n: {s: per[s][n] for s in systems} for n in names})
    if pd_metrics:
        systems = list(pd_metrics)
        names = list(pd_metrics[systems[0]])
        header = _header("P-D", systems, files["P-D"], context, context["pd_n_items"], **context["pd_header"])
        reports["P-D"] = build_report(header, {n: {s: pd_metrics[s][n] for s in systems} for n in names})
    return reports


# --- the final tables (REQ-109 … REQ-121) -------------------------------------------------------------------

def _validation_run(b: Build, run_id: str, what: str) -> dict[str, Any]:
    """INV-2: a sensitivity or temperature source must be a validation run that opened no test split."""
    rec = b.record(run_id)
    read = set(rec.get("splits_read") or [])
    opened = {ln["split"] for ln in rec.get("frozen_openings") or []}
    if read & set(TEST_SPLITS) or opened or rec.get("frozen_evaluation") or "validation" not in read:
        raise ReportError(f"{what}: run {run_id} read {sorted(read | opened)}; it must come from a validation run "
                          "only (INV-2)")
    return rec


class Tables:
    """The final tables of one opening; every number goes through `cite` (INV-22)."""

    def __init__(self, cfg: dict[str, Any], opening: Path, experiments: Path, out_dir: Path):
        self.cfg, self.opening = cfg, Path(opening)
        self.b = Build(Path("."), {"experiments": str(experiments)}, out_dir)
        self.b.out_dir = Path(out_dir)
        self._anchors: set[str] = set()
        self.run_id = self.opening.name
        rec = self.b.record(self.run_id)
        if not rec.get("frozen_evaluation"):
            raise ReportError(f"{opening} is not a frozen opening run")
        self.freeze = json.loads(Path(rec["freeze_record"]).read_text())
        self.reports = {r["_key"]: r for r in self.b.reports(self.run_id)}

    def cite(self, value: float, rep: dict[str, Any], anchor: str, column: str, raw: list[Any],
             run_id: str | None = None) -> str:
        text = self.b.cite(value, run_id or self.run_id, raw, anchor=anchor, column=column, rep=rep)
        if anchor not in self._anchors:
            self._anchors.add(anchor)
            text = f'<a id="{anchor}"></a>{text}'
        return text

    def lines(self, protocol: str, sid: str) -> list[dict[str, Any]]:
        rep = self.reports[f"P-A/{BA0}" if sid == BA0 else protocol]
        return self.b.per_query(self.b.path(rep["per_query_paths"][sid]))

    def system_table(self) -> tuple[list[dict[str, Any]], list[list[str]]]:
        """REQ-108, REQ-109: per system its P-A and P-B official rows, then its P-E row (test_unseen_product)."""
        rows, md = [], []
        for sid in [*self.reports["P-A"]["systems"], *([BA0] if f"P-A/{BA0}" in self.reports else [])]:
            for protocol in ("P-A", "P-B", "P-E"):
                rep = self.reports.get(f"P-A/{BA0}" if (sid, protocol) == (BA0, "P-A") else protocol)
                if rep is None or sid not in rep["systems"]:
                    continue
                anchor, pq = _slug("final", sid, protocol, rep["split"]), rep["per_query_paths"][sid]
                cell = self.cite(rep["metrics"]["ndcg@10"][sid], rep, anchor, "ndcg@10", [pq])
                ci, ci_md = {}, []
                for c in rep["comparisons"]:
                    if c["system_a"] == sid and c["metric"] == "ndcg@10":
                        ci[c["system_b"]] = {k: c[k] for k in ("delta", "ci95_low", "ci95_high", "outcome")}
                        delta = self.cite(c["delta"], rep, anchor, f"delta vs {c['system_b']}", c["per_query_paths"])
                        ci_md.append(f"vs {c['system_b']}: {delta} [{c['ci95_low']:.4f}, {c['ci95_high']:.4f}]")
                rows.append({"system_id": sid, "protocol": protocol, "split": rep["split"],
                             "ndcg@10": rep["metrics"]["ndcg@10"][sid], "ci95": ci, "per_query_path": pq})
                md.append([sid, protocol, rep["split"], cell, " · ".join(ci_md) or "baseline"])
        return rows, md

    def pc_table(self) -> tuple[list[dict[str, Any]], list[list[str]]]:
        """REQ-110: Macro / Micro F1 and Task 3 beside Amazon's references, marked not comparable."""
        rep = self.reports.get("P-C")
        rows, md = [], []
        for sid in (rep or {}).get("systems", []):
            anchor, pq = _slug("final", sid, "P-C", rep["split"]), rep["per_query_paths"][sid]
            rows.append({"row": sid, **{c: rep["metrics"][c][sid] for c in PC_COLUMNS}})
            md.append([sid, *(self.cite(rep["metrics"][c][sid], rep, anchor, c, [pq]) for c in PC_COLUMNS), ""])
        for ref in PC_REFERENCES:
            rows.append(dict(ref))
            md.append([ref["row"], *(str(ref.get(c, "")) for c in PC_COLUMNS), ref["note"]])
        return rows, md

    def ba0(self) -> dict[str, Any]:
        """REQ-111, REQ-112: B-A0's official-test nDCG beside 0.83 and the tolerance, or DEFERRED with its reason."""
        frozen = next((s for s in self.freeze["systems"] if s["system_id"] == BA0), None)
        if frozen is None:
            return {"system_id": BA0, "status": "missing", "owner": E02, "text": f"missing — {E02}"}
        if frozen.get("evidence_label") == "DEFERRED":
            return {"system_id": BA0, "evidence_label": "DEFERRED", "reason": frozen["deferred"].get("reason"),
                    "ndcg@10": None, "text": f"DEFERRED: {frozen['deferred'].get('reason')}"}
        rep = self.reports[f"P-A/{BA0}"]
        value = rep["metrics"]["ndcg@10"][BA0]
        tol = self.cfg.get("b_a0_tolerance")
        delta = value - AMAZON_083
        cell = self.cite(value, rep, _slug("final", BA0, "P-A", rep["split"]), "ndcg@10", [rep["per_query_paths"][BA0]])
        tol_text = "pending OQ-4" if tol is None else f"{float(tol):.4f}"
        return {"system_id": BA0, "ndcg@10": value, "comparable_to": rep["comparable_to"], "reference": AMAZON_083,
                "delta": delta, "tolerance": tol_text, "within_tolerance": None if tol is None else abs(delta) <= tol,
                "text": f"{cell} vs {AMAZON_083} (`{rep['comparable_to']}`): delta {delta:+.4f}, tolerance {tol_text}"}

    def suitable_table(self) -> tuple[list[dict[str, Any]], list[list[str]]]:
        """REQ-113 (OKR-7): Suitable@10, Substitute P@10, R@10 from P-B; null without constraint states."""
        rep, rows, md = self.reports["P-B"], [], []
        for sid in rep["systems"]:
            anchor, pq = _slug("final", sid, "suitable", rep["split"]), rep["per_query_paths"][sid]
            row = {"system_id": sid, **{m: rep["metrics"][m][sid] for m in SUITABLE}}
            if row["suitable@10"] is None:
                row["null_reason"] = MISSING_STATES
            rows.append(row)
            md.append([sid, *(self.cite(row[m], rep, anchor, m, [pq]) if row[m] is not None else
                              f"null ({MISSING_STATES})" for m in SUITABLE)])
        return rows, md

    def ablation(self) -> tuple[list[dict[str, Any]], list[list[str]]]:
        """REQ-114, REQ-115, REQ-117: each step cites its CT-13 report, run ID and split; no run: missing."""
        spec, rows, md = self.cfg.get("ablation") or {}, [], []
        for step, owner in ABLATION:
            s = spec.get(step)
            if not s:
                rows.append({"step": step, "status": "missing", "owner": owner, "text": f"missing — {owner}"})
                md.append([step, f"missing — {owner}", "", "", ""])
                continue
            run_id = self.run_id if s["run"] == "opening" else s["run"]
            key, metric, (a, b) = s.get("key", "P-A"), s.get("metric", "ndcg@10"), s["systems"]
            rep = next((r for r in self.b.reports(run_id) if r["_key"] == key), None)
            c = next((c for c in (rep or {}).get("comparisons") or [] if c["systems"] == [a, b]
                      and c["metric"] == metric), None)
            if c is None:
                raise ReportError(f"ablation {step}: run {run_id} report {key} has no {a} vs {b} {metric} comparison")
            report = f"{(run_record_path(self.b.experiments, run_id).parent / 'metrics.json').as_posix()}#{key}"
            delta = self.cite(c["paired_ci"]["delta"], rep, _slug("ablation", step), "delta", c["per_query_paths"],
                              run_id=run_id)
            rows.append({"step": step, "systems": [a, b], "metric": metric, "delta": c["paired_ci"]["delta"],
                         "ci95": [c["paired_ci"]["ci95_low"], c["paired_ci"]["ci95_high"]], "report": report,
                         "run_id": run_id, "split": rep["split"]})
            md.append([step, f"{a} − {b} {metric} {delta}", rep["split"], f"`{run_id}`", f"`{report}`"])
        return rows, md

    def sensitivity(self) -> tuple[list[dict[str, Any]], list[list[str]]]:
        """REQ-116, REQ-117 (INV-2): one row per parameter from a validation run; a test-sourced run fails."""
        spec, rows, md = self.cfg.get("sensitivity") or {}, [], []
        for key, label, owner in SENSITIVITY:
            run_id = spec.get(key)
            if not run_id:
                rows.append({"parameter": label, "status": "missing", "owner": owner, "text": f"missing — {owner}"})
                md.append([label, f"missing — {owner}", "", ""])
                continue
            rec = _validation_run(self.b, run_id, f"sensitivity {label}")
            raw = [run_record_path(self.b.experiments, run_id).parent / "metrics.json"]
            values = {k: v for k, v in (rec.get("validation_metrics") or {}).items() if isinstance(v, (int, float))}
            rep = {"protocol": "validation", "split": "validation"}
            cells = [f"{k} {self.cite(v, rep, _slug('sensitivity', key), k, raw, run_id=run_id)}"
                     for k, v in values.items()]
            rows.append({"parameter": label, "run_id": run_id, "split": "validation", "values": values,
                         "chosen": rec.get("selected_checkpoint"), "selection_reason": rec.get("selection_reason")})
            md.append([label, " · ".join(cells), f"{rec.get('selected_checkpoint')}", f"`{run_id}` (validation)"])
        return rows, md

    def calibration_table(self) -> list[dict[str, Any]]:
        """REQ-118: ECE and reliability bins of the frozen teacher and student on test_official P-C; the
        temperature is cited from its validation run."""
        spec = self.cfg.get("calibration") or {}
        rep, out = self.reports.get("P-C"), []
        if not spec or rep is None:
            return out
        rec = _validation_run(self.b, spec["temperature_run"], "calibration temperature")
        temp = (rec.get("validation_metrics") or {})[spec["temperature_model"]]["temperature"]
        n_bins = int(load_config(self.cfg["evaluation_config"])["calibration_bins"])
        for role in ("teacher", "student"):
            sid = spec[role]
            items = [it for ln in self.lines("P-C", sid) for it in ln["ranked"]]
            cal = calibration([max(it["esci_probs"]) for it in items],
                              [int(ESCI[it["esci_probs"].index(max(it["esci_probs"]))] == it["esci_label"])
                               for it in items], n_bins)
            anchor = _slug("final", sid, "calibration")
            ece = self.cite(cal["ece"], rep, anchor, "ece", [rep["per_query_paths"][sid]])
            row = {"role": role, "system_id": sid, **cal, "text": f"ECE {ece}"}
            if role == "student":
                t = self.cite(temp, {"protocol": "validation", "split": "validation"}, anchor, "temperature",
                              [run_record_path(self.b.experiments, spec["temperature_run"]).parent / "metrics.json"],
                              run_id=spec["temperature_run"])
                row.update(temperature=temp, temperature_run=spec["temperature_run"], text=f"{row['text']} · T {t}")
            out.append(row)
        return out

    def source_buckets(self) -> list[dict[str, Any]]:
        """REQ-119: official-test P-A nDCG@10 by query source bucket for B0, B1 and B8, each with n."""
        rep, out = self.reports["P-A"], []
        for sid in [s for s in self.cfg.get("error_analysis_systems", ["B0", "B1", "B8"]) if s in rep["systems"]]:
            groups: dict[str, list[float]] = {}
            for ln in self.lines("P-A", sid):
                if ln["metrics"].get("ndcg@10") is not None:
                    groups.setdefault(str(ln.get("source_bucket")), []).append(ln["metrics"]["ndcg@10"])
            for bucket, vals in sorted(groups.items()):
                mean = sum(vals) / len(vals)
                cell = self.cite(mean, rep, _slug("final", sid, "source", bucket), "ndcg@10",
                                 [rep["per_query_paths"][sid]])
                out.append({"system_id": sid, "source_bucket": bucket, "n": len(vals), "ndcg@10": mean, "text": cell})
        return out

    def build(self) -> tuple[dict[str, Any], str]:
        systems, systems_md = self.system_table()
        pc, pc_md = self.pc_table()
        suitable, suitable_md = self.suitable_table()
        ablation, ablation_md = self.ablation()
        sensitivity, sensitivity_md = self.sensitivity()
        ba0, cal, buckets = self.ba0(), self.calibration_table(), self.source_buckets()
        data = {"opening_run_id": self.run_id, "freeze_sha256": self.freeze["config_sha256"],
                "system_table": systems, "pc_table": pc, "b_a0": ba0, "suitable_table": suitable,
                "ablation": ablation, "sensitivity": sensitivity, "calibration": cal, "source_buckets": buckets,
                "linked": len(self.b.numbers), "reported": len(self.b.numbers)}
        md = "\n".join([
            "# Final tables (frozen opening)", "",
            f"Opening run `{self.run_id}` · freeze config_sha256 `{self.freeze['config_sha256']}`. Test numbers choose "
            "nothing (INV-2); every number links to its run record and raw file (INV-22).", "",
            "## B0–B8 (P-E beside the official rows)", "",
            _table(["System", "Protocol", "Split", "nDCG@10", "Paired 95% CI"], systems_md),
            "## Classification (P-C)", "", _table(["Row", *PC_COLUMNS, "Note"], pc_md),
            "## B-A0 against 0.83", "", ba0["text"], "",
            "## Suitable (P-B)", "", _table(["System", *SUITABLE], suitable_md),
            "## Ablation", "", _table(["Step", "Delta", "Split", "Run", "CT-13 report"], ablation_md),
            "## Sensitivity (validation)", "", _table(["Parameter", "Values", "Chosen", "Run"], sensitivity_md),
            "## Calibration on test_official", "",
            _table(["Role", "System", "ECE", "Bins"], [[c["role"], c["system_id"], c["text"], str(c["n_bins"])]
                                                     for c in cal]),
            "## Error analysis by query source (P-A)", "",
            _table(["System", "Source", "n", "nDCG@10"], [[r["system_id"], r["source_bucket"], str(r["n"]), r["text"]]
                                                          for r in buckets]),
            f"Linked numbers: {len(self.b.numbers)} of {len(self.b.numbers)}", ""])
        return data, md

    def evidence(self) -> dict[str, Any]:
        """REQ-121: one proposed register row per final number (BUILD_PLAN §5 fields); no label moves (INV-24)."""
        raw = Path(load_config(self.cfg["data_config"]).get("raw_dir", "data/raw")) / "MANIFEST.json" \
            if self.cfg.get("data_config") else None
        revision = json.loads(raw.read_text()).get("source_revision") if raw and raw.is_file() else None
        rows = []
        for n in self.b.numbers:
            rec = self.b.record(n["run_id"])
            def portable(path: str) -> str:
                p = Path(path)
                if p.is_absolute():
                    try:
                        return str(p.relative_to(Path.cwd()))
                    except ValueError:
                        pass
                return str(p)

            raw_paths = [portable(p) for p in n["raw"]]
            evaluated_in = []
            for raw_path in raw_paths:
                p = Path(raw_path)
                done = p.parent / "DONE.json"
                if done.is_file():
                    source = json.loads(done.read_text()).get("evaluated_in", {}).get(n["protocol"])
                    if source:
                        evaluated_in.append({"raw_log_path": raw_path, **source})
            rows.append({"number": n["id"], "value": n["value"], "protocol": n["protocol"], "split": n["split"],
                         "run_id": n["run_id"], "command": rec["command"],
                         "config": f"{rec.get('config_file')} ({rec['config_sha256']})", "seed": rec["seed"],
                         "dataset_revision": revision, "split_manifest_sha256": rec.get("split_manifest_sha256"),
                         "hardware": rec.get("hardware"), "hardware_role": "report run; see evaluated_in for source runs",
                         "evaluated_in": evaluated_in, "raw_log_path": raw_paths[0], "raw_log_paths": raw_paths,
                         "date": rec.get("ended_at"),
                         "report_row": f"final-tables.md#{n['anchor']}", "current_label": rec["evidence_label"],
                         "status": "proposed: awaiting owner approval"})
        return {"rows": rows}


def tables(cfg_path: Path, opening: Path, experiments: Path, *, argv: list[str] | None = None,
           command: list[str] | None = None) -> Path:
    """Build and write `final-tables.md`, the tables JSON (metrics.json) and `evidence_proposal.json`."""
    cfg = load_config(cfg_path)
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name="final-tables", seed=int(cfg["seed"]),
                           config=cfg, config_file=str(cfg_path), hardware=probe(), command=command or argv)
    t = Tables(cfg, opening, experiments, ctx.run_dir)
    data, md = t.build()
    evidence = t.evidence()
    ctx.record.update(opening_run_id=t.run_id, splits_read=[], split_manifest_sha256=t.freeze["split_manifest_sha256"],
                      selected_checkpoint=None, selection_reason="none: tables read files only (INV-2, INV-3)")
    run_dir = ctx.finish(outcome="success", metrics=data)
    (run_dir / "final-tables.md").write_text(md)
    (run_dir / "evidence_proposal.json").write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
    print(f"Linked numbers: {data['linked']} of {data['reported']}")
    return run_dir

