"""core-011 FR-022: key facts at three levels. A: the number is anywhere in the answer. B: it is in text the reader sees
and its direction agrees. C: B, and it sits in the fact's own territory (sentence, table row or story card)."""
import pytest

from eval.harness.cases import Fact, derive_territory, fact_territory
from eval.harness.scorers import (KIND, REPORT_ONLY, count_words, key_fact_levels, key_fact_recall,
                                  key_fact_recall_anywhere, key_fact_recall_visible)
from eval.harness.visible import anchored, occurrences, segments, visible_pieces


def fact(id, value, territory=None, **kw):
    return {"id": id, "value": value, "tolerance": None, "exact": None, "percent": None, "territory": territory, **kw}


def memo(*sections, answer=None):
    sections = [{"number": str(i), "title": "t", "text": "", **s} for i, s in enumerate(sections, 1)]
    shown = " ".join(p.text for p in visible_pieces(sections))
    body = answer if answer is not None else shown + " " + " ".join(s.get("detail", "") for s in sections)
    return {"system": "t", "answer": body, "sections": sections}


def levels(out, *facts):
    r = key_fact_levels(out, {"key_facts": list(facts)})
    return {lv: r.stated(lv) for lv in ("anywhere", "visible", "anchored")}, r


# --- A and B: folded detail is not visible -----------------------------------------------------------------------

def test_a_number_only_in_folded_detail_is_a_but_not_b_or_c():
    out = memo({"text": "TRx moved.", "detail": "Southeast: 793 TRx a week."})
    got, r = levels(out, fact("t", 793, "SOUTHEAST"))
    assert got == {"anywhere": 1, "visible": 0, "anchored": 0}
    assert r.notes["folded"] == ["t"] and "only in folded detail" in r.rationale("anchored")


def test_a_visible_number_is_met_at_every_level_and_the_rationale_ends_with_the_missing_ids():
    out = memo({"text": "Southeast had 793 TRx a week."})
    got, r = levels(out, fact("t", 793, "SOUTHEAST"), fact("u", 481, "SOUTHEAST"))
    assert got == {"anywhere": 1, "visible": 1, "anchored": 1}
    assert r.rationale("anchored").endswith("missing: u") and r.rationale("anchored").startswith("1 of 2 must-state facts stated")


# --- B: direction -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, met", [
    ("TRx was down 12.4% on the comparison weeks.", True),
    ("TRx fell 12.4% on the comparison weeks.", True),
    ("A 12.4% drop on the comparison weeks.", True),
    ("TRx changed by -12.4% on the comparison weeks.", True),
    ("TRx changed by −12.4% on the comparison weeks.", True),
    ("TRx was up 12.4% on the comparison weeks.", False),
    ("TRx rose 12.4% on the comparison weeks.", False),
    ("TRx changed by +12.4% on the comparison weeks.", False),
    ("A 12.4% increase on the comparison weeks.", False),
    ("TRx moved 12.4% on the comparison weeks.", True),  # no direction in the text: counted as matching
])
def test_a_negative_fact_needs_its_direction(text, met):
    got, r = levels(memo({"text": text}), fact("pct", -12.4, "NATIONAL"))
    assert got["anywhere"] == 1 and got["visible"] == int(met) and got["anchored"] == int(met)
    if "moved" in text:
        assert r.notes["unclear"] == ["pct"] and "direction not stated, counted as matching" in r.rationale("visible")
    if not met:
        assert r.notes["direction"] == ["pct"]


def test_a_positive_change_must_not_be_stated_as_a_fall_and_a_share_ignores_words():
    assert levels(memo({"text": "Down 12.4% on the weeks before."}), fact("pct_change", 12.4, "NATIONAL"))[0]["visible"] == 0
    assert levels(memo({"text": "Up 12.4% on the weeks before."}), fact("pct_change", 12.4, "NATIONAL"))[0]["visible"] == 1
    # BXA held 31%, down from 35%: "down" does not describe the share fact; only an explicit minus sign would
    assert levels(memo({"text": "BXA held 31%, down from 35%."}), fact("bxa_share_pct", 31, "NATIONAL"))[0]["visible"] == 1
    assert levels(memo({"text": "BXA share moved -31%."}), fact("bxa_share_pct", 31, "NATIONAL"))[0]["visible"] == 0


def test_the_closest_word_decides_and_another_number_ends_the_search():
    text = "Mountain fell most (down 14%) and Southeast rose most (up 20%)."
    assert [o.word for o in occurrences(text)] == ["down", "up"]
    assert occurrences("TRx fell from 84 to 69 a week.")[1].word is None  # "fell" belongs to the number before 69


def test_a_bracketed_percent_takes_the_direction_of_the_amount_before_it():
    assert occurrences("Restated, now 742, up 50 TRx (7.2%).")[-1].word == "up"
    assert occurrences("Restated, now 742, down 50 TRx (7.2%).")[-1].word == "down"
    assert occurrences("Restated to 742 TRx (7.2%).")[-1].word is None


def test_a_tile_direction_reads_as_the_tile_shows_it():
    tile = {"label": "Change on the comparison weeks", "value": "7.0%", "detail": "like for like", "direction": "up"}
    out = memo({"kpis": [tile]})
    assert levels(out, fact("like_change_pct", 7.0, "NATIONAL"))[0]["anchored"] == 1
    assert levels(out, fact("like_change_pct", -7.0, "NATIONAL"))[0]["visible"] == 0


# --- C: territory -------------------------------------------------------------------------------------------------

def test_a_sentence_must_name_the_territory():
    out = memo({"text": "Pacific had 464 TRx a week.\nGreat Lakes had 503 TRx a week."})
    assert levels(out, fact("p", 464, "PACIFIC"))[0]["anchored"] == 1
    got, r = levels(out, fact("p", 503, "PACIFIC"))
    assert got["visible"] == 1 and got["anchored"] == 0 and r.notes["place"] == ["p"]
    assert "not in its territory's sentence, row or card" in r.rationale("anchored")


def test_a_story_card_anchors_its_territory_without_naming_it():
    card = {"territory": "PACIFIC", "headline": "Fill rate fell to 0.69 in June.", "direction": "down"}
    out = memo({"number": "3.1", "card": card})
    assert levels(out, fact("fill", 0.69, "PACIFIC"))[0]["anchored"] == 1
    assert levels(out, fact("fill", 0.69, "SOUTHEAST"))[0]["anchored"] == 0
    assert levels(out, fact("fill", 0.69, "NATIONAL"))[0]["anchored"] == 0  # a national fact is not a territory card's


def test_a_table_row_anchors_its_territory():
    table = {"columns": ["Territory", "BXA TRx"], "rows": [{"cells": ["Great Lakes", "715"]}, {"cells": ["Mid-Atlantic", "757"]}]}
    out = memo({"territory_table": table})
    assert levels(out, fact("gl", 715, "GREAT_LAKES"))[0]["anchored"] == 1
    assert levels(out, fact("gl", 715, "MID_ATLANTIC"))[0]["anchored"] == 0
    assert levels(out, fact("gl", 715, "NATIONAL"))[0]["anchored"] == 0


def test_a_national_fact_needs_a_block_that_is_national():
    loose = memo({"text": "Like for like, BXA TRx averaged 4,891 a week."})
    named = memo({"text": "Southeast averaged 4,891 a week."})
    national_card = memo({"number": "3.3", "card": {"territory": "NATIONAL", "headline": "Metacora holds 15% of the basket."}})
    assert levels(loose, fact("n", 4891, "NATIONAL"))[0]["anchored"] == 1
    assert levels(named, fact("n", 4891, "NATIONAL"))[0]["anchored"] == 0
    assert levels(national_card, fact("m", 15, "NATIONAL"))[0]["anchored"] == 1


def test_a_fact_with_no_known_territory_is_checked_at_level_b_only_and_says_so():
    out = memo({"text": "Southeast rose 20%, while the other territories were up 4.8%."})
    got, r = levels(out, fact("other_change_pct", 4.8, None))
    assert got == {"anywhere": 1, "visible": 1, "anchored": 1} and r.notes["unanchored"] == ["other_change_pct"]
    assert levels(out, fact("other_change_pct", 4.8, "ANY"))[1].notes["unanchored"] == ["other_change_pct"]


def test_the_follow_up_answer_is_visible_text():
    out = memo({"text": "Pacific is covered."})
    out["follow_up_answer"] = "Pacific fill rate was 0.69."
    out["answer"] += " " + out["follow_up_answer"]
    assert levels(out, fact("fill", 0.69, "PACIFIC"))[0]["anchored"] == 1


# --- fallback and the scorers -------------------------------------------------------------------------------------

def test_without_sections_all_three_levels_are_the_answer_text_and_the_rationale_says_so():
    out = {"system": "t", "answer": "Southeast had 793 TRx a week."}
    got, r = levels(out, fact("t", 793, "PACIFIC"), fact("u", 1111, "PACIFIC"))
    assert got == {"anywhere": 1, "visible": 1, "anchored": 1}
    assert "no sections: scored on the answer text, as level A" in r.rationale("anchored")
    for scorer in (key_fact_recall, key_fact_recall_visible, key_fact_recall_anywhere):
        fb = scorer(outputs=out, expectations={"key_facts": [fact("t", 793, "PACIFIC")]})
        assert fb.value == 1.0 and "no sections" in fb.rationale


def test_the_three_scorers_report_their_own_level():
    out = memo({"text": "Southeast had 793 TRx a week.", "detail": "Pacific: 464 TRx. Great Lakes: 503 TRx."})
    facts = [fact("a", 793, "SOUTHEAST"), fact("b", 464, "PACIFIC"), fact("c", 503, "PACIFIC")]
    ex = {"key_facts": facts}
    assert key_fact_recall_anywhere(outputs=out, expectations=ex).value == 1.0
    assert key_fact_recall_visible(outputs=out, expectations=ex).value == 0.3333
    assert key_fact_recall(outputs=out, expectations=ex).value == 0.3333
    assert key_fact_recall(outputs=out, expectations={"key_facts": []}).value is None
    assert {"key_fact_recall", "key_fact_recall_visible", "key_fact_recall_anywhere"} <= {s.name for s in REPORT_ONLY}
    assert all(KIND[n] == "code" for n in ("key_fact_recall", "key_fact_recall_visible", "key_fact_recall_anywhere"))


def test_visible_is_what_brief_words_counts():
    sections = [{"number": "1", "text": "Four words in text.", "prose": "Two words.", "detail": "folded words never counted",
                 "kpis": [{"label": "Label words never counted", "direction": "up", "value": "7.0%", "detail": "like for like"}],
                 "chart": {"caption": "A caption here.", "explanation": "An explanation here."},
                 "territory_table": {"rows": [{"cells": ["Great Lakes", "715"]}]}},
                {"number": "3.1", "text": "", "card": {"territory": "PACIFIC", "headline": "A headline of five words."}}]
    assert count_words(sections) == 4 + 2 + 1 + 3 + 3 + 3 + 2 + 1 + 5
    assert "folded" not in " ".join(p.text for p in visible_pieces(sections))
    assert anchored(next(g for g in segments(sections) if g.text.startswith("A headline")), "PACIFIC")


# --- the fact's territory -----------------------------------------------------------------------------------------

def test_territory_is_derived_from_the_sql_when_that_is_safe():
    assert derive_territory("select sum(trx) from t where territory_id = 'PACIFIC' and product_id = 'BXA'") == "PACIFIC"
    assert derive_territory("select sum(trx) from t where product_id = 'BXA' and week_start = DATE '2026-07-06'") == "NATIONAL"
    assert derive_territory("select 1 from t where plan_id = 'SYN_MID_ATLANTIC_MEDICARE_PART_D_1'") == "MID_ATLANTIC"
    assert derive_territory("select 1 from t where territory_id <> 'SOUTH_CENTRAL'") is None
    assert derive_territory("select 1 from t where territory_id not in ('MID_ATLANTIC')") is None
    assert derive_territory("select 1 from t where territory_id in ('PACIFIC', 'MOUNTAIN')") is None
    assert derive_territory("select 1 from t where territory_id in ('PACIFIC')") == "PACIFIC"


def fact_model(**kw):
    base = {"id": "x", "value": 1, "sql": "select 1 where territory_id = 'PACIFIC'", "role": "must"}
    return Fact(**{**base, **kw})


def test_an_explicit_territory_wins_and_an_id_that_says_national_over_a_territory_sql_is_not_guessed():
    assert fact_territory(fact_model()) == ("PACIFIC", "derived")
    assert fact_territory(fact_model(territory="NATIONAL")) == ("NATIONAL", "explicit")
    assert fact_territory(fact_model(territory="ANY")) == ("ANY", "explicit")
    assert fact_territory(fact_model(id="national_projected_trx")) == (None, None)
    with pytest.raises(ValueError):
        fact_model(territory="ATLANTIS")
