"""CT-13 metrics report and comparison builder (E02-REQ-35 … REQ-42, REQ-48, REQ-49, REQ-52)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from substituterank.evaluation.bootstrap import paired_bootstrap, seed_summary

SCHEMA_VERSION = 1
PROTOCOLS = ["P-A", "P-B", "P-C", "P-D", "P-E"]
REQUIRED_HEADER = ["protocol", "question", "systems", "split", "split_manifest_sha256", "run_ids", "seeds",
                   "hardware", "n_queries", "evidence_label"]
HEADER_DEFAULTS = {"model_artifact_ids": [], "index_ids": [], "comparable_to": None, "limitations": []}
COMMON_HEADER = ["schema_version", *REQUIRED_HEADER, *HEADER_DEFAULTS, "created_at"]
RANKING = ["ndcg@10", "ndcg@20", "map"]
REQUIRED_METRICS = {
    "P-A": RANKING,
    "P-B": [*RANKING, "recall@10", "recall@50", "recall@100", "mrr", "substitute_precision@10",
            "substitute_recall@10", "suitable@10"],
    "P-C": ["macro_f1", "micro_f1", "per_class", "confusion_matrix", "task3_macro_f1", "task3_micro_f1"],
    "P-D": ["span_f1", "violation_rate", "false_eligibility_rate", "unknown_detection_rate", "per_type"],
    "P-E": RANKING,
}
LOWER_BOUND = {"P-B", "P-E"}
# BENCHMARK_PLAN §9: the 14 fields of every comparison.
TEMPLATE_FIELDS = ["question", "systems", "protocol", "split_manifest_sha256", "revisions", "command_and_config",
                   "seeds", "hardware", "metrics", "paired_ci", "per_query_paths", "error_examples", "decision",
                   "limitations"]


class ReportError(ValueError):
    """A report or comparison breaks a CT-13 rule; nothing is written."""


def _empty(value: Any) -> bool:
    return value is None or value == "" or (hasattr(value, "__len__") and len(value) == 0)


def build_report(header: dict[str, Any], metrics: dict[str, Any], *, comparisons: list[dict] | None = None,
                 seed_values: dict[str, list[float]] | None = None, out_path: Path | None = None) -> dict[str, Any]:
    """Validate, then write `metrics.json` (CT-13) when `out_path` is given."""
    missing = [k for k in REQUIRED_HEADER if k not in header]
    if missing:
        raise ReportError(f"report header lacks: {', '.join(missing)}")
    protocol = header["protocol"]
    if protocol not in PROTOCOLS:
        raise ReportError(f"unknown protocol {protocol!r}")
    report = {"schema_version": SCHEMA_VERSION, **HEADER_DEFAULTS,
              "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **header}
    report["limitations"] = list(report["limitations"])
    if report["comparable_to"] is not None and protocol != "P-A":
        raise ReportError(f"comparable_to is allowed on P-A only, not {protocol}")
    for key in metrics:
        if key.startswith("ndcg_substitute_weighted@"):
            official = "ndcg@" + key.split("@", 1)[1]
            if official not in metrics:
                raise ReportError(f"{key} needs the official-gain {official} beside it")
    absent = [m for m in REQUIRED_METRICS[protocol] if m not in metrics]
    if absent:
        raise ReportError(f"{protocol} report lacks required metric(s): {', '.join(absent)}")
    if protocol == "P-D" and not header.get("challenge_freeze_sha256"):
        raise ReportError("P-D report lacks challenge_freeze_sha256 (CT-16 freeze manifest)")
    if protocol in ("P-A", "P-B", "P-E"):
        if "relevant_labels" not in metrics:
            raise ReportError("ranking report lacks relevant_labels")
        report["relevant_labels"] = metrics["relevant_labels"]
    if protocol in LOWER_BOUND:
        report["recall_is_lower_bound"] = True
    for entry in comparisons or []:
        if entry["protocol"] != protocol:
            raise ReportError(f"comparison protocol {entry['protocol']} differs from report protocol {protocol}")
    report["metrics"] = metrics
    report["comparisons"] = list(comparisons or [])
    if seed_values:
        report["seed_summary"] = {s: seed_summary(v) for s, v in seed_values.items()}
        for system, values in seed_values.items():
            if len(values) < 3:
                report["limitations"].append(
                    f"{system}: {len(values)} seed{'s' if len(values) != 1 else ''} (fewer than 3)")
    if out_path is not None:
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report


def attach_pooled_audit(report: dict[str, Any], estimates: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """E02-REQ-102: a P-B report gains `pooled_audit` for its audited systems; any other report is unchanged."""
    audit = {s: estimates[s] for s in report["systems"] if s in estimates}
    if report["protocol"] != "P-B" or not audit:
        return report
    return {**report, "pooled_audit": audit}


def run_record_path(experiments_root: Path, run_id: str) -> Path:
    """`<root>/<run_id>/run.json`, or for a run trained on a pod, the copy pulled back under its pod job's folder
    (`<root>/<pod job run>/pod/experiments/<run_id>/run.json`); the top-level path when neither exists."""
    top = Path(experiments_root) / run_id / "run.json"
    if top.is_file():
        return top
    pulled = sorted(Path(experiments_root).glob(f"*/pod/experiments/{run_id}/run.json"))
    return pulled[0] if len(pulled) == 1 else top


def check_row(row: dict[str, Any], experiments_root: Path) -> None:
    """INV-22: a reported row needs its CT-11 run record and its CT-12 per-query file."""
    run_json = run_record_path(experiments_root, row["run_ids"][0])
    for path in (run_json, Path(row["per_query_path"])):
        if not path.is_file():
            raise ReportError(f"row {row.get('system_id')}: missing {path}")


def check_template_fields(entry: dict[str, Any]) -> None:
    for name in TEMPLATE_FIELDS:
        if _empty(entry.get(name)):
            raise ReportError(f"comparison field {name} is empty (BENCHMARK_PLAN §9)")


def win_loss(values_a: dict[str, float], values_b: dict[str, float], n: int) -> dict[str, list]:
    """Largest positive and negative per-query deltas (a - b)."""
    deltas = sorted(((values_a[q] - values_b[q], q) for q in values_a), key=lambda t: (-t[0], t[1]))
    wins = [{"query_id": q, "delta": d} for d, q in deltas if d > 0][:n]
    losses = [{"query_id": q, "delta": d} for d, q in reversed(deltas) if d < 0][:n]
    return {"wins": wins, "losses": losses}


def build_comparison(row_a: dict[str, Any], row_b: dict[str, Any], values_a: dict[str, float],
                     values_b: dict[str, float], fields: dict[str, Any], *, experiments_root: Path | None,
                     metric: str, n_resamples: int, seed: int, n_examples: int) -> dict[str, Any]:
    """One `comparisons[]` entry: same protocol only (AD-16), provenance checked, paired CI, wins and losses.

    `experiments_root` None skips the file check, for a run that writes its own record afterwards (the frozen
    opening); its numbers are link-checked when the final tables are built (INV-22)."""
    if row_a["protocol"] != row_b["protocol"]:
        raise ReportError(f"cross-protocol comparison {row_a['protocol']} vs {row_b['protocol']} (AD-16)")
    for row in (row_a, row_b) if experiments_root is not None else ():
        check_row(row, experiments_root)
    entry = {**fields, "protocol": row_a["protocol"], "systems": [row_a["system_id"], row_b["system_id"]],
             "metric": metric,
             "paired_ci": paired_bootstrap(values_a, values_b, n_resamples=n_resamples, seed=seed),
             "per_query_paths": [str(row_a["per_query_path"]), str(row_b["per_query_path"])],
             "error_examples": win_loss(values_a, values_b, n_examples)}
    check_template_fields(entry)
    return entry


def render_comparisons(comparisons: list[dict[str, Any]]) -> str:
    """Markdown table of every comparison, negative and dropped ones included (REQ-42)."""
    lines = ["| Systems | Protocol | Metric | Delta | 95% CI | Outcome | Decision |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for c in comparisons:
        ci = c["paired_ci"]
        labels = f" ({'+'.join(c['label_set'].upper())})" if c.get("label_set") else ""  # e.g. P-B (E+S)
        lines.append(f"| {' vs '.join(c['systems'])} | {c['protocol']}{labels} | {c['metric']} | {ci['delta']:.6f} | "
                     f"[{ci['ci95_low']:.6f}, {ci['ci95_high']:.6f}] | {c.get('outcome', '')} | {c['decision']} |")
    return "\n".join(lines) + "\n"
