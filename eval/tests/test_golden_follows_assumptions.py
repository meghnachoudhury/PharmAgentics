"""The golden set follows the same assumptions as the briefs (brief-011 I6, I7 and I9; core-011).

Two rules, checked for every case of both brands from the governed views and the engine's own range rule, never from a
system's answer:

1. No expected finding credits a driver for a territory (or a plan) that is inside its normal range on the case's own
   comparison weeks. A territory-level driver (promotion, competitor, supply, data) is the rule's; access keeps its
   verdict, because its evidence is a plan's own TRx (brief-011 I6). A plan cut is read with the territory screen's
   materiality rule applied to the plan (`stages.plan_within_normal_range`, brief-011 I7).
2. Promotion is listed as ruled out only where the engine's promotion check calls it `ruled_out` for that territory on
   those weeks, a channel that moved with TRx not following. Where no channel moved it is `not_testable`, which is in
   neither list (Michael, 2026-11-27).

What this test does not compute, on purpose: a NATIONAL finding has no territory range, and the national card's ruled-out
list is a rule over every story territory's checks (FR-006c), so a national finding is not read here (an approximation
would only restate the engine). A withheld territory, or one the feed gate leaves out of the like-for-like set, has no
range on those weeks and is not read either.

Labels are not edited to make this pass. `KNOWN` lists every case that fails, with the numbers, for Michael to rule on;
each is an expected failure (strict), so a label that changes, or a rule that starts to agree, fails the test until the
table is updated.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from eval.harness.cases import load_cases
from eval.harness.paths import DATABASE
from eval.harness.systems import briefing_question

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "agents" / "brand-briefing"))

pytestmark = pytest.mark.skipif(not DATABASE.exists(), reason="build local/pharmagentics.duckdb first")

TERRITORY_DRIVERS = ("promotion", "competitor", "supply", "data")

# (case story, finding id) -> why it fails, with the numbers. Filled from a run of `violations` on 2026-12-08.
KNOWN: dict[tuple[str, str], str] = {}


def _cases():
    return [c for c in load_cases(lane="briefing", brand="all") if c.findings and c.intent != "promotion_review"]


def violations(case) -> tuple[list[tuple[str, str]], list[str]]:
    """((finding id, reason with numbers) for each finding that breaks a rule, notes on what could not be read)."""
    from pharmagentics.tools import Registry, stages
    from pharmagentics.tools.lag_checks import check_promotion

    inputs = case.inputs()
    sent = briefing_question(inputs["question"], inputs.get("intent") or "brief")
    found, notes = [], []
    reg = Registry()
    try:
        p = stages.resolve(reg, sent, case.brand, definition=inputs.get("definition"))
        if not (p.weeks and p.baseline):
            return found, ["no comparison weeks"]
        details: dict = {}
        stages.screen(reg, p, details)
        for f in case.findings:
            t, cut = (f.territory or "").upper(), f.cut
            if t == "NATIONAL" or f.withheld:
                continue
            if f.measure == "restated_figure":  # a data-record note about one restated figure, not a change with a range
                continue
            if t not in p.ok:
                notes.append(f"{f.id}: {t} is not like for like on these weeks")
                continue
            credited = [d for d in f.drivers_supported if d in TERRITORY_DRIVERS]
            if credited:
                if cut and cut.startswith("plan:"):
                    inside = stages.plan_within_normal_range(reg, case.brand, p.weeks, p.baseline, t, cut[5:])
                    what = f"plan {cut[5:]}"
                else:
                    d = details.get(t)
                    if d is None:
                        notes.append(f"{f.id}: {t} was not screened")
                        continue
                    inside = not (abs(d["change"]) >= d["threshold"] and abs(d["gap"]) >= stages.MATERIAL_GAP)  # the screen's own rule
                    what = (f"{t} change {100 * d['change']:+.1f}% against threshold {100 * d['threshold']:.1f}% and gap "
                            f"{100 * d['gap']:+.1f} points (needs {100 * stages.MATERIAL_GAP:.0f})")
                if inside:
                    found.append((f.id, f"credits {', '.join(credited)} for {what}, inside its normal range"))
            if "promotion" in f.drivers_ruled_out:
                check = check_promotion(reg.scratch(), t, p.weeks, p.baseline, case.brand, use_selected_baseline=p.comparison is not None)
                if check.verdict != "ruled_out":
                    found.append((f.id, f"lists promotion as ruled out, the engine's check for {t} says {check.verdict}: "
                                        + check.text.split(". ")[0]))
    finally:
        reg.close()
    return found, notes


@pytest.mark.parametrize("case", _cases(), ids=lambda c: f"{c.brand}-{c.story}")
def test_the_expected_findings_follow_the_assumptions(case):
    found, _notes = violations(case)
    got = {(case.story, fid): why for fid, why in found}
    expected = {k: v for k, v in KNOWN.items() if k[0] == case.story}
    assert set(got) == set(expected), f"{case.story}: found {got}, the table lists {expected}"
    if got:
        pytest.xfail("; ".join(f"{fid}: {why}" for (_, fid), why in got.items()))


def _planted(story: str, **changes):
    case = next(c for c in load_cases(lane="briefing", brand="all") if c.story == story)
    finding = case.findings[0].model_copy(update=changes)
    return case.model_copy(update={"findings": [finding]})


def test_the_check_catches_a_driver_credited_inside_the_normal_range():
    """Planted: Mid-Atlantic's rise on BXC-P3-Q5 is inside its range, so a credited competitor is a violation."""
    found, _ = violations(_planted("BXC-P3-Q5", drivers_supported=["competitor"]))
    assert [fid for fid, _ in found] == ["mid_atlantic_within_range"] and "inside its normal range" in found[0][1]


def test_the_check_catches_promotion_ruled_out_where_no_channel_moved():
    """Planted: promotion held level in Southeast in REV-1's week (not testable), so listing it ruled out is a violation."""
    found, _ = violations(_planted("REV-1", drivers_ruled_out=["promotion"]))
    assert found and "promotion as ruled out" in found[0][1]


def test_a_driver_beyond_the_range_is_not_a_violation():
    found, _ = violations(_planted("P3-Q3"))  # Pacific's supply shortfall: beyond its range
    assert found == []
