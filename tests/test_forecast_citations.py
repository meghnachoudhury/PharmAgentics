"""Every number in a Forecast answer can be traced to its query, in the analyst view only (fcst-001, like the brief).

The answer's sections, its summary, the three headline figures, the driver impacts and the week-by-week and gap-split
follow-ups say where each number sits (`cites`: start, end, claim) and which evidence item computed it. A leader's view
carries none of it. Scripted engine; no model.
"""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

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
    assert CLIENT.post("/auth/dev-login", data={"username": "dev-forecast-analyst"}, follow_redirects=False).status_code == 303


def _wait(rid: str, done=lambda r: r["job_status"] != "running") -> dict:
    for _ in range(200):
        run = CLIENT.get(f"/api/forecast/runs/{rid}").json()
        if done(run):
            return run
        time.sleep(0.1)
    raise AssertionError("the run did not finish")


def _spans_match(text: str, cites: list[dict], claims: list[dict]) -> int:
    for c in cites:
        assert text[c["start"]:c["end"]] == claims[c["claim"]]["value"]
    return len(cites)


def test_each_number_in_the_answer_points_at_its_evidence():
    rid = CLIENT.post("/api/forecast/ask", json={"question": DRIVERS, "engine": "scripted"}).json()["forecast_run_id"]
    run = _wait(rid)
    report, claims, ids = run["report"], run["claims"], {e["id"] for e in run["evidence"]}
    assert sum(_spans_match(s["text"], s["cites"], claims) for s in report["sections"]) > 5
    assert _spans_match(report["summary"], report["summary_cites"], claims) >= 1
    assert all(claim["evidence_id"] in ids for claim in claims)
    for key in ("forecast", "actual", "variance"):  # the headline figures
        assert report["kpi_evidence"][key] and set(report["kpi_evidence"][key]) <= ids
    assert report["drivers"] and all(set(d["evidence_ids"]) <= ids and d["evidence_ids"] for d in report["drivers"])

    leader = CLIENT.get(f"/api/forecast/runs/{rid}?view=leadership").json()
    assert leader["view"] == "leadership"
    assert not {"claims", "evidence"} & set(leader)
    assert not {"summary_cites", "kpi_evidence"} & set(leader["report"])
    assert all(set(s) == {"id", "title", "text"} for s in leader["report"]["sections"])
    assert all("evidence_ids" not in d for d in leader["report"]["drivers"])


def test_week_by_week_and_gap_split_follow_ups_carry_their_sources():
    rid = CLIENT.post("/api/forecast/ask", json={"question": DRIVERS, "engine": "scripted"}).json()["forecast_run_id"]
    _wait(rid)
    for question in ("Show it week by week", "Split the unexplained gap"):
        CLIENT.post(f"/api/forecast/runs/{rid}/followups", json={"question": question})
    run = _wait(rid, lambda r: len(r["followups"]) == 2 and all(f["status"] != "running" for f in r["followups"]))
    by_op = {f["op"]: f for f in run["followups"]}
    weekly = by_op["weekly"]
    assert _spans_match(weekly["answer"], weekly["cites"], weekly["claims"]) >= 1
    assert {c["evidence_id"] for c in weekly["claims"]} <= {e["id"] for e in weekly["evidence"]}
    drill = by_op["drill"]
    assert _spans_match(drill["answer"], drill["cites"], drill["claims"]) >= 1
    assert "followups" not in CLIENT.get(f"/api/forecast/runs/{rid}?view=leadership").json()
