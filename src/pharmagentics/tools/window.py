"""Turn a question into the weeks and territory it asks about. Rule-based: no model. Shared by both lanes."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .queries import TERRITORY_NAMES, iso, mondays, shift

_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_SPAN = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*(?: to (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*)? (\d{4})\b")
_MONTH = r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?"
_MDY = re.compile(rf"\b{_MONTH} (\d{{1,2}})(?:st|nd|rd|th)?,? (\d{{4}})\b", re.I)  # Aug 24, 2026 / August 24th 2026
_DMY = re.compile(rf"\b(\d{{1,2}}) {_MONTH},? (\d{{4}})\b", re.I)  # 24 Aug 2026
_SLASH = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")  # 8/24/2026, month first (US)
# A range whose year is written once, at the end: "July 6 to August 31, 2026", "Jul 6 - Aug 31 2026". The first date
# takes the second's year (the year before when its month comes later, as in "Dec 28 to Jan 4, 2027").
_MD_RANGE = re.compile(rf"\b{_MONTH} (\d{{1,2}})(?:st|nd|rd|th)?(\s*(?:to|through|until|-|–|—)\s*){_MONTH} (\d{{1,2}})(?:st|nd|rd|th)?,? (\d{{4}})\b", re.I)
_PROMOTION = re.compile(
    r"\b(?:campaigns?|promotions?|promotional|reach(?:ed|ing)?|respond(?:ed|ing)?|response|"
    r"lift|spend|next dollar|return on investment|ROI)\b", re.I
)


class Comparison(BaseModel):
    """An analyst's explicit comparison choice, independent of the question text."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["previous", "last_year", "custom", "pre_launch"]  # pre_launch: the four weeks before Metacora launched
    weeks: int | None = Field(default=None, strict=True, ge=1, le=13)
    start: date | None = None
    end: date | None = None

    @model_validator(mode="after")
    def check_fields(self):
        if self.kind == "custom":
            if self.weeks is not None or self.start is None or self.end is None:
                raise ValueError("Custom comparison needs a start and end week.")
            if self.start.weekday() or self.end.weekday() or self.start > self.end:
                raise ValueError("Custom comparison needs ordered Monday reporting weeks.")
        elif self.start is not None or self.end is not None or (self.weeks is None) != (self.kind in ("last_year", "pre_launch")):
            raise ValueError("Previous comparison needs a week count. Last year and pre-launch take no extra fields.")
        return self


PRE_LAUNCH_WEEKS = 4


def comparison_weeks(choice: Comparison, requested: list[str], available: set[str], launch: str | None = None) -> list[str]:
    """The comparison weeks of an explicit choice. `launch` is the competitor's launch week from the data, needed only for
    the pre-launch comparison (the four weeks before it)."""
    if not requested:
        raise ValueError("Choose a reporting window inside the release before setting its comparison.")
    if choice.kind == "pre_launch":
        if launch is None:
            raise ValueError("No competitor launch is recorded in the release, so there are no pre-launch weeks to compare with.")
        if requested[0] < launch:
            raise ValueError(f"The pre-launch comparison needs a period that starts on or after the competitor launch ({launch}).")
        weeks = [shift(launch, -i) for i in range(PRE_LAUNCH_WEEKS, 0, -1)]
    elif choice.kind == "last_year":
        weeks = [shift(w, -52) for w in requested]
    elif choice.kind == "previous":
        weeks = [shift(requested[0], -i) for i in range(choice.weeks, 0, -1)]
    else:
        weeks = mondays(choice.start.isoformat(), choice.end.isoformat())
    if weeks[-1] >= requested[0]:
        raise ValueError("The comparison must end before the reporting window starts.")
    if any(w not in available for w in weeks):
        raise ValueError("The selected comparison is outside the data release. Select another or use the default.")
    return weeks


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _as_iso(year: int, month: int, day: int, written: str) -> str:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return written  # not a real day (Feb 30): left as written, so it is not read as a week


def _range_to_iso(m: re.Match) -> str:
    year, first_month, last_month = int(m[6]), _MONTHS[m[1][:3].lower()], _MONTHS[m[4][:3].lower()]
    start = _as_iso(year - (first_month > last_month), first_month, int(m[2]), "")
    end = _as_iso(year, last_month, int(m[5]), "")
    return f"{start} to {end}" if start and end else m[0]


def written_dates_to_iso(text: str) -> str:
    """Dates as the app prints them ("Aug 24, 2026") and the common written forms, rewritten as ISO days, so the reader
    takes the week the user typed instead of falling back to the latest one (UAT review 2026-11-27, C-6)."""
    text = _MD_RANGE.sub(_range_to_iso, text)
    text = _MDY.sub(lambda m: _as_iso(int(m[3]), _MONTHS[m[1].lower()], int(m[2]), m[0]), text)
    text = _DMY.sub(lambda m: _as_iso(int(m[3]), _MONTHS[m[2].lower()], int(m[1]), m[0]), text)
    return _SLASH.sub(lambda m: _as_iso(int(m[3]), int(m[1]), int(m[2]), m[0]), text)


def parse(question: str, first_week: str, latest_week: str, *, briefing: bool = False) -> dict:
    if briefing:  # the Forecast lane converts written dates in forecast_agent/scope.py (its scripted baseline does not)
        question = written_dates_to_iso(question)
    head = question.split(":", 1)[0]
    dates = _ISO.findall(head)
    promotion = briefing and bool(_PROMOTION.search(question))
    explicit_week = bool(dates or _SPAN.search(head))
    note = None
    if len(dates) >= 2 and " to " in head:
        weeks = mondays(iso(_monday(date.fromisoformat(dates[0]))), iso(_monday(date.fromisoformat(dates[-1]))))
    elif dates:
        weeks = sorted({iso(_monday(date.fromisoformat(d))) for d in dates})
    elif m := _SPAN.search(head):
        start_m, end_m, year = _MONTHS[m.group(1).lower()], _MONTHS[(m.group(2) or m.group(1)).lower()], int(m.group(3))
        start = date(year, start_m, 1)
        end = date(year + (end_m == 12), end_m % 12 + 1, 1) - timedelta(days=1)
        start += timedelta(days=(7 - start.weekday()) % 7)  # first Monday on or after the 1st
        weeks = mondays(iso(start), iso(_monday(end)))
    elif promotion:
        weeks = mondays(first_week, latest_week)
        note = f"No week was given. The Promotion review covers the full release from {first_week} to {latest_week}."
    else:
        weeks = [latest_week]
        unread = briefing and any(r.search(head) for r in (_MDY, _DMY, _SLASH))  # a date that is not a real day
        note = (f"The date in the question is not a real day, so this uses the latest closed week, {latest_week}." if unread
                else f"No week was given, so this uses the latest closed week, {latest_week}.")
    inside = [w for w in weeks if first_week <= w <= latest_week]
    territory = next((tid for tid, label in TERRITORY_NAMES.items() if re.search(rf"\b{re.escape(label)}\b", head, re.I)), None)
    parsed = {"weeks": inside, "requested": weeks, "territory": territory, "note": note}
    if briefing:
        parsed.update(promotion=promotion, explicit_week=explicit_week)
    return parsed
