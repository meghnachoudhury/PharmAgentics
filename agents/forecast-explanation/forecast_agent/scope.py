"""Stage 1: turn a question into a scope (weeks, territory, intent). Code, not a model: the analyst sees the
scope card and can correct it, so a misread question is visible before anything is attributed."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

from pharmagentics.tools.brands import PRODUCTS
from pharmagentics.tools.queries import TERRITORY_NAMES, iso, mondays
from pharmagentics.tools.window import parse, written_dates_to_iso

from . import sql as S

INTENTS = {
    "reliability": "Is the miss real, or a data issue?",
    "screen": "Rank the largest gaps",
    "where": "Where is the miss concentrated?",
    "drivers": "Which drivers plausibly contributed?",
    "attribution": "How much does each driver explain?",
    "unknowns": "How confident are we, and what is unexplained?",
    "next_checks": "What should be checked next, and by whom?",
    "assumptions": "Should forecast assumptions be reviewed?",
    "audit": "Can every finding be verified and reproduced?",
    "communicate": "A defensible summary for leadership",
}

# First match wins, so the narrower intents come first.
_INTENT_RULES = [
    ("screen", r"\b(top|largest|biggest|worst|rank\w*|list)\b"),
    ("reliability", r"\b(reliable|data issue|data problem|provisional|real miss|artifact)\b"),
    ("audit", r"\b(verif\w*|reproduc\w*|auditable|reconcil\w*|traceable)\b"),
    ("assumptions", r"\bassumptions?\b|\b(revise|review) the forecast\b"),
    ("communicate", r"\b(communicat\w*|defensibl\w*|leadership|executive)\b"),
    ("next_checks", r"\b(check next|checked next|which team|who should|next steps?)\b"),
    ("unknowns", r"\b(unexplained|unknown|remains?|confiden\w*|residual)\b"),
    ("where", r"\b(where|which (regions?|territor\w*|segments?)|concentrated)\b"),
    ("attribution", r"\b(how much|attribut\w*|split)\b"),
    ("drivers", r"\b(drivers?|hypothes\w*|candidate|contributed|caus\w*|why)\b"),
    ("attribution", r"\b(how much|attribut\w*|explain\w*|split|contribut\w*)\b"),
]

def _other_product(question: str) -> bool:
    """Whether the question asks about a product other than the run's brand ("the miss for Metacora")."""
    others = [w for pid, name in PRODUCTS.items() if pid != S.BRAND for w in (pid, name)]
    return bool(re.search(rf"\b(for|of)\s+({'|'.join(others)})\b", question, re.I))
_ACTION = re.compile(r"\b(should we|change|cut|raise|increase|reallocate)\b.*\b(price|budget|spend|targeting|forecast to|the forecast number)\b", re.I)
_RELATIVE = re.compile(r"\b(?:last|past|previous|recent)\s+(\d+|one|two|three|four|six|twelve)\s+(weeks?|months?)\b", re.I)
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "six": 6, "twelve": 12}


@dataclass
class Scope:
    question: str
    weeks: list[str]
    territory: str  # a territory id or NATIONAL
    intent: str
    notes: list[str] = field(default_factory=list)
    out_of_scope: str | None = None
    needs_period: bool = False  # the question names no period: the analyst chooses the weeks, nothing is guessed

    @property
    def period(self) -> str:
        if not self.weeks:
            return "no weeks"
        return f"week of {self.weeks[0]}" if len(self.weeks) == 1 else f"weeks {self.weeks[0]} to {self.weeks[-1]}"

    def card(self) -> dict:
        """What the analyst confirms before the investigation runs."""
        return {**asdict(self), "period": self.period, "territory_name": TERRITORY_NAMES.get(self.territory, self.territory),
                "intent_label": INTENTS[self.intent], "n_weeks": len(self.weeks)}


def intent_match(question: str) -> str | None:
    """The question type the keyword rules recognize, or None when none of them fires."""
    ask = question.split(":", 1)[-1].lower()
    for intent, pattern in _INTENT_RULES:
        if re.search(pattern, ask):
            return intent
    return None


def intent_of(question: str) -> str:
    return intent_match(question) or "attribution"


def confident(question: str, scope: "Scope") -> bool:
    """Whether the keyword rules read a question unambiguously: an explicit period (dates, "Mar to Sep 2026", "the
    last three months") and a recognized question type. Such questions need no model; vague ones ("last August",
    "this summer", "Q3") go to the model."""
    if scope.out_of_scope or not scope.weeks or scope.needs_period:
        return False
    question = written_dates_to_iso(question)  # "Aug 24, 2026" is as explicit as "2026-08-24"
    if re.search(r"\b(q[1-4]|quarter|summer|winter|spring|fall|autumn|last (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*|"
                 r"this (year|month|week)|early|late|mid[- ](jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|year|month)\w*)\b", question, re.I):
        return False
    months = re.findall(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", question, re.I)
    if len(months) >= 2 and not re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* to "
                                          r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", question, re.I):
        return False  # "between March and September": the rules would read one month only
    return intent_match(question) is not None


_QUARTER = re.compile(r"\bQ([1-4])\s*(?:of\s+)?(\d{4})\b", re.I)


def _quarter(question: str) -> list[str] | None:
    """"Q2 2026": the weeks whose Monday falls in that quarter (April to June)."""
    m = _QUARTER.search(question)
    if not m:
        return None
    q, year = int(m.group(1)), int(m.group(2))
    start = date(year, 3 * q - 2, 1)
    end = date(year + (q == 4), (3 * q) % 12 + 1, 1) - timedelta(days=1)
    start += timedelta(days=(7 - start.weekday()) % 7)
    return mondays(iso(start), iso(end - timedelta(days=end.weekday())))


def _relative(question: str, first: str, latest: str) -> list[str] | None:
    m = _RELATIVE.search(question)
    if not m:
        return None
    n = int(m.group(1)) if m.group(1).isdigit() else _WORDS[m.group(1).lower()]
    weeks = n if m.group(2).lower().startswith("week") else round(n * 52 / 12)
    end = date.fromisoformat(latest)
    start = max(date.fromisoformat(first), end - timedelta(days=7 * (weeks - 1)))
    return mondays(iso(start), iso(end))


def parse_scope(question: str, first: str, latest: str, territory: str | None = None,
                weeks: list[str] | None = None) -> Scope:
    """`territory` and `weeks` override the parse: the analyst's edits on the scope card."""
    question = " ".join(question.split())[:400]
    intent = intent_of(question)
    notes: list[str] = []
    text = written_dates_to_iso(question)  # dates as the app prints them (UAT review 2026-11-27, C-6)
    if weeks is None:
        rel = _relative(text, first, latest)
        if rel is None and (qw := _quarter(text)) is not None:
            weeks = [w for w in qw if first <= w <= latest]
            notes.append(f"Read as weeks {qw[0]} to {qw[-1]}, the quarter named.")
            if len(weeks) != len(qw):
                notes.append(f"Only weeks inside the release ({first} to {latest}) are used.")
        elif rel is not None:
            weeks = rel
            notes.append(f"Read as weeks {rel[0]} to {rel[-1]}, counting back from the latest closed week.")
        else:
            ask = parse(text, first, latest)  # reads the period from the text before any colon
            weeks = ask["weeks"]
            if ask["note"]:
                notes.append(ask["note"])
            if ask["requested"] and len(ask["requested"]) != len(weeks):
                notes.append(f"Only weeks inside the release ({first} to {latest}) are used.")
            territory = territory or ask["territory"]
    if territory is None:
        territory = next((tid for tid, label in TERRITORY_NAMES.items()
                          if re.search(rf"\b{re.escape(label)}\b", question, re.I)), None)
    no_period = any(n.startswith("No week was given") for n in notes)
    if no_period:
        notes = [n for n in notes if not n.startswith("No week was given")]
        notes.append(f"The question names no period, so choose the weeks to investigate. The latest closed week, "
                     f"{latest}, is shown until you do.")
    scope = Scope(question=question, weeks=sorted(set(weeks)), territory=territory or "NATIONAL", intent=intent, notes=notes,
                  needs_period=no_period)
    if _other_product(question):
        scope.out_of_scope = (f"This explanation is about {S.BRAND_LABEL}. Other products appear here only as possible "
                              f"drivers of the {S.BRAND_NAME} miss; to explain another brand's miss, choose that brand.")
    elif _ACTION.search(question):
        scope.out_of_scope = ("This agent explains forecast misses. It does not change a forecast or recommend a "
                              "commercial action such as price, budget or targeting.")
    elif not scope.weeks:
        scope.out_of_scope = f"That period is outside the release, which runs from {first} to {latest}."
    return scope
