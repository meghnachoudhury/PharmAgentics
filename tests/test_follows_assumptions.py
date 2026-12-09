"""Assumptions first: every week a Briefing claim reads is a week the brief states.

The brief prints its period and comparison weeks (the Assumptions block, §2's scope line, chart captions); the driver
checks may also read one or two weeks earlier, which the Assumptions state as the tested lags. A claim whose SQL reads
any other week used a window the reader cannot see (mentor review 2026-11-20, item 2.1: a promotion verdict computed
on an unstated thirteen-week window that held a lapse). Runs the scripted engine on every Briefing golden case.
"""
from __future__ import annotations

import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DAY = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
SPAN = re.compile(r"(\d{4}-\d{2}-\d{2}) to (\d{4}-\d{2}-\d{2})")
LAUNCH = re.compile(r"launch(?:ed)?(?: on)? (\d{4}-\d{2}-\d{2})")
LAGS = (1, 2)  # memo.assumptions: "the checks evaluate the same week and delays of one and two weeks"
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "eight": 8, "thirteen": 13}


def _shift(day: str, weeks: int = 0, days: int = 0) -> str:
    return (date.fromisoformat(day) + timedelta(weeks=weeks, days=days)).isoformat()


def _mondays(start: str, end: str) -> set[str]:
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    return {(a + timedelta(weeks=i)).isoformat() for i in range((b - a).days // 7 + 1)}


def stated_weeks(text: str) -> set[str]:
    """The weeks a reader can see the brief uses: every printed date and every week inside a printed range, the tested
    lags before each, each week's last day (a publication cut-off), the weeks before a printed launch the brief names
    ("the four weeks before launch") and, when the brief says so, the same weeks a year earlier."""
    weeks = set(DAY.findall(text))
    for start, end in SPAN.findall(text):
        weeks |= _mondays(start, end)
    for launched in LAUNCH.findall(text):
        for n in (WORDS[m] for m in re.findall(r"\b(\w+) weeks before launch", text) if m in WORDS):
            weeks |= {_shift(launched, -i) for i in range(1, n + 1)}
    weeks |= {_shift(w, -lag) for w in weeks for lag in LAGS}
    if "a year earlier" in text or "last year" in text:
        weeks |= {_shift(w, -52) for w in weeks}
    return weeks | {_shift(w, days=6) for w in weeks}


def _release() -> tuple[str, str]:
    import duckdb
    from eval.harness.paths import DATABASE
    with duckdb.connect(str(DATABASE), read_only=True) as con:
        return con.execute("select min(week_start)::varchar, max(week_start)::varchar from raw.calendar").fetchone()


def unstated(envelope: dict) -> dict[str, set[str]]:
    """Claim tool -> the weeks of the release its SQL reads that the brief does not state. Dates outside the release
    are constants, not weeks read (promotion.lapses numbers weeks from 2000-01-03)."""
    allowed, (first, last) = stated_weeks(envelope["answer"]), _release()
    queries = {e["id"]: e for e in envelope.get("evidence", [])}
    out: dict[str, set[str]] = {}
    for claim in envelope.get("claims", []):
        ev = queries.get(claim.get("evidence_id"))
        if not ev:
            continue
        extra = {d for d in DAY.findall(ev.get("query") or "") if first <= d <= _shift(last, days=6) and d not in allowed}
        if extra:
            out.setdefault(ev.get("tool") or "?", set()).update(extra)
    return out


def credited_in_range(envelope: dict) -> dict[tuple, list[str]]:
    """Invariant I6 (Michael, 2026-11-27: assumptions apply to every question and brand): a territory the brief says moved
    within its normal range, on its stated comparison weeks, has no territory-level driver credited on its card or its
    plan cards. Access is a plan's own evidence and stays. Returns (territory, cut) -> drivers credited anyway."""
    from eval.harness.scorers import _cards
    from pharmagentics.tools.queries import TERRITORY_NAMES
    within = {t for t, name in TERRITORY_NAMES.items() if f"{name} moved within its normal range" in envelope["answer"]}
    out: dict[tuple, list[str]] = {}
    for card in _cards(envelope):
        if card.get("territory") in within:
            credited = [d for d in card.get("drivers_supported") or [] if d != "access"]
            if credited:
                out[(card["territory"], card.get("cut"))] = credited
    return out


def _cases():
    sys.path.insert(0, str(ROOT))
    from eval.harness.cases import load_cases
    return load_cases(lane="briefing", brand="all")  # Cardiovela's cases and Lipidara's (core-010)


@pytest.fixture(scope="module")
def scripted():
    from eval.harness.systems import BriefingScripted
    return BriefingScripted([])


@pytest.mark.parametrize("case", _cases(), ids=lambda c: f"{c.brand}-{c.story}")
def test_claims_read_only_stated_weeks(case, scripted):
    from eval.harness.systems import briefing_question, definition_option
    inputs = case.inputs()
    sent = briefing_question(inputs["question"], inputs.get("intent") or "brief")
    options = {"comparison": inputs["comparison"]} if inputs.get("comparison") else {}
    out = scripted.predict(sent, **options, **definition_option(scripted.predict, inputs.get("definition")), brand_id=case.brand)
    assert not unstated(out), f"{case.story} reads weeks the brief does not state: {unstated(out)}"
    assert not credited_in_range(out), f"{case.story} credits a driver inside a normal range: {credited_in_range(out)}"


def test_the_mentor_southeast_week():
    """2026-11-20 review 2.1: the week of Oct 5, 2026 in Southeast. The calls are compared over the stated weeks, the
    lapse behind the comparison is named, and §1 says the change is within Southeast's normal range."""
    sys.path.insert(0, str(ROOT / "agents" / "brand-briefing"))
    from briefing_baseline.pipeline import answer
    out = answer("Week of Oct 5, 2026 in Southeast: How did BXA do?")  # the date as the app prints it (review C-6)
    text = out["answer"]
    assert not unstated(out)
    # Stricter than `unstated` (the chart's printed range would cover a longer window): the calls read only the period
    # and the comparison weeks Sep 7-28, each up to two weeks earlier.
    allowed = {_shift(w, -lag) for w in _mondays("2026-09-07", "2026-10-05") for lag in (0, *LAGS)}
    queries = {e["id"]: e for e in out["evidence"]}
    read = {d for c in out["claims"] if (e := queries.get(c.get("evidence_id"))) and e.get("tool") == "lookup_promo"
            for d in DAY.findall(e.get("query") or "") if d > "2020-01-01"}
    assert read and read <= allowed, sorted(read - allowed)
    assert "reference weeks" not in text
    assert "The comparison weeks include 2026-09-07 (Labor Day week), a holiday week; it is kept." in text  # brief-011 I10
    # REV-1: within its normal range, so promotion is not credited; the lapse it recovered from is named as context.
    assert "Promotion: not credited. Southeast moved within its normal range" in text
    assert "Calls came back after the promotion lapse of 2026-08-03 to 2026-08-31." in text
    assert "no change to explain" in text and "Compared with territories without a promotion change" not in text
    assert not credited_in_range(out)
    assert "within its normal range; reported because the question asks about it" in text
    assert "Metacora's local share: 2026-07-06 to 2026-09-28." in text  # the competitor check's weeks, stated
    # Review C-13: Metacora's direction reads the stated comparison weeks, like the chart, not a window eight weeks back.
    assert "still growing" not in text and "week 31 since launch, share flat on the comparison weeks." in text


# brief-011 I7 and I8: the brief's behaviours are stated in its printed Assumptions, and the cards follow what is printed -----

def _brief(case, holiday: str | None = None) -> dict:
    key = (case.id, holiday)
    if key not in _briefs:
        _briefs[key] = _predict(case, holiday)
    return _briefs[key]


_briefs: dict[tuple, dict] = {}


def _predict(case, holiday: str | None = None) -> dict:
    from eval.harness.systems import BriefingScripted, briefing_question, definition_option
    scripted = BriefingScripted([])
    inputs = case.inputs()
    sent = briefing_question(inputs["question"], inputs.get("intent") or "brief")
    options = {"comparison": inputs["comparison"]} if inputs.get("comparison") else {}
    definition = inputs.get("definition")
    if holiday is not None:  # the selector under test, over the case's own definition
        definition = {**(definition or {}), "holiday_weeks": holiday}
    return scripted.predict(sent, **options, **definition_option(scripted.predict, definition), brand_id=case.brand)


def printed(envelope: dict) -> dict[str, str]:
    """The Assumptions block as printed: item label -> its text. The block is at most five items (brief-008 FR-004)."""
    text = envelope["answer"]
    items = []
    for line in text[text.index("Assumptions:"):].splitlines()[1:]:
        if not line.startswith("- "):
            break  # the block ends where the Method paragraph starts
        items.append(line[2:])
    assert len(items) <= 5, items
    return {item.split(":", 1)[0]: item for item in items}


def _period(case):
    from pharmagentics.tools import Registry, stages
    inputs = case.inputs()
    reg = Registry()
    try:
        from eval.harness.systems import briefing_question
        sent = briefing_question(inputs["question"], inputs.get("intent") or "brief")
        return stages.resolve(reg, sent, case.brand, definition=inputs.get("definition"))
    finally:
        reg.close()


def _plan_cards(envelope: dict):
    for section in envelope.get("sections") or []:
        card = section.get("card")
        if isinstance(card, dict) and str(card.get("cut") or "").startswith("plan:"):
            yield section, card


@pytest.mark.parametrize("case", _cases(), ids=lambda c: f"{c.brand}-{c.story}")
def test_a_competitors_formulary_move_is_stated_labelled_and_credited_only_beyond_the_range(case):
    """I7: a plan card opened by another product's formulary move is labelled competitive intelligence, the Assumptions'
    Drivers line states that move (product, plan, territory, month), and the card credits `competitor` only when the
    plan's own change is outside its normal range (`stages.plan_within_normal_range`, the rule I6 applies to a territory)."""
    from pharmagentics.tools import Registry, stages
    out = _brief(case)
    cards = [(s, c) for s, c in _plan_cards(out) if "Competitive intelligence:" in s["text"] or "competitor" in c.get("drivers_supported", [])]
    if not cards:  # a stated move may open no card: the plan's TRx did not move the way it predicts
        return
    drivers = printed(out)["Drivers"]
    assert "Competitive intelligence:" in drivers, f"{case.story}: a competitor-opened plan card, and the Assumptions do not state the move"
    p, reg = _period(case), Registry()
    try:
        for section, card in cards:
            line = next((l for l in section["text"].splitlines() if l.startswith("Competitive intelligence:")), None)
            assert line, f"{case.story}: {section['title']} credits competitor without a competitive intelligence line"
            month = DAY.search(line).group(1)
            assert month in drivers, f"{case.story}: the card's change effective {month} is not in the Assumptions"
            terr, plan = card["territory"], card["cut"][5:]
            inside = stages.plan_within_normal_range(reg, case.brand, p.weeks, p.baseline, terr, plan)
            assert ("competitor" in card["drivers_supported"]) == (not inside), \
                f"{case.story}: {section['title']} credits competitor={'competitor' in card['drivers_supported']} with the plan inside its range={inside}"
            assert inside == ("not credited as a driver" in line)
    finally:
        reg.close()


NATIONAL_DATA = re.compile(r"National data: (ruled out|not ruled out, (.+?) did not pass)")
HEADLINE = re.compile(r"Like for like on (\d+) of (\d+) territories")


@pytest.mark.parametrize("case", _cases(), ids=lambda c: f"{c.brand}-{c.story}")
def test_national_data_is_ruled_out_only_when_every_territory_passed(case):
    """I8: the national card lists `data` as ruled out only when the printed like-for-like line says every territory's feed
    passed the gate in every week compared, and the line agrees with the headline's count of territories."""
    out = _brief(case)
    line = printed(out)["Like for like"]
    said = NATIONAL_DATA.search(line)
    national = [c["drivers_ruled_out"] for s in out.get("sections") or [] if isinstance(c := s.get("card"), dict) and c.get("territory") == "NATIONAL"]
    listed = any("data" in ruled for ruled in national)
    if not said:
        assert not listed, f"{case.story}: data ruled out on a national card, and the Assumptions do not say so"
        return
    assert listed == (said.group(1) == "ruled out"), f"{case.story}: the national card and the printed line disagree: {national} / {said.group(0)}"
    headline = HEADLINE.search(out["answer"])
    if headline:
        passed, total = map(int, headline.groups())
        assert (passed == total) == (said.group(1) == "ruled out"), f"{case.story}: {headline.group(0)} against {said.group(0)}"
        if said.group(2):
            assert len(re.split(r", | and ", said.group(2))) == total - passed, f"{case.story}: {said.group(0)} against {headline.group(0)}"


# brief-011 I10: holiday weeks in the comparison are named (keep) or left out and named (leave_out) ---------------------

HOLIDAY_KEPT = re.compile(r"The comparison weeks include (.+?), (?:a holiday week|holiday weeks); (?:it is|they are) kept\.")
HOLIDAY_LEFT = re.compile(r"Left out of the comparison as holiday weeks: (.+?); the window is not extended\.")
HOLIDAY_ALL = re.compile(r"Every comparison week is a holiday week \((.+?)\), so they are kept\.")


def holiday_calendar() -> set[str]:
    """Holiday weeks by the calendar the period's own calendar mode reads: holiday_flag or plan_year_reset."""
    import duckdb
    from eval.harness.paths import DATABASE
    with duckdb.connect(str(DATABASE), read_only=True) as con:
        return {w for (w,) in con.execute("select week_start::varchar from raw.calendar where holiday_flag = 1 or plan_year_reset = 1").fetchall()}


def comparison_line(out: dict) -> str:
    return printed(out)["Comparison weeks"]


def stated_comparison(line: str) -> set[str]:
    """The comparison weeks the printed line states: a range, or a list of weeks (a hole left by a week left out)."""
    head = line.split(". Source:")[0]
    spans = SPAN.findall(head)
    if spans:
        return set().union(*(_mondays(a, b) for a, b in spans))
    return set(DAY.findall(head))


def named(sentence: re.Match | None) -> set[str]:
    return set(DAY.findall(sentence.group(1))) if sentence else set()


@pytest.mark.parametrize("case", _cases(), ids=lambda c: f"{c.brand}-{c.story}")
def test_the_comparison_line_names_each_holiday_week_it_holds(case):
    """I10, for both values of the selector, across every golden case of both brands: `keep` (the default) leaves the
    comparison as stated and names each holiday week in it; `leave_out` removes them, names each, and everything still
    reads only stated weeks (I1, I2). No brief names a holiday week that is not in its comparison."""
    holidays = holiday_calendar()
    kept, left = _brief(case, "keep"), _brief(case, "leave_out")
    default = _brief(case)
    assert default["answer"] == kept["answer"], f"{case.story}: the default is not `keep`"
    if "Comparison weeks" not in printed(kept):  # a Promotion review has its own lapse comparison, which the selector does not touch
        assert left["answer"] == kept["answer"], f"{case.story}: the selector changed a brief with no comparison weeks"
        return
    line = comparison_line(kept)
    in_comparison = stated_comparison(line)
    stated_holidays = in_comparison & holidays
    assert named(HOLIDAY_KEPT.search(line)) == stated_holidays, f"{case.story}: {line}"
    assert not HOLIDAY_LEFT.search(line) and not HOLIDAY_ALL.search(line)
    assert not unstated(kept), f"{case.story} reads weeks the brief does not state: {unstated(kept)}"
    left_line = comparison_line(left)
    after = stated_comparison(left_line)
    every = HOLIDAY_ALL.search(left_line)
    if not stated_holidays:
        assert after == in_comparison and not HOLIDAY_LEFT.search(left_line) and not every, f"{case.story}: nothing to leave out"
    elif after == in_comparison:  # no other week would remain: kept, and the line says so
        assert every and named(every) == stated_holidays and not HOLIDAY_LEFT.search(left_line), f"{case.story}: {left_line}"
    else:
        assert after == in_comparison - holidays and not (after & holidays), f"{case.story}: {left_line}"
        assert named(HOLIDAY_LEFT.search(left_line)) == stated_holidays and not HOLIDAY_KEPT.search(left_line) and not every
    screen = re.search(r"The material-change screen leaves out the holiday weeks (.+?)\.(?: |$)", left_line)
    if screen:  # the screen window's own holiday weeks: real holiday weeks, named
        assert named(screen) and named(screen) <= holidays, f"{case.story}: {left_line}"
    assert not unstated(left), f"{case.story} reads weeks the brief does not state under leave_out: {unstated(left)}"
    assert len(printed(left)) <= 5


def test_the_mentor_southeast_week_names_labor_day_week_and_leave_out_drops_it():
    sys.path.insert(0, str(ROOT / "agents" / "brand-briefing"))
    from briefing_baseline.pipeline import answer
    question = "Week of Oct 5, 2026 in Southeast: How did BXA do?"
    kept = answer(question)["answer"]
    assert "Comparison weeks: the four weeks before (2026-09-07 to 2026-09-28). Source: the brief's default rule." in kept
    assert "The comparison weeks include 2026-09-07 (Labor Day week), a holiday week; it is kept." in kept
    left = answer(question, definition={"holiday_weeks": "leave_out"})["answer"]
    assert "the three weeks before (2026-09-14 to 2026-09-28)" in left and "Left out of the comparison as holiday weeks: 2026-09-07 (Labor Day week); the window is not extended." in left
    assert "fewer weeks exist" not in left  # the release is long enough: the default rule asked for four weeks and one was left out


def test_the_default_definition_is_todays_and_the_selector_round_trips():
    from pharmagentics.tools.definition import Definition
    d = Definition()
    assert d.holiday_weeks == "keep" and d.is_pre_selected and Definition.pre_selected() == d
    assert d.to_json() == {"first_week": None, "last_week": None, "comparison": [], "territories": ["like_for_like"], "measure": ["trx"],
                           "grain": ["national", "territory", "plan", "channel", "specialty"], "relative_to": ["other_territories"],
                           "holiday_weeks": "keep"}
    left = Definition(holiday_weeks="leave_out")
    assert not left.is_pre_selected and Definition.model_validate(left.to_json()) == left
    assert Definition.model_validate({"holiday_weeks": ["leave_out"]}) == left and Definition.model_validate({"holiday_weeks": None}) == d
    for bad in ("drop", ["keep", "leave_out"], 1):
        with pytest.raises(ValueError):
            Definition.model_validate({"holiday_weeks": bad})
