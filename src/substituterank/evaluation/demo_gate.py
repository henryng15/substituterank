"""E07 story 3: the S6 demo gate (BUILD_PLAN.md §4) as a command-line client of the local API, and the quick-start
check.

  uv run python -m substituterank.evaluation.demo_gate check --serving configs/serving.yaml
  uv run python -m substituterank.evaluation.demo_gate step 1 --spec configs/report.yaml \
      [--api http://127.0.0.1:8000] [--b0-api http://127.0.0.1:8001] [--b1-api http://127.0.0.1:8002]
  uv run python -m substituterank.evaluation.demo_gate step 2|3|4 --spec configs/report.yaml [--api URL]
  uv run python -m substituterank.evaluation.demo_gate step 5 --spec configs/report.yaml --row "B0 · P-A · nDCG@10"

Steps 1 to 4 call only `GET /health` and `POST /search` on a local base URL (E07-REQ-68). They print only what the
API returns: titles, verdicts, states, confidence and explanations (REQ-70, REQ-71). Each step first checks that
`/health` serves the report's frozen artifact IDs (REQ-60, REQ-61). Step 4 runs against an API started with the
forced-timeout serving config. Step 5 reruns one report row's recorded command and compares the recomputed value with
the reported one (REQ-66, REQ-67). It never rewrites the report, and it never reruns a row on a frozen test split,
because a test split opens once (INV-3).
"""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from substituterank.common.config import load_config
from substituterank.evaluation import final_report as fr
from substituterank.retrieval.dense import model_dir
from substituterank.retrieval.manifests import MANIFEST_FILE

SEARCH, HEALTH = "/search", "/health"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
Q1, Q2 = "USB-C cable at least 100W 2m braided", "phone case without ring"
STEP_QUERY = {1: Q1, 2: Q2, 3: Q1, 4: Q1}
TITLES = {1: "B0 and B1 beside the final system", 2: "a negation violation is caught",
          3: "a missing attribute shows Unknown, not Satisfied", 4: "forced teacher timeout (degraded result)"}
RB = "uv run python -m substituterank.evaluation.run_baselines"
TRAINED = "its recorded training command in docs/reports/training-instructions.md"


class Reply:
    def __init__(self, status_code: int, body: bytes):
        self.status_code, self._body = status_code, body

    def json(self) -> Any:
        return json.loads(self._body or b"{}")


class LocalAPI:
    """`get` and `post` against a local base URL only (REQ-68); the same interface as FastAPI's TestClient."""

    def __init__(self, base_url: str):
        if urlsplit(base_url).hostname not in LOCAL_HOSTS:
            raise ValueError(f"{base_url}: the demo calls only a local API")
        self.base_url = base_url.rstrip("/")

    def _call(self, path: str, body: dict[str, Any] | None) -> Reply:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.base_url + path, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=120) as r:
                return Reply(r.status, r.read())
        except urllib.error.HTTPError as exc:
            return Reply(exc.code, exc.read())

    def get(self, path: str) -> Reply:
        return self._call(path, None)

    def post(self, path: str, json: dict[str, Any]) -> Reply:  # noqa: A002 - TestClient's keyword
        return self._call(path, json)


def _error(body: dict[str, Any]) -> bool:
    """REQ-69: an error envelope is shown (code and message) in place of results."""
    if "error" not in body:
        return False
    print(f"error {body['error']['code']}: {body['error']['message']}")
    return True


def frozen_ids(repo: Path, spec: Path) -> list[str]:
    """Model and index artifact IDs of the served system: `served_system` of the spec, read from the freeze record of
    the report's test run. Without it, every artifact of the report's rows on the frozen test splits."""
    cfg = load_config(spec)
    b = fr.Build(repo, cfg, repo)
    reps = [r for r in b.tables["systems"] if r["split"] in fr.TEST_SPLITS]
    if cfg.get("served_system"):
        freeze = json.loads(b.path(b.record(reps[0]["_source"])["freeze_record"]).read_text())
        reps = [s for s in freeze["systems"] if s["system_id"] == cfg["served_system"]]
    return sorted({i for r in reps for i in [*(r.get("model_artifact_ids") or []), *(r.get("index_ids") or [])]})


def start(api: Any, repo: Path, spec: Path) -> bool:
    """REQ-60, REQ-61: the served artifacts (`/health`) must be the report's frozen artifacts."""
    health = api.get(HEALTH).json()
    if _error(health):
        return False
    served, frozen = sorted(a["id"] for a in health["artifacts"]), frozen_ids(repo, spec)
    print(f"served artifacts (/health): {', '.join(served) or 'none'}")
    print(f"report frozen artifacts:    {', '.join(frozen) or 'none'}")
    if served != frozen:
        print("error: the served artifacts are not the report's frozen artifacts; the demo stops", file=sys.stderr)
        return False
    return True


def _states(r: dict[str, Any]) -> str:
    return " · ".join(f"{c['attribute']} {c['state'].capitalize()}" for c in r.get("constraints") or [])


def show(body: dict[str, Any], key: str = "results") -> None:
    """One line per result with what the API returned; confidence rounded to 2 decimals (REQ-71)."""
    for r in body.get(key) or []:
        conf = "-" if r.get("confidence") is None else f"{r['confidence']:.2f}"
        print(f"{r['rank']:>3}. {r['product_id']}  {r.get('title') or ''}  verdict {r.get('verdict') or '-'}  "
              f"confidence {conf}  {_states(r)}")
        if r.get("explanation"):
            print(f"     {r['explanation']}")


def run_step(step: int, apis: dict[str, Any], repo: Path, spec: Path, query: str | None = None) -> int:
    """Demo steps 1 to 4 against the API clients `final` (and `B0`, `B1` for step 1)."""
    query = query or STEP_QUERY[step]
    if not start(apis["final"], repo, spec):
        return 2
    print(f"\nstep {step}: {TITLES[step]}\nquery: {query}")
    columns = ["B0", "B1", "final"] if step == 1 else ["final"]
    bodies = {c: apis[c].post(SEARCH, json={"query": query, "include_excluded": step == 2}).json() for c in columns}
    failed = False
    if step == 1:
        for c in columns[:2]:
            if "error" in bodies[c]:
                print(f"{c}: ", end="")
                failed |= _error(bodies[c])
        ranked = {c: [r["product_id"] for r in bodies[c].get("results") or []] for c in columns}
        print("rank | " + " | ".join(columns))
        for i in range(max(map(len, ranked.values()))):
            print(f"{i + 1:>4} | " + " | ".join(ranked[c][i] if i < len(ranked[c]) else "" for c in columns))
    final = bodies["final"]
    if _error(final):
        return 1
    if step in (2, 3) and not any(r.get("constraints") for r in final["results"] + (final.get("excluded") or [])):
        show(final)
        print(f"error: step {step} not shown: the served system {final['system_id']} returned no constraint state",
              file=sys.stderr)
        return 1
    print(f"\nfinal system {final['system_id']} · degraded: {', '.join(final['degraded']) or 'none'}")
    show(final)
    if final.get("excluded"):
        print("excluded (Violated):")
        show(final, "excluded")
    unknown = [f"{r['product_id']} ({', '.join(c['attribute'] for c in r['constraints'] if c['state'] == 'unknown')})"
               for r in final["results"] if any(c["state"] == "unknown" for c in r.get("constraints") or [])]
    if unknown:
        print(f"Unknown, never Satisfied (INV-13): {'; '.join(unknown)}")
    return 1 if failed else 0


def reproduce(repo: Path, spec: Path, row: str, evaluation_config: Path) -> int:
    """Step 5: rerun the recorded command of the report row `system · protocol · metric` and compare."""
    from substituterank.evaluation.run_baselines import b1_tolerance  # torch-heavy import, step 5 only

    system, protocol, metric = (p.strip() for p in row.split("·"))
    b = fr.Build(repo, load_config(spec), repo)
    found = [r for r in b.tables["systems"] if r["protocol"] == protocol and system in r["systems"]
             and isinstance((r["metrics"].get(metric.lower()) or {}).get(system), (int, float))]
    reps = [r for r in found if r["split"] not in fr.TEST_SPLITS]
    if len({(r["_source"], r["metrics"][metric.lower()][system]) for r in reps}) != 1:   # label sets may agree
        why = (f"{len(reps)} validation rows: {[(r['_source'], r['_key'], r['split']) for r in reps]}" if reps else
               "only rows on frozen test splits, which open once (INV-3)" if found else "no such row")
        print(f"error: report row {row}: {why}", file=sys.stderr)
        return 2
    rep = reps[0]
    reported, run_id = rep["metrics"][metric.lower()][system], b.system_run(rep, system)
    record = b.record(run_id)
    command = record["command"]
    if command[1:2] == ["-m"]:   # old records hold `-m __main__`; rerun_command names the module
        command = [sys.executable, *shlex.split(fr.rerun_command(command, record.get("capability", "")))[3:]]
    before = {p.parent.name for p in b.experiments.glob("*/run.json")}
    print(f"step 5: reproduce report row {row} ({rep['split']}, {rep['_key']}, run {run_id})\nrerun: "
          f"{shlex.join(command)}", flush=True)
    if subprocess.run(command, cwd=repo).returncode:
        print(f"error: report row {row}: the rerun failed", file=sys.stderr)
        return 2
    new = sorted(p.parent.name for p in b.experiments.glob("*/metrics.json") if p.parent.name not in before)
    values = [r["metrics"][metric.lower()][system] for n in new for r in b.reports(n)
              if (r["_key"], r["split"]) == (rep["_key"], rep["split"]) and system in r["systems"]]
    if len(values) != 1:
        print(f"error: report row {row}: the rerun wrote {len(values)} matching reports", file=sys.stderr)
        return 2
    tol = b1_tolerance(load_config(evaluation_config))
    print(f"{row}: reported {reported} · recomputed {values[0]} · tolerance {tol}")
    if abs(values[0] - reported) > tol:
        print(f"error: report row {row} does not reproduce: reported {reported}, recomputed {values[0]}",
              file=sys.stderr)
        return 1
    print("reproduced")
    return 0


def missing_artifacts(serving: Path) -> list[tuple[Path, str]]:
    """(path, build command) for each artifact the served pipeline config names and the disk lacks (REQ-73)."""
    pipeline_cfg = load_config(serving)["pipeline_config"]
    cfg = load_config(pipeline_cfg)
    data_cfg = cfg["data_config"]
    processed = Path(load_config(data_cfg).get("processed_dir", "data/processed"))
    indexes = Path(cfg.get("indexes_dir", "indexes"))
    b1 = f"{RB} build-b1 --config {pipeline_cfg} --approved-by <owner>"
    dense, rr, cc = cfg["dense"], cfg.get("rerank") or {}, cfg.get("constraints") or {}
    need = [(processed / "products.parquet",
             f"uv run python -m substituterank.data_processing.preprocess --config {data_cfg}"),
            (indexes / cfg["bm25"]["index_id"] / MANIFEST_FILE, f"{RB} build-b0 --config {pipeline_cfg}"),
            (indexes / dense["index_id"] / MANIFEST_FILE, b1),
            (model_dir(dense, cfg.get("models_dir", "models")) / MANIFEST_FILE, f"{b1} (pretrained) or {TRAINED}")]
    need += [(Path(d) / MANIFEST_FILE, TRAINED) for d in (rr.get("student_dir"), rr.get("teacher_dir"),
                                                          (rr.get("cascade") or {}).get("calibrator_dir")) if d]
    if cc.get("attribute_store"):
        need.append((Path(cc["attribute_store"]),
                     f"uv run python -m substituterank.constraints.attribute_store --config {data_cfg}"))
    return [(p, cmd) for p, cmd in need if not p.exists()]


def check(serving: Path) -> int:
    missing = missing_artifacts(serving)
    for path, command in missing:
        print(f"error: missing frozen artifact {path}; build it with: {command}", file=sys.stderr)
    if not missing:
        print(f"quick-start check: every frozen artifact named by {serving} is present")
    return 2 if missing else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check").add_argument("--serving", type=Path, default=Path("configs/serving.yaml"))
    p = sub.add_parser("step")
    p.add_argument("step", type=int, choices=[1, 2, 3, 4, 5])
    p.add_argument("--spec", type=Path, required=True, help="the report spec (configs/report.yaml at S6)")
    p.add_argument("--repo", type=Path, default=Path("."))
    p.add_argument("--api", default="http://127.0.0.1:8000", help="final system")
    p.add_argument("--b0-api", default="http://127.0.0.1:8001")
    p.add_argument("--b1-api", default="http://127.0.0.1:8002")
    p.add_argument("--query", default=None)
    p.add_argument("--row", default=None, help='step 5: "system · protocol · metric"')
    p.add_argument("--evaluation-config", type=Path, default=Path("configs/evaluation.yaml"))
    args = parser.parse_args(argv)
    if args.command == "check":
        return check(args.serving)
    if args.step == 5:
        if not args.row:
            parser.error("step 5 needs --row")
        return reproduce(args.repo, args.spec, args.row, args.evaluation_config)
    apis = {"final": LocalAPI(args.api), "B0": LocalAPI(args.b0_api), "B1": LocalAPI(args.b1_api)}
    return run_step(args.step, apis, args.repo, args.spec, args.query)


if __name__ == "__main__":
    raise SystemExit(main())
