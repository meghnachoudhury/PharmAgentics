"""brief-011 I11: a competitor gain that starts with the change is read from the competitor's own volume.

The competitor check reads Metacora's local share in the weeks before the period, because share inside the period rises
mechanically when the brand falls. A gain that starts with the change was invisible to it (planted events, core-012:
0 of 6 named). I11 adds one reading: Metacora's own weekly volume here, the period against the check's stated weeks, by
the territory screen's materiality rule, with the brand moving the other way. These tests plant each case on a copy of
the release; nothing here comes from the answer-key store."""
from __future__ import annotations

import shutil

import duckdb
import pytest

from pharmagentics.tools import DEFAULT_DB, Registry
from pharmagentics.tools.checks import check_competitor, competitor_assumption, competitor_volume_move, context_baseline
from pharmagentics.tools.registry import digits_outside_tokens

pytestmark = pytest.mark.skipif(not DEFAULT_DB.exists(), reason="build local/pharmagentics.duckdb first")

W = ["2026-09-14", "2026-09-21", "2026-09-28"]
REF = context_baseline(W, [])
HERE = "PACIFIC"
IN_W = "week_start in (" + ",".join(f"DATE '{w}'" for w in W) + ")"


def planted(tmp_path, *updates: str) -> Registry:
    db = tmp_path / "release.duckdb"
    shutil.copy(DEFAULT_DB, db)
    with duckdb.connect(str(db)) as con:
        for sql in updates:
            con.execute(f"update reporting.v_reportable_rx set trx = round(trx * {sql}")
    return Registry(db)


def test_untouched_data_credits_no_gain_in_the_period():
    reg = Registry()
    try:
        for brand in ("BXA", "BXC"):
            assert competitor_volume_move(reg, HERE, W, REF, brand) is None
            assert check_competitor(reg, HERE, W, REF, brand).verdict == "ruled_out"
    finally:
        reg.close()


def test_a_local_gain_against_the_brand_is_supported_and_says_it_reads_volume(tmp_path):
    reg = planted(tmp_path, f"1.6) where product_id = 'BXE' and territory_id = '{HERE}' and {IN_W}",
                  f"0.6) where product_id = 'BXA' and territory_id = '{HERE}' and {IN_W}")
    try:
        move = competitor_volume_move(reg, HERE, W, REF, "BXA")
        assert move is not None and move["change"] > 0 and HERE not in move["peers"]
        check = check_competitor(reg, HERE, W, REF, "BXA")
        assert check.verdict == "supported" and check.detail == {"in_period": True}
        assert "own volume, not its share" in check.text and "as an association" in check.text
        assert digits_outside_tokens(check.text.replace("BXA", "")) == []  # every figure is a claim (no digit from prose)
    finally:
        reg.close()


def test_the_brand_falling_alone_is_not_a_competitor_gain(tmp_path):
    """The trap the share rule avoids: the brand falls, the competitor's share rises, its volume does not."""
    reg = planted(tmp_path, f"0.6) where product_id = 'BXA' and territory_id = '{HERE}' and {IN_W}")
    try:
        assert competitor_volume_move(reg, HERE, W, REF, "BXA") is None
        assert check_competitor(reg, HERE, W, REF, "BXA").verdict == "ruled_out"
    finally:
        reg.close()


def test_a_national_ramp_is_not_a_local_story(tmp_path):
    reg = planted(tmp_path, f"1.6) where product_id = 'BXE' and {IN_W}",
                  f"0.8) where product_id = 'BXA' and territory_id = '{HERE}' and {IN_W}")
    try:
        assert competitor_volume_move(reg, HERE, W, REF, "BXA") is None
    finally:
        reg.close()


def test_a_gain_while_the_brand_also_rises_is_not_credited(tmp_path):
    reg = planted(tmp_path, f"1.6) where product_id = 'BXE' and territory_id = '{HERE}' and {IN_W}",
                  f"1.2) where product_id = 'BXA' and territory_id = '{HERE}' and {IN_W}")
    try:
        assert competitor_volume_move(reg, HERE, W, REF, "BXA") is None
    finally:
        reg.close()


def test_a_gain_beside_the_brands_own_supply_gap_is_its_effect_not_a_cause(tmp_path):
    """Pacific, week of 2026-06-08: the supply gap moved patients to Metacora. Supply is the cause; the rival's gain follows."""
    reg = Registry()
    try:
        week = ["2026-06-08"]
        ref = context_baseline(week, [])
        assert competitor_volume_move(reg, HERE, week, ref, "BXA") is not None  # the volume did move
        check = check_competitor(reg, HERE, week, ref, "BXA")
        assert check.verdict == "ruled_out" and check.detail["follows"] == "supply" and "follows BXA's own supply change" in check.text
    finally:
        reg.close()


def test_the_assumptions_state_the_reading():
    reg = Registry()
    try:
        line = competitor_assumption(reg, W, REF, exact=False)
        assert line.endswith("A gain inside the period is read from its own volume, not its share.")
    finally:
        reg.close()
