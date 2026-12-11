"""Forecast reports go to the Brand Manager, the Forecasting Manager, or both (fcst-002 FR-024).

The Commercial Analyst picks the reviewers (the app suggests them from the report's "What to check next"). Each
recipient sees only what was sent to them and decides on their own; the report is approved once every recipient
approves, goes back to the analyst on any return, and is rejected on any rejection. Scripted engine; no model.
"""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from pharmagentics.api import auth, forecast_review, forecast_reports
from pharmagentics.api.app import app

CLIENT = TestClient(app)
ASSUMPTIONS = "Mar to Oct 2026: Should any forecast assumptions be reviewed?"


@pytest.fixture(autouse=True)
def _dev_auth(monkeypatch, tmp_path):
    monkeypatch.setenv("PHARMAGENTICS_AUTH", "dev")
    monkeypatch.setenv("PHARMAGENTICS_STATE_DIR", str(tmp_path))
    monkeypatch.delenv("PHARMAGENTICS_STATE_BUCKET", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.setenv("FEAGENT_WRITER", "off")
    monkeypatch.setenv("FORECAST_AGENT_MODEL", "rules")  # never the local Qwen, even when Ollama is running
    CLIENT.cookies.clear()


def sign_in(user: str) -> None:
    CLIENT.cookies.clear()
    assert CLIENT.post("/auth/dev-login", data={"username": user}, follow_redirects=False).status_code == 303


def _report(question: str = ASSUMPTIONS, brand_id: str = "BXA") -> str:
    """A drafted report from one finished question, ready to submit (signed in as the analyst)."""
    sign_in("dev-forecast-analyst")
    run_id = CLIENT.post("/api/forecast/ask", json={"question": question, "brand_id": brand_id}).json()["forecast_run_id"]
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


def _submit(rid: str, to: list[str] | None) -> dict:
    sign_in("dev-forecast-analyst")
    res = CLIENT.post(f"/api/forecast/reports/{rid}/submit", json={} if to is None else {"recipients": to})
    assert res.status_code == 200, res.text
    return res.json()


def _decide(user: str, rid: str, decision: str, note: str | None = None):
    sign_in(user)
    return CLIENT.post(f"/api/forecast/reports/{rid}/review", json={"decision": decision, "note": note})


def _listed(user: str, rid: str) -> dict | None:
    sign_in(user)
    return next((r for r in CLIENT.get("/api/forecast/reports").json()["reports"] if r["id"] == rid), None)


def test_the_forecasting_manager_has_a_login_and_a_reviewer_role():
    sign_in("dev-forecast-forecasting")
    status = CLIENT.get("/api/forecast/status").json()
    assert (status["persona"], status["label"], status["views"], status["actions"]) == (
        "FM", "Forecasting Manager", ["leadership"], ["read", "review"])
    assert CLIENT.post("/api/forecast/ask", json={"question": ASSUMPTIONS}).status_code == 403  # never runs the agent
    assert CLIENT.get("/api/forecast/context").status_code == 403


def test_the_tester_can_look_as_the_forecasting_manager():
    sign_in("dev-tester")
    me = CLIENT.post("/api/me/view-as", json={"view": "forecasting"}).json()
    assert me["view_as"] == "forecasting"
    assert CLIENT.get("/api/forecast/status").json()["persona"] == "FM"
    assert CLIENT.get("/api/briefing/context").status_code == 403  # FM is a Forecast persona only


def test_the_suggestion_follows_what_to_check_next():
    fm = {"what_to_check": [{"owner": "Forecasting, with marketing"}]}
    bm = {"what_to_check": [{"owner": "Supply chain and trade"}, {"owner": "Commercial analytics"}]}
    assert forecast_review.suggest([fm])["recipients"] == ["FM"]
    assert forecast_review.suggest([bm])["recipients"] == ["BM"]
    assert forecast_review.suggest([fm, bm])["recipients"] == ["BM", "FM"]
    assert forecast_review.suggest([{"intent": "assumptions"}])["recipients"] == ["FM"]
    assert forecast_review.suggest([{}]) == {"recipients": ["BM"], "reasons": {
        "BM": "the Brand Manager reviews a forecast explanation by default"}}


def test_a_report_offers_its_suggestion_and_goes_to_it_when_none_is_chosen():
    rid = _report()
    suggested = CLIENT.get(f"/api/forecast/reports/{rid}").json()["suggested"]
    assert "FM" in suggested["recipients"] and suggested["reasons"]["FM"]
    body = _submit(rid, None)
    assert [r["persona"] for r in body["recipients"]] == suggested["recipients"]


def test_a_report_sent_to_one_reviewer_is_theirs_alone():
    rid = _report()
    _submit(rid, ["FM"])
    assert _listed("dev-forecast-manager", rid) is None  # not sent to the Brand Manager
    assert CLIENT.get(f"/api/forecast/reports/{rid}").status_code == 404
    assert _decide("dev-forecast-manager", rid, "approved").status_code == 404
    row = _listed("dev-forecast-forecasting", rid)
    assert row["awaits_you"] and row["review_status"] == "pending_review"
    assert _decide("dev-forecast-forecasting", rid, "approved").json()["review_status"] == "approved"
    assert _listed("dev-forecast-forecasting", rid)["awaits_you"] is False


def test_a_report_sent_to_both_is_approved_only_when_both_approve():
    rid = _report()
    _submit(rid, ["BM", "FM"])
    first = _decide("dev-forecast-manager", rid, "approved").json()
    assert first["review_status"] == "pending_review" and not first["awaits_you"]
    assert [(r["persona"], r["decision"]) for r in first["recipients"]] == [("BM", "approved"), ("FM", None)]
    assert _decide("dev-forecast-manager", rid, "approved").status_code == 409  # one decision per version
    assert _listed("dev-forecast-forecasting", rid)["awaits_you"]
    assert _decide("dev-forecast-forecasting", rid, "approved").json()["review_status"] == "approved"


def test_a_briefing_viewer_sees_the_leadership_report_only_after_approval():
    rid = _report()
    path = f"/api/forecast/reports/{rid}"
    assert _listed("dev-marketer", rid) is None
    assert CLIENT.get(path).status_code == 404

    _submit(rid, ["BM", "FM"])
    assert _decide("dev-forecast-manager", rid, "approved").json()["review_status"] == "pending_review"
    assert _listed("dev-marketer", rid) is None
    assert CLIENT.get(path).status_code == 404
    assert CLIENT.post(f"{path}/draft", json={}).status_code == 403
    assert CLIENT.post(f"{path}/submit", json={}).status_code == 403
    assert CLIENT.post(f"{path}/review", json={"decision": "approved"}).status_code == 403

    assert _decide("dev-forecast-forecasting", rid, "approved").json()["review_status"] == "approved"
    row = _listed("dev-marketer", rid)
    assert row["review_status"] == "approved" and row["awaits_you"] is False
    response = CLIENT.get(path)
    assert response.status_code == 200
    report = response.json()
    assert report["review_status"] == "approved" and report["sections"]
    assert not {"traces", "history", "runs", "versions"} & report.keys()
    assert CLIENT.get(path, params={"view_as": "analyst"}).json() == report


def test_an_approved_lipidara_report_requires_the_viewers_lipidara_grant(monkeypatch):
    monkeypatch.setitem(auth.DEV_USERS, "dev-bxa-viewer", ("Cardiovela viewer", ["forecast-viewer", "brand-bxa"]))
    monkeypatch.setitem(auth.DEV_USERS, "dev-bxc-viewer", ("Lipidara viewer", ["forecast-viewer", "brand-bxc"]))
    rid = _report(brand_id="BXC")
    _submit(rid, ["FM"])
    assert _decide("dev-forecast-forecasting", rid, "approved").status_code == 200
    assert _listed("dev-bxa-viewer", rid) is None
    assert CLIENT.get(f"/api/forecast/reports/{rid}").status_code == 404
    assert _listed("dev-bxc-viewer", rid)["review_status"] == "approved"
    assert CLIENT.get("/api/me").json()["lanes"]["forecast"]["available"] is True
    assert CLIENT.get(f"/api/forecast/reports/{rid}").status_code == 200


def test_a_return_from_either_brings_it_back_and_a_resubmission_starts_over():
    rid = _report()
    _submit(rid, ["BM", "FM"])
    assert _decide("dev-forecast-manager", rid, "approved").status_code == 200
    back = _decide("dev-forecast-forecasting", rid, "returned", "Name the forecast version.").json()
    assert back["review_status"] == "returned"
    assert back["review_note"] == "Forecasting Manager: Name the forecast version."
    assert _listed("dev-marketer", rid) is None
    assert CLIENT.get(f"/api/forecast/reports/{rid}").status_code == 404
    assert _decide("dev-forecast-manager", rid, "rejected", "late").status_code == 409  # no longer under review

    again = _submit(rid, ["BM", "FM"])
    assert again["review_status"] == "pending_review" and all(r["decision"] is None for r in again["recipients"])
    assert _listed("dev-forecast-manager", rid)["awaits_you"]  # the Brand Manager decides the new version too


def test_a_rejection_from_either_ends_the_review():
    rid = _report()
    _submit(rid, ["BM", "FM"])
    assert _decide("dev-forecast-manager", rid, "rejected", "Not defensible.").json()["review_status"] == "rejected"
    assert _decide("dev-forecast-forecasting", rid, "approved").status_code == 409
    assert _listed("dev-marketer", rid) is None
    assert CLIENT.get(f"/api/forecast/reports/{rid}").status_code == 404


@pytest.mark.parametrize("to", [[], ["XX"], ["BM", "BM"]])
def test_the_recipients_must_be_known_reviewers(to):
    rid = _report()
    sign_in("dev-forecast-analyst")
    assert CLIENT.post(f"/api/forecast/reports/{rid}/submit", json={"recipients": to}).status_code == 422


def test_a_report_submitted_before_recipients_existed_is_the_brand_managers():
    rid = _report()
    _submit(rid, ["BM"])
    record = forecast_reports.get(rid)
    record.pop("recipients"), record.pop("decisions")
    forecast_reports.put(record)
    assert _listed("dev-forecast-forecasting", rid) is None
    assert _listed("dev-forecast-manager", rid)["awaits_you"]
    assert _decide("dev-forecast-manager", rid, "approved").json()["review_status"] == "approved"
    assert _listed("dev-director", rid)["review_status"] == "approved"
