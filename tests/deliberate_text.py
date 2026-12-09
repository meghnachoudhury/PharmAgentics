"""Sentences brief-011 (2026-12-08) added to the Assumptions on purpose, for the tests that compare a brief with a frozen one.

The frozen answers (tests/fixtures) predate them; nothing else in those answers may change."""
import re

DELIBERATE = [r" Holiday weeks (?:in the period )?are left out(?: of the stories)?\.",
              r" National data: (?:ruled out, every territory passed|not ruled out, [^.]*? did not pass)\.",
              r" The comparison weeks include [^.]*?, (?:a holiday week|holiday weeks); (?:it is|they are) kept\."]


def without_deliberate(text: str) -> str:
    for pattern in DELIBERATE:
        text = re.sub(pattern, "", text)
    return text
