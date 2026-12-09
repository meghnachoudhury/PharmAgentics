"""What a reader sees unfolded in a memo, and where a number sits in it (core-011 FR-022).

`visible_pieces` is the one definition of "visible": section text and writer prose, a story card's headline, KPI tiles,
chart captions and explanations, territory-table cells. The folded `detail` of a section is not visible. `brief_words`
counts these pieces, and the key-fact levels B ("visible") and C ("anchored") search them.

`segments` groups the pieces into the places a number can sit: a sentence, a KPI tile, a table cell. Each knows the
territory its story card or table row belongs to (`owner`) and the territories its own words name (`named`).
`occurrences` finds the numbers in a segment with the direction the text gives each one."""
from __future__ import annotations

import re
from dataclasses import dataclass

from pharmagentics.tools.queries import TERRITORY_NAMES

from .numbers import Number, extract_spans

NATIONAL = "NATIONAL"
_NAMED = {tid: label for tid, label in TERRITORY_NAMES.items() if tid != NATIONAL}
_NAME_RE = {tid: re.compile(r"\b" + r"[\s-]+".join(map(re.escape, re.split(r"[\s-]+", label))) + r"\b", re.I)
            for tid, label in _NAMED.items()}
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Piece:
    kind: str  # text, prose, headline, kpi_label, kpi_direction, kpi_value, kpi_detail, caption, explanation, cell
    text: str
    where: str  # "§3.1"
    owner: str | None  # the territory (or NATIONAL) of the story card or table row it sits in; None for loose text
    group: tuple  # pieces of one KPI tile or one table cell share a group


def territory_id(text) -> str | None:
    """The territory a label such as "Mid-Atlantic" names, NATIONAL for "National", else None."""
    label = str(text or "").strip()
    for tid, pattern in _NAME_RE.items():
        if pattern.fullmatch(label):
            return tid
    return NATIONAL if label.lower() == "national" else None


def named_in(text: str) -> frozenset[str]:
    """The territory IDs a piece of text names (by display name, any case; "Mid Atlantic" and "Mid-Atlantic")."""
    return frozenset(tid for tid, pattern in _NAME_RE.items() if pattern.search(text))


def visible_pieces(sections: list[dict]) -> list[Piece]:
    out: list[Piece] = []
    for s in sections or []:
        where = f"§{s.get('number', '?')}"
        card = s.get("card") if isinstance(s.get("card"), dict) else None
        owner = str(card["territory"]).strip().upper() if card and card.get("territory") else None

        def add(kind, text, own=owner, group=()):
            if isinstance(text, str) and text.strip():
                out.append(Piece(kind, text, where, own, group))

        add("text", s.get("text"))
        add("prose", s.get("prose"))
        add("headline", (card or {}).get("headline"))
        for i, k in enumerate(s.get("kpis") or []):
            g = ("kpi", where, i)
            add("kpi_label", k.get("label"), group=g)
            add("kpi_direction", k.get("direction"), group=g)
            add("kpi_value", k.get("value"), group=g)
            add("kpi_detail", k.get("detail"), group=g)
        chart = s.get("chart") or {}
        add("caption", chart.get("caption"))
        add("explanation", chart.get("explanation"))
        for r, row in enumerate((s.get("territory_table") or {}).get("rows") or []):
            cells = row.get("cells") or []
            row_owner = territory_id(cells[0]) if cells else None
            for c, cell in enumerate(cells):
                add("cell", cell, own=row_owner, group=("cell", where, r, c))
    return out


@dataclass(frozen=True)
class Segment:
    text: str
    owner: str | None
    named: frozenset
    where: str


def segments(sections: list[dict]) -> list[Segment]:
    """Sentences of the section text, prose, headlines, captions and explanations; one segment per KPI tile (label,
    its direction word, value, detail, so "up 7.0%" reads as the tile shows it) and one per table cell."""
    out: list[Segment] = []
    tiles: dict[tuple, list[Piece]] = {}
    for p in visible_pieces(sections):
        if p.kind.startswith("kpi_"):
            tiles.setdefault(p.group, []).append(p)
        elif p.kind == "cell":
            out.append(Segment(p.text, p.owner, named_in(p.text), p.where))
        else:
            for line in p.text.splitlines():
                for sentence in _SENTENCE.split(line):
                    if sentence.strip():
                        out.append(Segment(sentence.strip(), p.owner, named_in(sentence), p.where))
    for group in tiles.values():
        text = " ".join(p.text for p in group)
        out.append(Segment(text, group[0].owner, named_in(text), group[0].where))
    return out


def anchored(seg: Segment, territory: str) -> bool:
    """A number in `seg` sits with `territory`: the segment is in that territory's story card or table row, or its own
    words name the territory. NATIONAL: the segment is in the national story card or row, or is loose text that names
    no territory; a number inside a territory's card or row is that territory's."""
    if territory == NATIONAL:
        return seg.owner == NATIONAL or (seg.owner is None and not seg.named)
    return seg.owner == territory or territory in seg.named


# Direction. A brief writes it as an explicit sign (-12.4%, +12.4%) or as a word beside an unsigned number ("down 14%",
# "fell 14%", "a 14% drop"). The closest word before the number (up to four words, not past another number or the end
# of a sentence) decides; else the word right after it (up to two).
UP = frozenset("up rose rise rises rising risen grew grow grows growth gain gained gains increase increased increases "
               "higher climbed jumped surged improved lift lifted".split())
DOWN = frozenset("down fell fall falls falling fallen dropped drop drops decline declined declines decrease decreased "
                 "decreases lower lost loss slid dipped shrank fewer".split())
_WORD = re.compile(r"[A-Za-z][A-Za-z'’-]*|\d[\d,.]*%?|[.;!?]")


_BRACKETED = re.compile(r"([A-Za-z]+)\s+[-−–]?\d[\d,.]*%?(?:\s+[A-Za-z]+)?\s*\(\s*$")


def _word_direction(word: str) -> str | None:
    w = word.lower()
    return "up" if w in UP else "down" if w in DOWN else None


def direction_near(text: str, start: int, end: int) -> str | None:
    """The direction a word near the number at text[start:end] gives it, or None."""
    for m in reversed(list(_WORD.finditer(text[:start]))[-4:]):
        token = m.group(0)
        if token[0].isdigit() or token in ".;!?":
            break
        if d := _word_direction(token):
            return d
    for m in list(_WORD.finditer(text[end:end + 40]))[:2]:
        token = m.group(0)
        if token[0].isdigit() or token in ".;!?":
            break
        if d := _word_direction(token):
            return d
    # "up 50 TRx (7.2%)": the percent in brackets takes the direction word of the amount it follows
    if m := _BRACKETED.search(text[:start]):
        return _word_direction(m.group(1))
    return None


@dataclass(frozen=True)
class Occurrence:
    number: Number
    sign: str | None  # "up" or "down" when the number carries an explicit + or -, else None
    word: str | None  # "up" or "down" from a word beside it, else None


def occurrences(text: str) -> list[Occurrence]:
    out = []
    for n, start, end in extract_spans(text):
        before = text[start - 1] if start else ""
        sign = "down" if n.value < 0 else "up" if before == "+" else None
        out.append(Occurrence(n, sign, direction_near(text, start, end)))
    return out
