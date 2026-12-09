"""Find numbers in prose and compare them under the rounding the text states."""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

# Digits that are not measurements: dates, IDs (P1-Q2, EV-1.1, FE-01), and words mixing
# letters and digits (S13, Q4, 3a, 31st, SYN_MID_ATLANTIC_MEDICARE_PART_D_1).
_NOT_NUMBERS = [
    re.compile(r"§\s*\d+(?:\.\d+)?"),  # a memo section reference (§3.1) is an identifier (brief-003, brief-006)
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"\b[A-Za-z]{1,4}\d*-[A-Za-z]?\d+(?:\.\d+)?\b"),
    re.compile(r"\b\w*[A-Za-z_]\w*\d\w*\b|\b\d+[A-Za-z_]\w*\b"),
]
_NUMBER = re.compile(r"(?<![\w.,])([-−–]?)(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?!\w)(%?)")
_TOKEN = re.compile(r"[-−–]?\d[\d,]*(?:\.\d+)?%?|[a-z]+(?:[-'][a-z]+)*")


@dataclass(frozen=True)
class Number:
    value: float
    decimals: int
    percent: bool | None  # None: the source cannot say (a bare fact value), so unit is not compared
    text: str


def _parse(sign: str, whole: str, frac: str | None, pct: str, text: str) -> Number:
    value = float(whole.replace(",", "") + (frac or ""))
    return Number(-value if sign else value, len(frac) - 1 if frac else 0, bool(pct), text)


def parse_token(token: str) -> Number | None:
    m = _NUMBER.fullmatch(token.strip())
    return _parse(*m.groups(), token) if m else None


def extract_spans(text: str) -> list[tuple[Number, int, int]]:
    """`extract` with each number's place in `text` (start, end of the matched characters, sign and percent sign
    included). Text that is not a measurement is blanked to spaces of the same length, so places stay true."""
    for pattern in _NOT_NUMBERS:
        text = pattern.sub(lambda m: " " * len(m.group(0)), text)
    found = []
    for m in _NUMBER.finditer(text):
        n = _parse(*m.groups(), m.group(0))
        is_year = n.decimals == 0 and not n.percent and "," not in m.group(2) and 1990 <= n.value <= 2099
        small = n.decimals == 0 and not n.percent and abs(n.value) <= 10
        if not (is_year or small):
            found.append((n, m.start(), m.end()))
    return found


def extract(text: str) -> list[Number]:
    """Numbers worth checking: years and small counts (0 to 10) are left out."""
    return [n for n, _, _ in extract_spans(text)]


def _rounded(x: float, decimals: int) -> Decimal:
    return Decimal(str(x)).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)


def same(a: Number, b: Number) -> bool:
    """Equal once the more precise value is rounded to the other's stated precision; sign ignored."""
    x, y = abs(a.value), abs(b.value)
    return _rounded(y, a.decimals) == _rounded(x, a.decimals) or _rounded(x, b.decimals) == _rounded(y, b.decimals)


def states(n: Number, exact: float) -> bool:
    """`n` is the exact value printed at n's own precision, rounded half up: the rule the brief's formatter
    follows (core-011 FR-016), so "22%" states 22.45 and "22.4%" does not. Sign ignored, as in `same`."""
    return _rounded(abs(exact), n.decimals) == _rounded(abs(n.value), n.decimals)


def matches(a: Number, b: Number) -> bool:
    """`same`, and a percent matches only a percent, a plain number only a plain number (core-011 packet F:
    a golden 22.5% is not stated by "23 TRx"). A number whose unit is unknown (percent None) matches either."""
    return (a.percent is None or b.percent is None or a.percent == b.percent) and same(a, b)


def unique(numbers: list[Number]) -> list[Number]:
    """Numbers with repeats of the same value and unit dropped (sign ignored, as `same` does)."""
    seen, out = set(), []
    for n in numbers:
        key = (abs(n.value), n.decimals, n.percent)
        if key not in seen:
            seen.add(key)
            out.append(n)
    return out


def as_numbers(values) -> list[Number]:
    out = []
    for v in values:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            text = repr(v)
            out.append(Number(float(v), len(text.split(".")[1]) if "." in text else 0, None, text))
    return out


def tokens(text: str) -> list[str]:
    text = text.lower().replace("’", "'").replace("“", '"').replace("”", '"')
    return _TOKEN.findall(text)


def _token_equal(phrase_token: str, text_token: str) -> bool:
    if phrase_token == "x":  # "saves X hours": X stands for any value
        return True
    a, b = parse_token(phrase_token), parse_token(text_token)
    if a or b:
        return bool(a and b and same(a, b))
    return phrase_token == text_token


def contains_phrase(text: str, phrase: str, slack: int = 2) -> bool:
    """True when the phrase's words appear in order, with at most `slack` extra words between them."""
    want, have = tokens(phrase), tokens(text)
    if not want:
        return False
    for start, token in enumerate(have):
        if not _token_equal(want[0], token):
            continue
        limit, pos, ok = start + len(want) + slack, start, True
        for w in want[1:]:
            pos += 1
            while pos < min(limit, len(have)) and not _token_equal(w, have[pos]):
                pos += 1
            if pos >= min(limit, len(have)):
                ok = False
                break
        if ok:
            return True
    return False
