"""Clean comparison groups, final-week trends and the structured verdict cards (2026-12-11).

A control territory has no episode of its own anywhere in the comparison window, whatever territory the question
names; a national trend leaves provisional actuals out; and the investigation's verdicts come out as one card per
territory for `finding_recall`. No model and no network."""
from __future__ import annotations

import pytest

from pharmagentics.tools import DEFAULT_DB, Registry

from forecast_agent import answer
from forecast_agent import sql as S
from forecast_agent.engine import Case
from forecast_agent.policy import run_rules
from forecast_agent.scope import parse_scope

pytestmark = pytest.mark.skipif(not DEFAULT_DB.is_file(), reason="DuckDB not built; run the data loader")
FIRST, LATEST = "2024-10-14", "2026-10-05"
SOUTH_CENTRAL_Q = "Weeks of 2026-08-31 to 2026-09-28, South Central: What portion remains unexplained?"


def case(question: str) -> Case:
    return Case(Registry(DEFAULT_DB), parse_scope(question, FIRST, LATEST))


def test_a_territory_with_its_own_episode_is_not_a_peer_even_when_the_question_names_another():
    c = case(SOUTH_CENTRAL_Q)
    assert "SOUTHEAST" in c.with_own_episode(c.usable, "SOUTH_CENTRAL")  # its coverage gap runs to 2026-08-31
    assert "SOUTHEAST" not in c.peers("SOUTH_CENTRAL", c.usable)
    row = next(r for r in c.screen() if r["territory"] == "SOUTH_CENTRAL")
    assert row["beyond_peers"] == -325


def test_the_answer_names_the_territory_it_left_out():
    text = answer(SOUTH_CENTRAL_Q)["answer"]
    assert "Southeast left out" in text


def test_peers_fall_back_to_all_others_when_fewer_than_four_are_clean():
    c = case(SOUTH_CENTRAL_Q)
    c.dropped = ["NEW_ENGLAND", "MID_ATLANTIC", "GREAT_LAKES"]
    assert len(c.peers("SOUTH_CENTRAL", c.usable)) == 7


def test_the_national_trend_leaves_provisional_weeks_out():
    reg = Registry(DEFAULT_DB)
    try:
        final = reg.scalar(S.monthly_national_pct("2026-07-06", "2026-08-31"))
        held = [w for (w,) in reg.rows(S.provisional_national_weeks("2026-07-06", "2026-08-31"))]
    finally:
        reg.close()
    assert round(final, 1) == -14.3 and held == ["2026-07-06"]


def test_cards_hold_each_territory_verdict():
    c = case(SOUTH_CENTRAL_Q)
    run_rules(c)
    cards = {x["territory"]: x for x in c.cards()}
    sc = cards["SOUTH_CENTRAL"]
    assert sc["direction"] == "down" and sc["drivers_supported"] == []
    assert {"promotion", "supply", "access", "data"} <= set(sc["drivers_ruled_out"])
    assert "competitor" in cards["NATIONAL"]["drivers_supported"]


def test_an_abstained_case_has_no_cards():
    c = case("Week of 2026-05-04, New England: Is the deviation reliable, or a data issue?")
    run_rules(c, "code")
    assert c.cards() == []


# ---- a question with no period is asked back, not guessed (2026-12-11) ------------------------------------------
NO_PERIOD_Q = "Are contributions supported by suitable comparisons?"


def test_a_question_with_no_period_is_flagged_on_the_scope_card():
    from forecast_agent.scope import confident, parse_scope as parse

    sc = parse(NO_PERIOD_Q, FIRST, LATEST)
    assert sc.needs_period and sc.card()["needs_period"]
    assert not confident(NO_PERIOD_Q, sc)  # a model may read it, but the analyst still chooses the weeks
    assert not parse("Week of 2026-08-24: How much of the miss does each driver explain?", FIRST, LATEST).needs_period


def test_asked_with_no_period_and_no_confirmed_scope_nothing_is_investigated():
    out = answer(NO_PERIOD_Q)
    assert out["abstained"] and out["trajectory"]["clarify"] == "period" and out["claims"] == []
    assert "names no period" in out["answer"]


def test_weeks_confirmed_on_the_scope_card_run_as_usual():
    out = answer(NO_PERIOD_Q, weeks=["2026-06-01", "2026-06-08"])
    assert not out.get("abstained") and out["claims"]


@pytest.mark.parametrize("question,first,last", [
    ("How confident are we about the miss in Q2 2026, and what is unexplained?", "2026-04-06", "2026-06-29"),
    ("Where was the miss in Q4 2025?", "2025-10-06", "2025-12-29"),
    ("Drivers in Q3 of 2026", "2026-07-06", "2026-09-28"),
])
def test_the_rules_read_a_quarter_instead_of_asking_or_guessing(question, first, last):
    from forecast_agent.scope import parse_scope as parse

    sc = parse(question, FIRST, LATEST)
    assert not sc.needs_period and sc.weeks[0] == first and sc.weeks[-1] == last and len(sc.weeks) == 13


def test_the_ask_back_report_has_the_fields_of_any_abstained_report():
    report = answer(NO_PERIOD_Q)["report"]
    assert report["usable_weeks"] == [] and report["sections"] == [] and report["abstained"]
