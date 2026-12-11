"""Extra checks after the rules investigate (advisor.py, the advisor experiment). Code runs every check; a check can
add a sentence or rule a driver out on a card, never accept one. No model and no network."""
from __future__ import annotations

import pytest

from pharmagentics.tools import DEFAULT_DB
from pharmagentics.tools.registry import digits_outside_tokens

from forecast_agent import advisor, answer

pytestmark = pytest.mark.skipif(not DEFAULT_DB.is_file(), reason="DuckDB not built; run the data loader")
PACIFIC_Q = "Weeks of 2026-06-01 to 2026-06-29, Pacific: What supports or contradicts each hypothesis?"
SOUTHEAST_Q = "Within two weeks of 2026-08-24: Which candidate drivers merit investigation first?"
NEW_ENGLAND_Q = "Week of 2026-05-04, New England: Is the deviation reliable, or a data issue?"


def advice(out: dict) -> str:
    return next((s["text"] for s in out["report"]["sections"] if s["id"] == "advice"), "")


def card(out: dict, territory: str) -> dict:
    return next(c for c in out["trajectory"]["cards"] if c["territory"] == territory)


def test_no_extra_checks_by_default():
    out = answer(PACIFIC_Q)
    assert advice(out) == "" and "advisor" not in out["trajectory"]
    assert "competitor" not in card(out, "PACIFIC")["drivers_ruled_out"]


def test_a_competitor_in_line_before_the_weeks_is_ruled_out_locally_but_stays_national():
    out = answer(PACIFIC_Q, advisor="all")
    assert "Metacora does not explain Pacific's own miss" in advice(out)
    assert "competitor" in card(out, "PACIFIC")["drivers_ruled_out"]
    assert card(out, "PACIFIC")["drivers_supported"] == ["supply"]
    assert "competitor" in card(out, "NATIONAL")["drivers_supported"]


def test_a_holiday_just_after_the_weeks_is_named():
    assert "Labor Day falls in the week of 2026-09-07, after these weeks" in advice(answer(SOUTHEAST_Q, advisor="all"))


def test_nearby_feed_flags_say_whether_the_actual_is_final():
    text = advice(answer(NEW_ENGLAND_Q, advisor="all"))
    assert "Great Lakes in the week of 2026-07-06" in text and "duplicate keys" in text
    assert "Mid-Atlantic in the week of 2026-04-06" in text and "its actual there is final" in text
    assert "Metacora" not in text  # attribution is withheld, so there is no local miss to explain


def test_owners_are_named_for_drivers_ruled_out():
    text = advice(answer(SOUTHEAST_Q, advisor="all"))
    assert "Market access: no payer access change for the brand appears anywhere in these weeks" in text


def test_extra_checks_add_no_digit_and_every_answer_number_is_still_claimed():
    for q in (PACIFIC_Q, SOUTHEAST_Q, NEW_ENGLAND_Q):
        out = answer(q, advisor="all")
        assert not digits_outside_tokens(advice(out))


def test_a_model_choice_outside_the_menu_is_dropped(monkeypatch):
    seen = {}

    def fake_choose(case, spec):
        seen["brief"] = advisor._brief(case)
        return ["holiday_nearby"], "a holiday may be nearby", 1

    monkeypatch.setattr(advisor, "choose", fake_choose)
    out = answer(SOUTHEAST_Q, advisor="model", advisor_model="anthropic:test")
    assert out["trajectory"]["advisor"] == {"by": "model", "chosen": ["holiday_nearby"], "llm_calls": 1}
    assert "Labor Day" in advice(out) and "Market access" not in advice(out)
    assert '"cards"' in seen["brief"]
