"""Per-user brand authorization in the Forecast lane (core-010 US2).

A Forecast role alone is not enough: the account needs a grant for a brand with a forecast series (today Cardiovela,
BXA, only), and every saved run and report is read against its own stored brand. A record of a brand the account
is not granted does not exist for it (404), and lists leave it out. Scripted engine on the repo's data; no model.
"""
from __future__ import annotations

import re
import time

import pytest
from fastapi.testclient import TestClient

from pharmagentics.api import auth, forecast_reports, forecast_store
from pharmagentics.api.app import app

CLIENT = TestClient(app)
QUESTION = "Week of 2026-08-24: How much of the miss does each driver explain?"


@pytest.fixture(autouse=True)
def _dev_auth(monkeypatch, tmp_path):
    monkeypatch.setenv("PHARMAGENTICS_AUTH", "dev")
    monkeypatch.setenv("PHARMAGENTICS_STATE_DIR", str(tmp_path))
    monkeypatch.delenv("PHARMAGENTICS_STATE_BUCKET", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.setenv("FEAGENT_WRITER", "off")
    monkeypatch.setenv("FORECAST_AGENT_MODEL", "rules")  # never the local Qwen, even when Ollama is running
    # Same Forecast roles as the real logins, without the Cardiovela grant
    monkeypatch.setitem(auth.DEV_USERS, "dev-forecast-analyst-bxc", ("Ace", ["forecast-analyst", "brand-bxc"]))
    monkeypatch.setitem(auth.DEV_USERS, "dev-forecast-manager-none", ("Miranda", ["forecast-manager"]))
    CLIENT.cookies.clear()


def sign_in(user: str) -> None:
    CLIENT.cookies.clear()
    assert CLIENT.post("/auth/dev-login", data={"username": user}, follow_redirects=False).status_code == 303


def _wait(run_id: str) -> dict:
    for _ in range(100):
        body = CLIENT.get(f"/api/forecast/runs/{run_id}").json()
        if body["job_status"] != "running":
            return body
        time.sleep(0.1)
    raise AssertionError("the investigation did not finish")


def _settled(rid: str) -> dict:
    for _ in range(100):
        body = CLIENT.get(f"/api/forecast/reports/{rid}").json()
        if body["job"]["status"] != "drafting":
            return body
        time.sleep(0.1)
    raise AssertionError("the draft did not finish")


def _forecast_routes() -> list[tuple[str, str]]:
    """Every Forecast route the app serves, with its path parameters filled in."""
    out = []
    for path, ops in app.openapi()["paths"].items():  # the schema lists routes inside included routers too
        if path.startswith("/api/forecast"):
            filled = re.sub(r"\{n\}", "1", re.sub(r"\{[a-z_]+\}", "f-000000000000", path))
            out += [(m.upper(), filled) for m in sorted(ops)]
    return out


@pytest.mark.parametrize("user", ["dev-forecast-analyst-bxc", "dev-forecast-manager-none"])
def test_a_forecast_role_without_a_forecast_brand_is_refused_on_every_forecast_route(user):
    routes = _forecast_routes()
    assert len(routes) >= 20 and any(p.startswith("/api/forecast/reports") for _, p in routes)
    sign_in(user)
    for method, path in routes:
        assert CLIENT.request(method, path, json={}).status_code == 403, (method, path)


def test_new_runs_and_reports_store_their_brand_and_old_records_read_as_cardiovela():
    sign_in("dev-forecast-analyst")
    rid = CLIENT.post("/api/forecast/ask", json={"question": QUESTION}).json()["forecast_run_id"]
    _wait(rid)
    assert forecast_store.get(rid)["brand_id"] == "BXA"
    report = CLIENT.post("/api/forecast/reports", json={"run_id": rid}).json()["id"]
    _settled(report)
    assert forecast_reports.get(report)["brand_id"] == "BXA"
    # A record saved before the brand was stored is Cardiovela's and stays readable
    forecast_store.mutate(rid, lambda r: r.pop("brand_id"))
    assert CLIENT.get(f"/api/forecast/runs/{rid}").status_code == 200


def test_cardiovela_run_ids_are_unchanged_and_another_brand_is_another_run():
    args = ("why", "SOUTHEAST", ["2026-08-24"], "rules|rules", "v1")
    assert forecast_store.question_id(*args) == forecast_store.question_id(*args, "BXA")
    assert forecast_store.question_id(*args, "BXC") != forecast_store.question_id(*args)


def test_a_saved_record_of_an_ungranted_brand_does_not_exist_for_the_account():
    """Lookups use the record's stored brand, never the caller's: a Lipidara run is a 404 to a Cardiovela-only login."""
    sign_in("dev-forecast-analyst")
    rid = CLIENT.post("/api/forecast/ask", json={"question": QUESTION}).json()["forecast_run_id"]
    _wait(rid)
    report = CLIENT.post("/api/forecast/reports", json={"run_id": rid}).json()["id"]
    _settled(report)
    forecast_store.update(rid, brand_id="BXC")
    forecast_reports.put({**forecast_reports.get(report), "brand_id": "BXC"})

    assert CLIENT.get(f"/api/forecast/runs/{rid}").status_code == 404
    assert rid not in [r["forecast_run_id"] for r in CLIENT.get("/api/forecast/runs").json()["runs"]]
    assert CLIENT.post(f"/api/forecast/runs/{rid}/followups", json={"question": "Show it week by week"}).status_code == 404
    assert CLIENT.post(f"/api/forecast/runs/{rid}/pins/q1").status_code == 404
    assert CLIENT.post("/api/forecast/reports", json={"run_id": rid}).status_code == 404
    assert CLIENT.get(f"/api/forecast/reports/{report}").status_code == 404
    assert report not in [r["id"] for r in CLIENT.get("/api/forecast/reports").json()["reports"]]
    assert CLIENT.get("/api/feedback/vote", params={"lane": "forecast", "ref": rid}).status_code == 404


def test_a_report_covers_one_brand():
    sign_in("dev-forecast-analyst")
    a = CLIENT.post("/api/forecast/ask", json={"question": QUESTION}).json()["forecast_run_id"]
    b = CLIENT.post("/api/forecast/ask", json={"question": "Week of 2026-08-24, Pacific: Is the deviation reliable, or a data issue?"}).json()["forecast_run_id"]
    _wait(a), _wait(b)
    report = CLIENT.post("/api/forecast/reports", json={"run_id": a}).json()["id"]
    _settled(report)
    forecast_reports.put({**forecast_reports.get(report), "brand_id": "BXC"})
    sign_in("dev-tester")  # holds both grants, so only the one-brand rule can refuse
    assert CLIENT.post(f"/api/forecast/reports/{report}/runs", json={"run_id": b}).status_code == 409


LIPIDARA = "Week of 2026-08-24, Pacific: How much of the Lipidara miss does each driver explain?"


def test_the_overview_fills_a_lipidara_forecast_question_like_cardiovelas_and_the_run_says_there_is_no_forecast():
    """From the Overview, Lipidara's "Explain the forecast miss" reads into the same scope card as Cardiovela's, with
    its brand on it. Lipidara has no forecast series, so the run finishes at once, says so, and shows no figure."""
    sign_in("dev-tester")
    card = CLIENT.post("/api/forecast/scope", json={"question": LIPIDARA, "brand_id": "BXC"}).json()
    assert (card["brand_id"], card["brand_name"], card["out_of_scope"]) == ("BXC", "Lipidara", None)
    assert (card["territory"], card["weeks"], card["intent"]) == ("PACIFIC", ["2026-08-24"], "attribution")
    assert any("Lipidara has no forecast" in n for n in card["notes"])
    plain = CLIENT.post("/api/forecast/scope", json={"question": QUESTION}).json()
    assert plain["brand_name"] == "Cardiovela" and not any("no forecast" in n for n in plain["notes"])

    run = CLIENT.post("/api/forecast/ask", json={"question": LIPIDARA, "brand_id": "BXC", "territory_id": "PACIFIC",
                                                 "week_from": "2026-08-24", "week_to": "2026-08-24", "intent": card["intent"]}).json()
    assert run["job_status"] == "done"
    report = run["report"]
    assert "no Lipidara forecast" in report["out_of_scope"] and report["abstained"]
    assert report["forecast_trx"] is None and report["actual_trx"] is None and not re.search(r"\d", report["headline"])
    assert forecast_store.get(run["forecast_run_id"])["brand_id"] == "BXC"


def test_a_lipidara_forecast_question_needs_the_lipidara_grant():
    sign_in("dev-forecast-analyst")  # Cardiovela only
    assert CLIENT.post("/api/forecast/scope", json={"question": LIPIDARA, "brand_id": "BXC"}).status_code == 403
    assert CLIENT.post("/api/forecast/ask", json={"question": LIPIDARA, "brand_id": "BXC"}).status_code == 403


def test_the_agent_queries_and_words_name_the_one_forecast_brand():
    from forecast_agent import sql as S

    assert (S.BRAND, S.BRAND_NAME, S.BRAND_LABEL) == ("BXA", "Cardiovela", "Cardiovela (BXA)")
    assert "product_id = 'BXA'" in S.fva("variance_trx", ["2026-08-24"])
