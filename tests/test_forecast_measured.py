"""A Forecast answer states every week its numbers read (fcst-002 FR-026; the brief's brief-011 I1, for Forecast).

"How this was measured" names the period, the weeks set aside, the bias window, each comparison's weeks and controls,
the share-loss weeks and the driver checks' comparison weeks. Every ISO date in an evidence item's SQL must be a date the
answer prints, or fall inside a range it prints ("A to B"). Scripted engine, both brands; no model.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agents" / "forecast-explanation"))
from forecast_agent import answer  # noqa: E402

from pharmagentics.api import views  # noqa: E402

QUESTIONS = [
    "Week of 2026-08-24: How much of the miss does each driver explain?",
    "Top 5 largest gaps in the last 3 months",
    "Mar to Sep 2026: What are the most plausible commercial drivers?",
    "Weeks of 2026-06-01 to 2026-06-29, Pacific: What supports or contradicts each hypothesis?",
    "Week of 2026-05-04, New England: Is the deviation reliable, or a data issue?",
    "Mar to Oct 2026: Should any forecast assumptions be reviewed?",
    "Where is the miss concentrated in July 2026?",
    "How confident are we about the miss in Q2 2026, and what is unexplained?",
    "What should be checked next for August 2026?",
    "Can every finding be verified for the week of 2026-09-14?",
    "A summary for leadership of September 2026",
]
CASES = [(q, "BXA") for q in QUESTIONS] + [(q.replace("2026", "2025"), "BXC") for q in QUESTIONS]


def unstated(out: dict) -> dict[str, set[str]]:
    """Dates a number's SQL reads that the answer does not print, by the tools that read them."""
    text = out["answer"]
    singles = set(re.findall(r"\d{4}-\d{2}-\d{2}", text))
    ranges = re.findall(r"(\d{4}-\d{2}-\d{2}) to (\d{4}-\d{2}-\d{2})", text)
    bad: dict[str, set[str]] = {}
    for e in out["evidence"]:
        for d in set(re.findall(r"DATE '(\d{4}-\d{2}-\d{2})'", e["query"])):
            if d not in singles and not any(a <= d <= b for a, b in ranges):
                bad.setdefault(d, set()).add(e["tool"])
    return bad


@pytest.mark.parametrize("question,brand", CASES)
def test_every_week_a_number_reads_is_stated(question, brand):
    out = answer(question, brand=brand)
    assert not unstated(out), unstated(out)
    if out["report"]["usable_weeks"]:  # an answer whose every week is provisional pauses: it measures nothing
        assert any(s["id"] == "measured" for s in out["report"]["sections"])


def test_the_pacific_answer_names_its_windows():
    """The case that found the gaps: the share-loss weeks before the launch, the weeks before the episode, the
    week after it, and the comparison weeks of the driver checks (a promotion episode outside the period too)."""
    out = answer(QUESTIONS[3], brand="BXA")
    text = next(s["text"] for s in out["report"]["sections"] if s["id"] == "measured")
    for piece in ("the four weeks before the launch (2026-02-02 to 2026-02-23)",
                  "in the weeks before the episode (2026-04-06 to 2026-05-25)", "in the week after it ended (2026-07-06)",
                  "thirteen weeks before the period (2026-03-02 to 2026-05-25)", "from 2024-10-14 to 2026-02-23"):
        assert piece in text
    # The usual call level an episode is set against is named too (the median week of the release)
    assert "against a usual" in (other := answer(QUESTIONS[0], brand="BXA")["answer"])
    assert "(the median week of the release)" in other


def test_leaders_read_how_it_was_measured():
    out = answer(QUESTIONS[0], brand="BXA")
    shown = views.forecast_leadership(out)["report"]["sections"]
    assert [s["title"] for s in shown if s["id"] == "measured"] == ["How this was measured"]
