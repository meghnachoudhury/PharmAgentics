"""A Forecast report's numbers: traced for the analyst, flaggable by the reviewers (fcst-002 FR-027).

Every number code places in a report version (in the prose and in the investigation's passages) has a `key`, its
place in that version. The analyst's view also names the evidence item it came from and carries each finding's
evidence; a leader's view carries positions only. A reviewer who returns or rejects a report may flag numbers by
key, with a note each; the analyst then sees the flags. Scripted engine; no model.
"""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from pharmagentics.api import forecast_reports
from pharmagentics.api.app import app

CLIENT = TestClient(app)
DRIVERS = "Week of 2026-08-24: How much of the miss does each driver explain?"


@pytest.fixture(autouse=True)
def _dev_auth(monkeypatch, tmp_path):
    monkeypatch.setenv("PHARMAGENTICS_AUTH", "dev")
    monkeypatch.setenv("PHARMAGENTICS_STATE_DIR", str(tmp_path))
    monkeypatch.delenv("PHARMAGENTICS_STATE_BUCKET", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.setenv("FEAGENT_WRITER", "off")
    monkeypatch.setenv("FORECAST_AGENT_MODEL", "rules")
    CLIENT.cookies.clear()


def sign_in(user: str) -> None:
    CLIENT.cookies.clear()
    assert CLIENT.post("/auth/dev-login", data={"username": user}, follow_redirects=False).status_code == 303


def _report() -> str:
    sign_in("dev-forecast-analyst")
    run_id = CLIENT.post("/api/forecast/ask", json={"question": DRIVERS, "engine": "scripted"}).json()["forecast_run_id"]
    for _ in range(100):
        if CLIENT.get(f"/api/forecast/runs/{run_id}").json()["job_status"] != "running":
            break
        time.sleep(0.1)
    rid = CLIENT.post("/api/forecast/reports", json={"run_id": run_id}).json()["id"]
    for _ in range(100):
        if CLIENT.get(f"/api/forecast/reports/{rid}").json()["job"]["status"] != "drafting":
            return rid
        time.sleep(0.1)
    raise AssertionError("the draft did not finish")


def _numbers(view: dict) -> list[tuple[str, dict]]:
    texts = [(s["text"], n) for s in view["sections"] for n in s.get("numbers", [])]
    return texts + [(b["text"], n) for b in view["blocks"].values() for n in b.get("numbers", [])]


def test_the_analyst_traces_every_placed_number():
    rid = _report()
    sign_in("dev-forecast-analyst")
    v = CLIENT.get(f"/api/forecast/reports/{rid}").json()
    placed = _numbers(v)
    assert len(placed) > 10
    for text, n in placed:
        assert text[n["start"]:n["end"]] == n["value"]
    traced = [n for _, n in placed if n.get("evidence_id")]
    assert len(traced) > 10 and all(n["finding"] in v["traces"] for n in traced)
    for n in traced:
        ev = next(e for e in v["traces"][n["finding"]]["evidence"] if e["id"] == n["evidence_id"])
        assert ev["query"]
    assert any(k.get("evidence") for k in v["kpis"].values()) or not v["kpis"]


def test_numbering_leaves_the_text_as_it_was():
    rid = _report()
    r = forecast_reports.get(rid)
    engine = forecast_reports._engine()
    current = r["versions"][r["current"] - 1]
    old_title, old = engine.sections(engine.render(current["template"], current["findings"]))
    title, new = engine.cited_sections(current["template"], current["findings"])
    assert title == old_title and [s["text"] for s in new] == [s["text"] for s in old]


def test_a_reviewer_flags_numbers_and_the_analyst_sees_them():
    rid = _report()
    sign_in("dev-forecast-analyst")
    assert CLIENT.post(f"/api/forecast/reports/{rid}/submit", json={"recipients": ["BM"]}).status_code == 200
    sign_in("dev-forecast-manager")
    leader = CLIENT.get(f"/api/forecast/reports/{rid}").json()
    placed = [n for _, n in _numbers(leader)]
    assert placed and "traces" not in leader
    assert all("evidence_id" not in n and "finding" not in n for n in placed)
    assert all("evidence" not in k for k in leader["kpis"].values())
    pick = placed[0]
    flag = {"key": pick["key"], "value": pick["value"], "note": "Looks too large against last week"}
    # Not with an approval, not for a number the version does not hold, not twice
    assert CLIENT.post(f"/api/forecast/reports/{rid}/review", json={"decision": "approved", "flags": [flag]}).status_code == 422
    wrong = {**flag, "value": "999,999"}
    assert CLIENT.post(f"/api/forecast/reports/{rid}/review", json={"decision": "returned", "note": "x", "flags": [wrong]}).status_code == 422
    assert CLIENT.post(f"/api/forecast/reports/{rid}/review", json={"decision": "returned", "note": "x", "flags": [flag, flag]}).status_code == 422
    res = CLIENT.post(f"/api/forecast/reports/{rid}/review", json={"decision": "returned", "note": "Check the figure", "flags": [flag]})
    assert res.status_code == 200, res.text
    sign_in("dev-forecast-analyst")
    v = CLIENT.get(f"/api/forecast/reports/{rid}").json()
    bm = next(x for x in v["recipients"] if x["persona"] == "BM")
    assert v["review_status"] == "returned" and bm["flagged_version"] == v["version"]
    assert bm["flags"] == [{"key": pick["key"], "value": pick["value"], "note": "Looks too large against last week"}]
    assert any(n["key"] == pick["key"] for _, n in _numbers(v))
