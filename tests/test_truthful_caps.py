"""A story's team can end on the framework's own limits, or close with planned checks never run. Both are recorded, so
`hit_cap` is true when the brief's stories closed short (no model, a fake team result)."""
from __future__ import annotations

import asyncio
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "brand-briefing"))

from briefing_lowcode.team import RunLog  # noqa: E402

inv = importlib.import_module("briefing_agent.investigate")

CAPPED_ROUND = "Workflow terminated due to reaching maximum round count."
CAPPED_RESET = "Workflow terminated due to reaching maximum reset count."
ALL = ["data", "access", "promotion", "supply", "competitor"]


class Result:
    """What `workflow.run` returns, as far as the cap check reads it."""

    def __init__(self, *outputs):
        self.outputs = list(outputs)

    def get_outputs(self):
        return self.outputs


class Message:
    def __init__(self, text):
        self.text = text


def test_a_team_that_hits_the_round_or_reset_limit_is_capped():
    assert inv.framework_cap(Result(Message(CAPPED_ROUND))) == "rounds"
    assert inv.framework_cap(Result(Message(CAPPED_RESET))) == "resets"
    assert inv.framework_cap(Result("a draft", Message(CAPPED_ROUND))) == "rounds"  # the last output decides
    assert inv.framework_cap(Result([Message(CAPPED_RESET)])) == "resets"  # outputs may come as a list of messages


def test_a_team_that_finished_or_returned_nothing_readable_is_not_capped():
    assert inv.framework_cap(Result(Message("Story closed: Southeast has been investigated."))) is None
    assert inv.framework_cap(Result()) is None
    assert inv.framework_cap(object()) is None  # no get_outputs: no evidence of a cap
    assert inv.framework_cap(Result(Message("The team said: " + CAPPED_ROUND))) is None  # only a message that opens with it


def test_unrun_checks_are_read_from_the_closed_story_and_limited_to_the_plan():
    section = "Story one: Pacific.\nConfidence for Pacific: Medium. Leading driver: supply. Not tested: access, competitor."
    assert inv.unrun_checks(section, ALL) == ["access", "competitor"]
    assert inv.unrun_checks(section, ["data", "supply"]) == []  # the plan never asked for them
    assert inv.unrun_checks("Confidence for Pacific: High. Every driver tested.", ALL) == []
    assert inv.unrun_checks("No driver was tested before the cap.\nConfidence for Pacific: Low. Not tested: access, promotion, "
                            "supply, competitor, data.", ALL) == ["access", "promotion", "supply", "competitor", "data"]


def _plan(*territories):
    cards = [{"id": f"territory:{t}", "kind": "territory", "territory": t, "title": t.title(), "proposed": "investigate",
              "manager": {"keep": True, "hypotheses": ALL}} for t in territories]
    return {"stories": cards}, [c["id"] for c in cards]


def _investigate(monkeypatch, team_reason, sections):
    """Run `investigate` with a fake team (it returns `team_reason`) and a fake MCP that closes each story with the next section."""
    plan, order = _plan(*sections)

    async def fake_team(cfg, spec, mcp, task, log, wall, brand_id="BXA"):
        return team_reason

    async def fake_call(mcp, tool, **kw):
        return sections[kw["territory"]]

    monkeypatch.setattr(inv, "_team", fake_team)
    monkeypatch.setattr(inv, "_call", fake_call)
    cfg = {"run_wall_seconds": 1000, "story_wall_seconds": 100}
    return asyncio.run(inv.investigate(cfg, "ollama:stub", None, plan, order, RunLog(None)))[1]


def test_a_story_that_closed_with_every_check_run_is_not_capped(monkeypatch):
    notes = _investigate(monkeypatch, None, {"PACIFIC": "Confidence for Pacific: High. Leading driver: supply."})
    assert notes == [{"story": "territory:PACIFIC", "capped": None, "planned_checks": 5, "unrun_checks": []}]


def test_a_story_closed_short_with_no_cap_fired_is_still_capped_and_counts_what_never_ran(monkeypatch):
    notes = _investigate(monkeypatch, None, {"PACIFIC": "Confidence for Pacific: Medium. Not tested: promotion, supply."})
    assert notes[0]["capped"] == "checks_missing" and notes[0]["unrun_checks"] == ["promotion", "supply"]
    assert notes[0]["planned_checks"] == 5


def test_a_cap_the_team_reports_keeps_its_own_reason_and_still_counts_unrun_checks(monkeypatch):
    notes = _investigate(monkeypatch, "rounds", {"PACIFIC": "Confidence for Pacific: Low. Not tested: access."})
    assert notes[0]["capped"] == "rounds" and notes[0]["unrun_checks"] == ["access"]


def test_each_story_is_counted_and_the_first_cap_is_the_run_cap(monkeypatch):
    notes = _investigate(monkeypatch, None, {"PACIFIC": "Confidence for Pacific: High.",
                                             "SOUTHEAST": "Confidence for Southeast: Medium. Not tested: supply."})
    assert [n["capped"] for n in notes] == [None, "checks_missing"]
    assert sum(len(n["unrun_checks"]) for n in notes) == 1
    assert next((n["capped"] for n in notes if n["capped"]), None) == "checks_missing"  # what the envelope's `capped` takes


def test_the_scorers_read_the_trajectory():
    from eval.harness.scorers import checks_unrun, hit_cap

    closed_short = {"trajectory": {"capped": "checks_missing", "planned_checks": 10, "planned_checks_unrun": 2}}
    assert hit_cap(outputs=closed_short).value is True
    assert checks_unrun(outputs=closed_short).value == 2 and "2 of 10" in checks_unrun(outputs=closed_short).rationale
    assert checks_unrun(outputs={"trajectory": {"capped": None}}).value is None  # an older run recorded no count
