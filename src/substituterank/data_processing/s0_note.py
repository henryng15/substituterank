"""Gate checks for the S0 feasibility note (E01-REQ-20 … E01-REQ-22, E01-REQ-31 … E01-REQ-35).

The note is Markdown. Each `## <Section>` holds one pipe table whose first row is the header.
Every check returns a list of error strings; an empty list means the check passes.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

LICENSE_ASSETS = [
    "ESCI",
    "BAAI/bge-small-en-v1.5",
    "microsoft/deberta-v3-base",
    "cross-encoder/ms-marco-MiniLM-L-12-v2",
    "MAVE",
    "WDC-PAVE",
    "TREC Product Search",
]
S1_BLOCKERS = ["O-03", "O-09", "OQ-1", "OQ-9"]
MEASURED_SECTIONS = ["Environment", "US counts", "Labels", "Sources", "Storage"]
OPEN_STATUSES = {"", "open", "tbd", "pending", "unanswered"}
RUN_ID = re.compile(r"\d{8}-\d{6}-[a-z]+-[a-z0-9-]+-s\d+")


def parse_sections(text: str) -> dict[str, list[dict[str, str]]]:
    """Map each `## heading` to the rows of the first table below it."""
    sections: dict[str, list[dict[str, str]]] = {}
    heading: str | None = None
    header: list[str] | None = None
    done = False  # the first table of this section has ended
    for line in text.splitlines():
        if line.startswith("## "):
            heading, header, done = line[3:].strip(), None, False
            sections[heading] = []
            continue
        if heading is None or done:
            continue
        if not line.startswith("|"):
            done = header is not None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if header is None:
            header = cells
        elif not all(re.fullmatch(r":?-+:?", c) for c in cells) and len(cells) == len(header):
            sections[heading].append(dict(zip(header, cells)))
    return sections


def section_text(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, flags=re.M | re.S)
    return match.group(1) if match else ""


def check_python_pin(text: str, pyproject: Path) -> list[str]:
    requires = tomllib.loads(pyproject.read_text())["project"]["requires-python"]
    rows = parse_sections(text).get("Environment", [])
    items = {r.get("Item", ""): r for r in rows}
    errors = []
    python = items.get("Python pin")
    if python is None or python.get("Value") != requires:
        errors.append(f"Environment: 'Python pin' must equal requires-python {requires!r}")
    for lib in ("PyTorch", "FAISS"):
        for target in ("local CPU", "RunPod CUDA image"):
            row = items.get(f"{lib} wheel, {target}")
            if row is None or not row.get("Value"):
                errors.append(f"Environment: missing '{lib} wheel, {target}' result")
    return errors


def check_licenses(text: str) -> list[str]:
    rows = parse_sections(text).get("Licenses", [])
    errors = []
    for asset in LICENSE_ASSETS:
        row = next((r for r in rows if r.get("Asset", "").startswith(asset)), None)
        if row is None:
            errors.append(f"Licenses: missing asset {asset}")
            continue
        if not row.get("License"):
            errors.append(f"Licenses: {asset} has no license")
        if not row.get("URL", "").startswith("https://"):
            errors.append(f"Licenses: {asset} URL must start with https://")
        if not row.get("Status"):
            errors.append(f"Licenses: {asset} has no status")
    if len(rows) != len(LICENSE_ASSETS):
        errors.append(f"Licenses: expected {len(LICENSE_ASSETS)} rows, found {len(rows)}")
    return errors


def check_unconfirmed_blocks_download(text: str) -> list[str]:
    errors = []
    for row in parse_sections(text).get("Licenses", []):
        confirmed = row.get("Status", "").lower() == "confirmed"
        if not confirmed and not row.get("Download", "").lower().startswith("blocked"):
            errors.append(f"Licenses: {row.get('Asset')} is unconfirmed but download is not blocked")
    return errors


def check_pilot_budget(text: str) -> list[str]:
    rows = parse_sections(text).get("Budgets", [])
    row = next((r for r in rows if r.get("Item") == "Pilot"), None)
    if row is None:
        return ["Budgets: missing 'Pilot' row"]
    errors = []
    if "3,125" not in row.get("Value", "") and "3125" not in row.get("Value", ""):
        errors.append("Budgets: Pilot must state 3,125 steps per epoch")
    if "÷ 3600" not in row.get("Value", ""):
        errors.append("Budgets: Pilot must state the formula steps × s/step ÷ 3600")
    if row.get("Status") != "TARGET_ONLY" and not RUN_ID.search(row.get("Status", "")):
        errors.append("Budgets: Pilot seconds per step must be TARGET_ONLY until measured")
    return errors


def check_latency_budget(text: str) -> list[str]:
    rows = parse_sections(text).get("Latency budget", [])
    row = next((r for r in rows if r.get("Item") == "L"), None)
    if row is None:
        return ["Latency budget: missing 'L' row"]
    errors = []
    if not row.get("Value"):
        errors.append("Latency budget: L has no value")
    if not RUN_ID.search(row.get("Hardware run ID", "")):
        errors.append("Latency budget: missing hardware run ID reference")
    status = row.get("Status", "")
    if status != "TARGET_ONLY" and not re.fullmatch(r"owner-confirmed \d{4}-\d{2}-\d{2}", status):
        errors.append(f"Latency budget: status {status!r} is not TARGET_ONLY or owner-confirmed <date>")
    return errors


def check_compute(text: str) -> list[str]:
    body = section_text(text, "Compute")
    errors = [f"Compute: must cite {d}" for d in ("D-011", "D-013") if d not in body]
    rows = {r.get("Question"): r for r in parse_sections(text).get("Compute", [])}
    for q in ("O-13", "O-14"):
        row = rows.get(q)
        if row is None or row.get("Owner epic") != "E03" or not row.get("Status"):
            errors.append(f"Compute: {q} needs owner epic E03 and a status")
    return errors


def check_s1_decisions(text: str) -> list[str]:
    rows = {r.get("Question"): r for r in parse_sections(text).get("S1 decisions", [])}
    errors = []
    for q in S1_BLOCKERS:
        answer = rows.get(q, {}).get("Owner answer", "")
        if answer.strip().lower() in OPEN_STATUSES:
            errors.append(f"S1 decisions: {q} has no owner answer")
    return errors


def check_run_ids(text: str, experiments_root: Path) -> list[str]:
    sections = parse_sections(text)
    errors = []
    for name in MEASURED_SECTIONS:
        rows = sections.get(name)
        if not rows:
            errors.append(f"{name}: section missing or empty")
            continue
        for row in rows:
            label = " / ".join(v for k, v in row.items() if k != "Run ID" and v)[:60]
            run_id = row.get("Run ID", "")
            if not RUN_ID.fullmatch(run_id):
                errors.append(f"{name}: cell '{label}' cites no run ID")
            elif not (experiments_root / run_id / "run.json").exists():
                errors.append(f"{name}: cell '{label}' cites {run_id} without a run record")
    return errors


def check_all(text: str, pyproject: Path, experiments_root: Path) -> list[str]:
    return (
        check_python_pin(text, pyproject)
        + check_licenses(text)
        + check_unconfirmed_blocks_download(text)
        + check_pilot_budget(text)
        + check_latency_budget(text)
        + check_compute(text)
        + check_s1_decisions(text)
        + check_run_ids(text, experiments_root)
    )
