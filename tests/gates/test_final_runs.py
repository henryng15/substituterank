"""E02-REQ-106, REQ-121 on the real S6 opening (gate, needs_data); each test skips until the owner has run it.

The opening is one campaign (D-043, D-044): partial session runs, each reading the test splits under the frozen hash,
and one merge run that resumes all of them and evaluates nothing. `check_campaign` accepts exactly that and refuses
any opening, or ledger line, outside it (INV-3). The synthetic tests below run without data.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Callable

import pytest

from substituterank.evaluation.final_eval import TEST_SPLITS
from tests.conftest import REPO_ROOT

pytestmark = [pytest.mark.gate]

EXP = REPO_ROOT / "experiments"
OPENING = "-eval-final-opening-"


def _latest(name: str) -> Path:
    runs = sorted(p.parent for p in EXP.glob(f"*-eval-{name}-*/run.json"))
    if not runs:
        pytest.skip(f"no {name} run yet (owner step in S6)")
    return runs[-1]


def check_campaign(exp: Path) -> dict[str, Any]:
    """Assert that every opening under `exp` belongs to one campaign: N partial sessions and one merge (INV-3)."""
    runs = {p.parent.name: json.loads(p.read_text()) for p in exp.glob(f"*{OPENING}*/run.json")}
    merged = sorted(rid for rid, r in runs.items() if r["outcome"] == "success")
    assert len(merged) == 1, f"expected one merged opening, found {merged} (INV-3)"
    m = runs[merged[0]]
    sessions = {Path(s).name for s in m["resumed_from"]}
    assert sessions, "the merged opening resumes no session"
    assert not sessions - set(runs), f"resumed sessions missing: {sorted(sessions - set(runs))}"
    outside = set(runs) - sessions - {merged[0]}
    assert not outside, f"opening runs outside the campaign: {sorted(outside)} (INV-3)"
    for s in sessions:
        assert runs[s]["outcome"] == "partial", f"{s}: a session must end partial"
    assert m["evaluated_systems"] == [], "the merge evaluated systems itself"

    freeze = Path(m["freeze_record"])
    freeze = freeze if freeze.is_absolute() else exp.parent / freeze
    frozen = json.loads(freeze.read_text())["config_sha256"]
    for rid, r in runs.items():
        assert (r["config_sha256"], r["freeze_record"]) == (frozen, m["freeze_record"]), f"{rid}: other freeze"

    ledger = [json.loads(x) for x in (exp / "frozen-openings.jsonl").read_text().splitlines() if x.strip()]
    assert {x["config_sha256"] for x in ledger} == {frozen}, "a split was opened under another hash"
    stray = {x["run_id"] for x in ledger} - set(runs)
    assert not stray, f"ledger openings with no campaign run: {sorted(stray)}"
    for rid, r in runs.items():
        own = [x for x in ledger if x["run_id"] == rid]
        assert own == r["frozen_openings"], f"{rid}: ledger lines differ from the run's own record"
        assert sorted(x["split"] for x in own if x["split"] in TEST_SPLITS) == sorted(TEST_SPLITS), rid

    owner: dict[tuple[str, str], str] = {}
    for s in sessions:
        for sid, protocols in runs[s]["evaluated_in"].items():
            for protocol, rid in protocols.items():
                if rid == s:
                    assert (sid, protocol) not in owner, f"{sid} {protocol} evaluated twice"
                    owner[(sid, protocol)] = s
    cited = {(sid, p): rid for sid, protocols in m["evaluated_in"].items() for p, rid in protocols.items()}
    assert cited == owner, "the merge cites results no session produced, or drops some"
    assert set(m["resumed_systems"]) == set(m["evaluated_in"]), "a resumed system has no source session"
    return {"merged": merged[0], "sessions": sorted(sessions)}


@pytest.mark.needs_data
def test_opening_campaign_ledger():
    opening = _latest("final-opening")
    campaign = check_campaign(EXP)
    assert campaign["merged"] == opening.name, "the latest opening must be the merge"
    for sid in (p.name for p in (opening / "per_query").iterdir()):
        splits = {f.stem.split("-", 2)[2] for f in (opening / "per_query" / sid).glob("*.jsonl")}
        assert set(TEST_SPLITS) <= splits, sid


# --- synthetic campaign: the check refuses openings outside the plan (no data needed) ---

HASH, OTHER = "a" * 64, "b" * 64
FREEZE = "experiments/fx-freeze/freeze.json"


def _lines(rid: str, h: str = HASH) -> list[dict[str, Any]]:
    return [{"split": s, "config_sha256": h, "run_id": rid, "time": "t", "repeat": False}
            for s in (*TEST_SPLITS, "challenge")]


def _campaign() -> dict[str, Any]:
    s1, s2, mg = (f"2026122{i}-000000{OPENING}s13" for i in (1, 2, 3))
    run = {"config_sha256": HASH, "freeze_record": FREEZE, "evaluated_systems": []}
    runs = {
        s1: {**run, "outcome": "partial", "resumed_from": [], "evaluated_in": {"B0": {"P-A": s1, "P-B": s1}}},
        s2: {**run, "outcome": "partial", "resumed_from": [], "evaluated_in": {"B4": {"P-B": s2}}},
        mg: {**run, "outcome": "success", "resumed_from": [f"experiments/{s1}", f"experiments/{s2}"],
             "resumed_systems": ["B0", "B4"], "evaluated_in": {"B0": {"P-A": s1, "P-B": s1}, "B4": {"P-B": s2}}},
    }
    for rid, r in runs.items():
        r["frozen_openings"] = _lines(rid)
    return {"runs": runs, "ledger": [x for r in runs.values() for x in r["frozen_openings"]]}


def _write(root: Path, c: dict[str, Any]) -> Path:
    exp = root / "experiments"
    (exp / "fx-freeze").mkdir(parents=True)
    (exp / "fx-freeze" / "freeze.json").write_text(json.dumps({"config_sha256": HASH}))
    for rid, r in c["runs"].items():
        (exp / rid).mkdir()
        (exp / rid / "run.json").write_text(json.dumps(r))
    (exp / "frozen-openings.jsonl").write_text("".join(json.dumps(x) + "\n" for x in c["ledger"]))
    return exp


def _ids(c: dict[str, Any]) -> list[str]:
    return sorted(c["runs"])


def _extra_session(c):    # a session run the merge does not resume
    rid = f"20261229-000000{OPENING}s13"
    c["runs"][rid] = {**copy.deepcopy(c["runs"][_ids(c)[0]]), "frozen_openings": _lines(rid)}
    c["runs"][rid]["evaluated_in"] = {"B0": {"P-A": rid}}
    c["ledger"] += _lines(rid)


def _second_merge(c):
    rid = f"20261229-000000{OPENING}s13"
    c["runs"][rid] = {**copy.deepcopy(c["runs"][_ids(c)[2]]), "frozen_openings": _lines(rid)}
    c["ledger"] += _lines(rid)


def _stray_ledger_line(c):    # a test read with no run record
    c["ledger"].append(_lines("20261229-000000-eval-other-s13")[0])


def _other_hash(c):
    c["ledger"].append(_lines(_ids(c)[0], OTHER)[0])


def _unrecorded_read(c):    # a ledger line the run itself did not record
    c["ledger"].append(_lines(_ids(c)[1])[0])


def _merge_evaluates(c):
    c["runs"][_ids(c)[2]]["evaluated_systems"] = ["B0"]


def _session_not_partial(c):
    c["runs"][_ids(c)[0]]["outcome"] = "error"


def _double_evaluation(c):
    s1, s2, _ = _ids(c)
    c["runs"][s2]["evaluated_in"]["B0"] = {"P-A": s2}


def _uncited_result(c):
    c["runs"][_ids(c)[2]]["evaluated_in"]["B4"] = {"P-B": _ids(c)[0]}


def test_campaign_accepts_sessions_and_one_merge(tmp_path):
    c = _campaign()
    assert check_campaign(_write(tmp_path, c)) == {"merged": _ids(c)[2], "sessions": _ids(c)[:2]}


@pytest.mark.parametrize(("mutate", "reason"), [
    (_extra_session, "outside the campaign"), (_second_merge, "expected one merged opening"),
    (_stray_ledger_line, "no campaign run"), (_other_hash, "another hash"),
    (_unrecorded_read, "differ from the run's own record"), (_merge_evaluates, "evaluated systems itself"),
    (_session_not_partial, "must end partial"), (_double_evaluation, "evaluated twice"),
    (_uncited_result, "the merge cites"),
])
def test_campaign_refuses_unplanned_openings(tmp_path, mutate: Callable[[dict[str, Any]], None], reason: str):
    c = _campaign()
    mutate(c)
    with pytest.raises(AssertionError, match=reason):
        check_campaign(_write(tmp_path, c))


@pytest.mark.needs_data
def test_final_evidence_rows():
    tables = _latest("final-tables")
    data = json.loads((tables / "metrics.json").read_text())
    rows = json.loads((tables / "evidence_proposal.json").read_text())["rows"]
    assert data["linked"] == data["reported"] == len(rows) > 0
    for r in rows:
        rec = json.loads(next(EXP.glob(f"**/{r['run_id']}/run.json")).read_text())
        assert r["current_label"] == rec["evidence_label"] and r["status"].startswith("proposed")
