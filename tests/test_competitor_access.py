"""brief-010 FR-001a: a competitor's access change on a plan is permitted context, labelled competitive intelligence.

The plan cut is flagged, and its card built with the plan's own figures, when another product's formulary move on the
plan lines up with the brand's TRx there. The card's verdict and confidence come from the existing materiality rule
applied to the plan (`stages.plan_within_normal_range`): a plan inside its normal range is not credited, never forced
to "supported". No plan, territory or product id is named in the code under test; these tests name them as data."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "brand-briefing"))

from pharmagentics.tools import DEFAULT_DB, Registry, memo, splits, stages  # noqa: E402
from pharmagentics.tools.checks import access_events, competitor_access_events  # noqa: E402
from pharmagentics.tools.lag_checks import check_competitor_access  # noqa: E402
from pharmagentics.tools.registry import digits_outside_tokens  # noqa: E402

pytestmark = pytest.mark.skipif(not DEFAULT_DB.exists(), reason="build local/pharmagentics.duckdb first")

PLAN = "SYN_MID_ATLANTIC_MEDICARE_PART_D_1"
AUG_OCT = "Weeks of 2025-08-04 to 2025-10-27, Mid-Atlantic: What should I do, and who should I loop in?"
AUG_OCT_NATIONAL = "Weeks of 2025-08-04 to 2025-10-27: Where is the change concentrated?"
NOV_DEC = "Weeks of 2025-11-03 to 2025-12-15, Mid-Atlantic: Is the lift real, or was it access, a competitor or the season?"
SUMMER = {"first_week": "2025-08-04", "last_week": "2025-10-27", "comparison": {"kind": "custom", "start": "2025-06-02", "end": "2025-07-28"}}
LATE = {"first_week": "2025-11-03", "last_week": "2025-12-15", "comparison": {"kind": "custom", "start": "2025-06-02", "end": "2025-07-28"}}


def period(reg: Registry, question: str, brand: str, window: dict):
    return stages.resolve(reg, question, brand, definition={**window, "territories": "like_for_like", "measure": "trx",
                                                           "grain": ["national", "territory", "plan", "channel", "specialty"]})


@pytest.fixture
def reg():
    r = Registry()
    yield r
    r.close()


# the events -------------------------------------------------------------------------------------------------------

def test_a_competitors_formulary_move_is_an_event_for_the_other_brand_only(reg):
    weeks = ["2025-08-04", "2025-09-08", "2025-10-06"]
    [event] = [e for e in competitor_access_events(reg, "MID_ATLANTIC", weeks, brand_id="BXC") if e["plan"] == PLAN]
    assert event["month"] == "2025-08-01" and event["restricted"] and event["product"] == "BXA"
    assert not [e for e in access_events(reg, "MID_ATLANTIC", weeks, brand_id="BXC")]  # Lipidara's own tier did not move
    assert not [e for e in competitor_access_events(reg, "MID_ATLANTIC", weeks, brand_id="BXA") if e["plan"] == PLAN]  # its own move
    assert [e["month"] for e in access_events(reg, "MID_ATLANTIC", weeks, brand_id="BXA") if e["plan"] == PLAN] == ["2025-08-01"]


def test_a_products_first_coverage_is_market_entry_not_a_formulary_move(reg):
    """The launch brand's coverage starts on every plan in one month; that is read by the competitor check, not as an
    access change on each plan."""
    assert reg.scalar("select count(*) from raw.access_status_monthly where product_id = 'BXE' and month = date '2026-03-01' and covered = 1")
    for brand in ("BXA", "BXC"):
        assert competitor_access_events(reg, None, ["2026-03-02", "2026-03-09"], brand_id=brand) == []


def test_the_events_read_the_governed_access_table_for_any_plan(tmp_path):
    """Nothing names the plan: plant a tighter formulary position for another brand on a different plan and it is an event."""
    db = tmp_path / "release.duckdb"
    shutil.copy(DEFAULT_DB, db)
    other = "SYN_NEW_ENGLAND_COMMERCIAL_1"
    with duckdb.connect(str(db)) as con:
        con.execute("update raw.access_status_monthly set formulary_tier = formulary_tier + 1 "
                    f"where product_id = 'BXD' and plan_id = '{other}' and month >= date '2025-09-01'")
    r = Registry(db)
    try:
        events = competitor_access_events(r, "NEW_ENGLAND", ["2025-09-08"], brand_id="BXC")
        assert [(e["plan"], e["product"], e["restricted"]) for e in events] == [(other, "BXD", True)]
    finally:
        r.close()


# the check ---------------------------------------------------------------------------------------------------------

def test_the_check_labels_the_move_competitive_intelligence_and_reads_the_plans_own_range(reg):
    p = period(reg, AUG_OCT, "BXC", SUMMER)
    check = check_competitor_access(reg, "MID_ATLANTIC", p.weeks, p.baseline, plan=PLAN, brand_id="BXC")
    assert check.driver == "competitor" and "competitive intelligence" in check.text
    assert check.detail["product"] == "BXA" and check.detail["competitive_intelligence"]
    # the plan's 21% is inside its own normal range by the territory screen's rule, so no driver is credited
    assert stages.plan_within_normal_range(reg, "BXC", p.weeks, p.baseline, "MID_ATLANTIC", PLAN)
    assert check.verdict == stages.IN_RANGE and "no driver is credited" in check.text


def test_beyond_its_range_the_same_move_is_supported(reg, monkeypatch):
    monkeypatch.setattr(stages, "plan_within_normal_range", lambda *a, **k: False)
    p = period(reg, AUG_OCT, "BXC", SUMMER)
    check = check_competitor_access(reg, "MID_ATLANTIC", p.weeks, p.baseline, plan=PLAN, brand_id="BXC")
    assert check.verdict == "supported" and "Competitor: supported, as competitive intelligence" in check.text


def test_a_move_that_runs_the_wrong_way_is_no_support(reg):
    """Cardiovela eased on the plan in November, which would pull Lipidara down; the plan rose, so there is no check."""
    p = period(reg, NOV_DEC, "BXC", LATE)
    assert check_competitor_access(reg, "MID_ATLANTIC", p.weeks, p.baseline, plan=PLAN, brand_id="BXC") is None
    assert not stages.plan_within_normal_range(reg, "BXC", p.weeks, p.baseline, "MID_ATLANTIC", PLAN)  # beyond its range, still unflagged


def test_no_check_without_a_competitor_move_on_the_plan(reg):
    p = period(reg, AUG_OCT, "BXC", SUMMER)
    assert check_competitor_access(reg, "MID_ATLANTIC", p.weeks, p.baseline, plan="SYN_MID_ATLANTIC_COMMERCIAL_1", brand_id="BXC") is None


# the screen --------------------------------------------------------------------------------------------------------

def test_the_screen_flags_the_plan_for_a_competitors_move_and_not_for_its_own_access(reg):
    p = period(reg, AUG_OCT, "BXC", SUMMER)
    [cut] = splits.screen_cuts(reg, p, ["MID_ATLANTIC"])
    assert (cut["plan"], cut["cut"], cut["access"], cut["against"], cut["competitor"], cut["direction"]) == (PLAN, f"plan:{PLAN}", False, False, True, "up")


def test_cardiovelas_own_cuts_are_unchanged(reg):
    p = period(reg, AUG_OCT, "BXA", SUMMER)
    [cut] = splits.screen_cuts(reg, p, ["MID_ATLANTIC"])
    assert cut["access"] and not cut["competitor"]


def test_a_national_question_opens_the_plan_story_for_a_competitors_move(reg):
    p = period(reg, AUG_OCT_NATIONAL, "BXC", SUMMER)
    found, _ = stages.screen(reg, p)
    assert [(s["territory"], s["kind"], s["plan"], s.get("competitor")) for s in found] == [("MID_ATLANTIC", "plan", PLAN, True)]
    bxa_found, _ = stages.screen(reg, period(reg, AUG_OCT_NATIONAL, "BXA", SUMMER))
    assert all(not s.get("competitor") for s in bxa_found)


# the card ----------------------------------------------------------------------------------------------------------

def card_for(reg, question: str = AUG_OCT) -> memo.StoryBlock:
    p = period(reg, question, "BXC", SUMMER)
    [cut] = splits.screen_cuts(reg, p, ["MID_ATLANTIC"])
    return memo.cut_block(reg, p, cut, None)


def test_the_card_is_built_labelled_and_honest_about_the_plans_range(reg):
    block = card_for(reg)
    card = block.card
    assert card["cut"] == f"plan:{PLAN}" and card["territory"] == "MID_ATLANTIC" and card["direction"] == "up"
    assert card["drivers_supported"] == [] and "competitor" not in card["drivers_ruled_out"] and card["confidence"] == "Low"
    text = reg.render("\n".join(block.lines + block.detail))
    assert "Competitive intelligence: Cardiovela changed its formulary position on this plan, effective 2025-08-01" in text
    assert "not credited" in text and "197" in text and "162" in text  # the plan's own figures
    assert "surveillance" not in text.lower()
    assert not digits_outside_tokens("\n".join(block.lines + block.detail))


def test_beyond_its_range_the_card_names_the_competitor_driver(reg, monkeypatch):
    monkeypatch.setattr(stages, "plan_within_normal_range", lambda *a, **k: False)
    asked = card_for(reg)  # the question names Mid-Atlantic, which moved inside its own range: the existing rule credits nothing
    assert asked.card["drivers_supported"] == [] and "not credited" in " ".join(asked.detail)
    block = card_for(reg, AUG_OCT_NATIONAL)
    assert block.card["drivers_supported"] == ["competitor"] and block.card["confidence"] == "High"
    assert any(line.startswith("Competitive intelligence: Cardiovela changed") and line.endswith("2025-08-01.") for line in block.lines)
    assert not digits_outside_tokens("\n".join(block.lines + block.detail))


def test_cardiovelas_cut_card_text_is_untouched(reg):
    p = period(reg, AUG_OCT, "BXA", SUMMER)
    [cut] = splits.screen_cuts(reg, p, ["MID_ATLANTIC"])
    block = memo.cut_block(reg, p, cut, None)
    text = "\n".join(block.lines + block.detail)
    assert "competitive intelligence" not in text.lower()
    assert "Data, promotion, supply and competitor have no plan-level test" in text
