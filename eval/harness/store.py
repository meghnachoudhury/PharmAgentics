"""The only code allowed to read the answer-key store (constitution Principle III).

The 42 dev cases need only agent-visible data, so a default run never comes here. Held-out cases and the answer key
(Evaluation Pack open items 8 and 11) are read through this module, and only for an explicit held-out request:

    <store>/heldout/briefing/*.yaml   held-out cases, the dev case model with `split: holdout`
    <store>/heldout/openings.log      one JSON line per opening, appended and never rewritten (core-006 FR-008)

The planted-events evaluation (core-012) reads the same store, only for an explicit `eval planted` request:

    <store>/planted/events/*.json       one record per planted event: the question and definition to ask, the answer key
                                        (what was planted, where, how big) and the path of the event's variant database
    <store>/planted/variants/<id>/      the variant releases and their DuckDB files
    <store>/planted/openings.log        one JSON line per opening, appended and never rewritten (every set logs here, with its name)
    <store>/planted/sets/<name>/        a later set (core-012 FR-013): its own events/ and variants/, beside the first set

Nothing here writes a case, a fact or an answer into the repository.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

import yaml

from .cases import DEFAULT_BRAND, Case, _brand_of
from .paths import REPO_ROOT

ENV_VAR = "PHARMAGENTICS_EVAL_STORE"
HELDOUT_SPLIT = "holdout"
LANES = ("briefing", "forecast")


def store_path() -> Path:
    value = os.environ.get(ENV_VAR)
    if not value:
        raise RuntimeError(f"{ENV_VAR} is not set; the answer-key store lives outside the repository.")
    path = Path(value).resolve()
    if path == REPO_ROOT or REPO_ROOT in path.parents:
        raise RuntimeError(f"{ENV_VAR} points inside the repository; the store must live outside it.")
    return path


def heldout_dir() -> Path:
    return store_path() / "heldout"


def openings_path() -> Path:
    return heldout_dir() / "openings.log"


def heldout_files(lane: str | None = None, brand: str | None = DEFAULT_BRAND) -> list[Path]:
    """Held-out case files of one lane (default every lane) and one brand ("all" or None for every brand)."""
    lanes = [lane] if lane and lane != "all" else list(LANES)
    files = sorted(p for name in lanes for p in (heldout_dir() / name).glob("*.yaml"))
    return [p for p in files if brand in (None, "all") or _brand_of(p) == brand]


def load_heldout_cases(lane: str | None = None, stories: list[str] | None = None, brand: str | None = DEFAULT_BRAND) -> list[Case]:
    """The held-out cases, validated as dev cases are; a file whose `split` is not `holdout` is refused."""
    cases = []
    for path in heldout_files(lane, brand):
        case = Case.model_validate(yaml.safe_load(path.read_text(encoding="utf8")))
        if case.split != HELDOUT_SPLIT:
            raise ValueError(f"{path.name} is in the held-out folder but says split: {case.split}")
        cases.append(case)
    if stories:
        wanted = {s.upper() for s in stories}
        cases = [c for c in cases if c.story in wanted or c.id in wanted]
    return sorted(cases, key=lambda c: c.id)


def heldout_fingerprint(lane: str | None = None, brand: str | None = DEFAULT_BRAND) -> str:
    """Hash of the held-out case files, the held-out run's `golden_version` (a hash only: it shows no case)."""
    digest = hashlib.sha256()
    for path in heldout_files(lane, brand):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


def read_openings() -> list[dict]:
    """Every logged opening, oldest first; [] when the log does not exist yet."""
    path = openings_path()
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines() if line.strip()]


def log_opening(entry: dict) -> None:
    """Append one opening. The log is only ever appended to."""
    path = openings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")


def target_problems(targets: dict[str, float]) -> list[str]:
    """Targets lower now than at the first logged opening (core-006 FR-016: a target never loosens once held-out is seen)."""
    first = next((e for e in read_openings() if e.get("targets")), None)
    if first is None:
        return []
    return [f"target {name} is {targets.get(name)}, below {value} recorded at the first opening ({first.get('time')})"
            for name, value in sorted(first["targets"].items()) if targets.get(name) is None or targets[name] < value - 1e-9]


# -- planted events (core-012) ----------------------------------------------------------------------------------------

PLANTED_KINDS = ("promotion", "supply", "access", "competitor", "data", "null", "trap", "overlap")
PLANTED_FIRST_SET = "set1"  # the first set sits directly in <store>/planted/; a later set in <store>/planted/sets/<name>/


def planted_dir() -> Path:
    return store_path() / "planted"


def planted_set_name(name: str | None = None) -> str:
    """The set a request names (the first when it names none). A name is letters, digits, `_` or `-`, never a path."""
    name = name or PLANTED_FIRST_SET
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
        raise ValueError(f"'{name}' is not a planted set name (lower-case letters, digits, '_' and '-')")
    return name


def planted_set_dir(name: str | None = None) -> Path:
    """The folder of one set; a later set that does not exist is refused, never read as the first."""
    name = planted_set_name(name)
    if name == PLANTED_FIRST_SET:
        return planted_dir()
    path = planted_dir() / "sets" / name
    if not (path / "events").is_dir():
        raise ValueError(f"there is no planted set '{name}' in the store")
    return path


def planted_openings_path() -> Path:
    return planted_dir() / "openings.log"


def planted_files(brand: str | None = None, kinds: list[str] | None = None, set_name: str | None = None) -> list[Path]:
    """Event records of one set, by id; `brand` (BXA, BXC) and `kinds` narrow them."""
    files = sorted((planted_set_dir(set_name) / "events").glob("*.json"))
    out = []
    for path in files:
        meta = json.loads(path.read_text(encoding="utf8"))
        if brand not in (None, "all") and meta.get("brand") != brand:
            continue
        if kinds and meta.get("kind") not in kinds:
            continue
        out.append(path)
    return out


def load_planted_events(brand: str | None = None, kinds: list[str] | None = None, limit: int | None = None,
                        control: bool = False, set_name: str | None = None) -> list[dict]:
    """The planted events of one set (each record plus `database_path`, the absolute path of its variant database, which must sit
    inside the set's folder). `limit` keeps the first N by id. `control` points every event at the set's untouched release instead
    (the same questions with nothing planted: what the engine credits by coincidence) and drops the realised effect, which the
    untouched data does not share."""
    root = planted_set_dir(set_name).resolve()
    events = []
    for path in planted_files(brand, kinds, set_name)[: limit if limit else None]:
        event = json.loads(path.read_text(encoding="utf8"))
        database = (root / ("variants/_untouched/pharmagentics.duckdb" if control else event["database"])).resolve()
        if root not in database.parents or not database.is_file():
            raise ValueError(f"{path.name}: its database is missing or outside the store")
        if control:
            event = {**event, "realised": {**event["realised"], "trx_change_pct": None}}
        events.append({**event, "database_path": str(database)})
    return events


def planted_fingerprint(events: list[dict]) -> str:
    """Hash of the event records (the planted run's `golden_version`: a hash only, it shows no event)."""
    digest = hashlib.sha256()
    for event in events:
        digest.update(event["id"].encode())
        digest.update(json.dumps({k: v for k, v in event.items() if k != "database_path"}, sort_keys=True).encode())
    return digest.hexdigest()[:12]


def read_planted_openings() -> list[dict]:
    path = planted_openings_path()
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines() if line.strip()]


def log_planted_opening(entry: dict) -> None:
    """Append one opening of the planted events. The log is only ever appended to."""
    path = planted_openings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")
