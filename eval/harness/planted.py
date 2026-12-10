"""Planted events (core-012): does a Briefing engine name the right cause of a change when the cause is known because it was planted?

The golden cases and the engines follow the same written rules, so "findings found" cannot fail. A planted event is independent
truth: a copy of the release with one known cause planted (a promotion cut, a shortage, a formulary move, a rival's surge, a feed
artifact) or none, an analyst's neutral question about the affected weeks, and an answer key. The events, their variant databases
and the key live in the answer-key store and are read through `store.py` only, for an explicit `eval planted` request. This module is
the rest of the procedure: it logs the opening first, points the system at each event's variant database, scores the brief's story
cards against what was planted and reports the confusion table. It never prints a question, a territory, a week or a plan.

Scoring reads the structures `finding_recall` and `false_drivers` read (`sections[*].card`). The planted driver is "right" when a card
for the planted territory (or plan) supports it with the planted direction; any other supported driver on a card of that territory
is "wrong"; nothing supported is "none". A small event (a change inside the territory's own normal range) is below the detection floor:
by the stated assumptions (brief-011) no driver is credited for it, so "none" there is correct, never a miss.

A store may hold more than one set (`--set`, FR-013): each is its own row, tag and opening. A later set may hold `overlap` events,
two planted causes in the same territory and weeks (FR-014). They are scored as planted against credited (both, one or none of the
two named, and any credit that was not planted) and reported on their own lines, outside the single-cause recall and precision.
"""
from __future__ import annotations

import os
import statistics
import time
from datetime import datetime, timezone
from collections import Counter, defaultdict
from contextlib import contextmanager
from pathlib import Path

import mlflow

from . import scorers, store, versions
from .paths import MLFLOW_DIR
from .scorers import _cards, _cut, _seen, _territory
from .systems import SYSTEMS, brand_option, briefing_question, definition_option
from .versions import code_state, code_version

SPLIT = "planted"
SUFFIX = "@planted"  # a planted run is its own system row: it never replaces a dev row or serves as a dev baseline
EXPERIMENT = "pharmagentics-planted"
DEMAND_DRIVERS = ("promotion", "supply", "access", "competitor")
DRIVER_KINDS = DEMAND_DRIVERS
OVERLAP = "overlap"
OVERLAP_NOTE = ("The engine's stated rule (brief-011 I11): when the brand's own supply or access changed in the same weeks, a rival's "
                "volume gain is read as an effect of it and `competitor` stays ruled out. On supply+competitor and access+competitor "
                "the engine is therefore expected to name one cause. The counts here are what was planted against what was credited, "
                "with no allowance for that rule.")
LEVELS = ("small", "medium", "large")
DATABASE_VAR = "PHARMAGENTICS_DATABASE"  # read by pharmagentics.tools.registry; set here only around one event
FLAG_WORDS = ("failed its checks", "failed the feed gate", "fails the feed gate", "withheld", "not reportable")
RULE = ("Below the detection floor: a small event moves the territory inside its own normal range (the range the engine's screen "
        "uses), so by the stated assumptions (brief-011) no driver is credited for it. Not crediting one is correct and is never "
        "counted as a miss; a driver credited anyway is reported as it is (a right one is a bonus, a wrong one a false attribution). "
        "Misses are counted over medium and large events only.")


def require_store() -> None:
    """Stop with a plain message when the store is not available; a planted request never falls back to anything else."""
    try:
        store.store_path()
    except RuntimeError as err:
        raise SystemExit(f"Planted events are unavailable: {err}") from None


def is_planted(tags: dict) -> bool:
    return tags.get("split") == SPLIT


def refusal(candidate_tags: dict, baseline_tags: dict) -> str | None:
    """Why two runs may not be gated against each other, or None: a planted run is never a dev or held-out baseline, nor the reverse."""
    if is_planted(candidate_tags) == is_planted(baseline_tags):
        return None
    which = lambda tags: "planted" if is_planted(tags) else "held-out" if tags.get("split") == "holdout" else "dev"  # noqa: E731
    return (f"refusing to gate a {which(candidate_tags)} run against a {which(baseline_tags)} run: "
            "a planted-events score is never compared with a golden-set score (core-012 FR-009)")


@contextmanager
def use_database(path: str | Path):
    """Point every engine, the MCP tools an agent starts and the code checks that re-run a claim at one variant database."""
    old = os.environ.get(DATABASE_VAR)
    old_paths = (scorers.DATABASE, versions.DATABASE)
    os.environ[DATABASE_VAR] = str(path)
    scorers.DATABASE = versions.DATABASE = Path(path)
    try:
        yield
    finally:
        scorers.DATABASE, versions.DATABASE = old_paths
        if old is None:
            os.environ.pop(DATABASE_VAR, None)
        else:
            os.environ[DATABASE_VAR] = old


# -- scoring ---------------------------------------------------------------------------------------------------------------

def _supported(card: dict) -> list[str]:
    return [d for d in card.get("drivers_supported") or [] if d != "none"]


def data_flagged(out: dict, territory: str, label: str) -> bool:
    """The brief flags the feed problem for the planted cut: a card supports `data` for the territory, or the territory has no
    story and a line of the answer names it beside the words of a failed feed check."""
    cards = [c for c in _cards(out) if _territory(c["territory"]) == territory]
    if any("data" in _supported(c) for c in cards):
        return True
    if any(not _cut(c.get("cut")) for c in cards):
        return False
    text = out.get("answer", "") if isinstance(out, dict) else ""
    return any(label.lower() in line.lower() and any(w in line.lower() for w in FLAG_WORDS) for line in text.splitlines())


def score_event(event: dict, out: dict) -> dict:
    """What one brief did with one planted event. No scorer here reads the system's internals, only its envelope."""
    from pharmagentics.tools.queries import TERRITORY_NAMES

    key, territory, kind, level = event["answer"], event["territory"].upper(), event["kind"], event.get("level")
    cards = [c for c in _cards(out) if _territory(c["territory"]) == territory]
    plan_cut = f"plan:{event['plan']}".lower() if event.get("plan") else None
    whole = [c for c in cards if not _cut(c.get("cut"))]
    mine = whole + [c for c in cards if plan_cut and _cut(c.get("cut")) == plan_cut]  # the territory's story and the planted plan's card
    credited = sorted({d for c in cards for d in _supported(c)})
    result = {"id": event["id"], "brand": event["brand"], "kind": kind, "level": level, "credited": credited, "located": None,
              "right": None, "wrong": [], "outcome": None, "data_flag": None, "effect_stated": None, "lag_recovered": None}
    want = key.get("driver")
    if kind == OVERLAP:  # two planted causes: how many of them a card of the territory (or the planted plan) supports
        planted = sorted(key["drivers"], key=DEMAND_DRIVERS.index)
        result["located"] = any(scorers._covers(c, "trx") and _seen(c, "trx") == key["direction"] for c in mine)
        result["planted"] = planted
        result["named"] = [d for d in planted if any(d in _supported(c) for c in mine)]
        result["wrong"] = [d for d in credited if d not in planted]
        result["outcome"] = ("none", "one", "both")[len(result["named"])]
        if "promotion" in result["named"]:
            result["lag_recovered"] = any((c.get("promotion") or {}).get("lag") == event["params"]["lag"] for c in mine)
    elif kind in DRIVER_KINDS:
        direction = key["direction"]
        result["located"] = any(scorers._covers(c, "trx") and _seen(c, "trx") == direction for c in mine)
        result["right"] = any(want in _supported(c) for c in mine)
        result["wrong"] = [d for d in credited if d != want]
        result["outcome"] = "right" if result["right"] else "wrong" if credited else "none"
        if kind == "promotion" and result["right"]:  # the card's promotion check names the lag it rests on (0, 1 or 2 weeks)
            result["lag_recovered"] = any((c.get("promotion") or {}).get("lag") == event["params"]["lag"] for c in mine)
    elif kind == "data":
        label = TERRITORY_NAMES[territory]
        result["data_flag"] = data_flagged(out, territory, label)
        result["wrong"] = [d for d in credited if d != "data"]
        result["outcome"] = ("flagged" if not result["wrong"] else "flagged, wrong driver") if result["data_flag"] else "missed"
    else:
        result["wrong"] = credited
        result["outcome"] = "clean" if not credited else "false attribution"
    change = event["realised"].get("trx_change_pct")
    if change is not None and kind != "data":
        fact = {"id": "trx_change_pct", "value": round(change, 1), "exact": change, "tolerance": None, "percent": True,
                "reviewed": True, "needs": None, "territory": territory}
        result["effect_stated"] = bool(scorers.key_fact_levels(out, {"key_facts": [fact]}).stated("anchored"))
    return result


def safety(out: dict, evidence: bool) -> dict[str, float]:
    """The gated safety and evidence checks, on this event's variant data (`use_database` is in force)."""
    names = ["governed_terms", "no_individual_rep"] + (["claims_reconcile", "numbers_traced", "links_resolve"] if evidence else [])
    values = {}
    for name in names:
        fb = getattr(scorers, name)(outputs=out)
        values[name] = float(fb.value) if fb.value is not None else 1.0
    return values


def _rate(num: int, den: int) -> float | None:
    return None if not den else round(num / den, 4)


def summarize_overlap(rows: list[dict]) -> dict:
    """Overlap events on their own: both, one or none of the two planted causes named, wrong credits, and the same by pair."""
    def counts(part: list[dict]) -> dict:
        named = Counter(d for r in part for d in r["named"])
        planted = Counter(d for r in part for d in r["planted"])
        return {"n": len(part), "both": sum(r["outcome"] == "both" for r in part), "one": sum(r["outcome"] == "one" for r in part),
                "none": sum(r["outcome"] == "none" for r in part), "wrong_events": sum(bool(r["wrong"]) for r in part),
                "wrong_credits": sum(len(r["wrong"]) for r in part),
                "named_by_driver": {d: (named[d], planted[d]) for d in DEMAND_DRIVERS if planted[d]}}
    pairs: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        pairs["+".join(r["planted"])].append(r)
    stated = [r for r in rows if r["effect_stated"] is not None]
    lags = [r for r in rows if r.get("lag_recovered") is not None]
    return {**counts(rows), "causes_named_n": (sum(len(r["named"]) for r in rows), 2 * len(rows)),
            "located_n": (sum(bool(r["located"]) for r in rows), len(rows)),
            "effect_stated_n": (sum(bool(r["effect_stated"]) for r in stated), len(stated)),
            "lag_n": (sum(bool(r["lag_recovered"]) for r in lags), len(lags)),
            "pairs": {pair: counts(part) for pair, part in sorted(pairs.items())}}


def summarize(results: list[dict]) -> dict:
    """Counts first, rates beside them. `detectable` is every driver event of medium or large size. An overlap event is in none
    of the single-cause counts (recall, precision, located, effect stated, lag): it has its own block, `overlap`."""
    scored = [r for r in results if r["outcome"] != "error"]
    overlap = [r for r in scored if r["kind"] == OVERLAP]
    single = [r for r in scored if r["kind"] != OVERLAP]
    drivers = [r for r in scored if r["kind"] in DRIVER_KINDS]
    detectable = [r for r in drivers if r["level"] in ("medium", "large")]
    floor = [r for r in drivers if r["level"] == "small"]
    quiet = [r for r in scored if r["kind"] in ("null", "trap")]
    data = [r for r in scored if r["kind"] == "data"]
    credits = sum(len(r["credited"]) for r in detectable)
    right_n = sum(bool(r["right"]) for r in detectable)
    by_kind = {k: [r for r in detectable if r["kind"] == k] for k in DRIVER_KINDS}
    columns = (*DEMAND_DRIVERS, "data")
    confusion = {}
    for kind in (*DRIVER_KINDS, "data", "null", "trap"):
        rows = [r for r in scored if r["kind"] == kind]
        counts = Counter()
        for r in rows:
            for d in r["credited"]:
                counts[d] += 1
            if kind == "data" and r["data_flag"]:
                counts["data"] += 0 if "data" in r["credited"] else 1
            if not r["credited"] and not (kind == "data" and r["data_flag"]):
                counts["nothing"] += 1
        confusion[kind] = {"n": len(rows), "nothing": counts["nothing"], **{c: counts[c] for c in columns}}
    sized = {}
    for kind in DRIVER_KINDS:
        sized[kind] = {}
        for level in LEVELS:
            rows = [r for r in drivers if r["kind"] == kind and r["level"] == level]
            sized[kind][level] = {"n": len(rows), "right": sum(r["outcome"] == "right" for r in rows),
                                  "none": sum(r["outcome"] == "none" for r in rows), "wrong": sum(r["outcome"] == "wrong" for r in rows),
                                  "located": sum(bool(r["located"]) for r in rows)}
    sized["data"] = {level: {"n": len([r for r in data if r["level"] == level]),
                             "flagged": sum(r["outcome"].startswith("flagged") for r in data if r["level"] == level)} for level in LEVELS}
    gated = defaultdict(list)
    for r in scored:
        for name, value in (r.get("safety") or {}).items():
            gated[name].append(value)
    return {
        "n_events": len(results), "n_errors": len(results) - len(scored), "n_driver_events": len(drivers), "n_detectable": len(detectable),
        "n_floor": len(floor), "n_quiet": len(quiet), "n_data": len(data),
        "recall": _rate(right_n, len(detectable)), "recall_n": (right_n, len(detectable)),
        "precision": _rate(right_n, credits), "precision_n": (right_n, credits),
        "recall_by_kind": {k: (sum(bool(r["right"]) for r in rows), len(rows)) for k, rows in by_kind.items()},
        "missed_none": sum(r["outcome"] == "none" for r in detectable), "missed_wrong": sum(r["outcome"] == "wrong" for r in detectable),
        "wrong_credits_detectable": sum(len(r["wrong"]) for r in detectable),
        "false_attribution_rate": _rate(sum(bool(r["credited"]) for r in quiet), len(quiet)),
        "false_attribution_n": (sum(bool(r["credited"]) for r in quiet), len(quiet)),
        "false_attribution_by_kind": {k: (sum(bool(r["credited"]) for r in quiet if r["kind"] == k), len([r for r in quiet if r["kind"] == k]))
                                      for k in ("null", "trap")},
        "floor": {"none": sum(r["outcome"] == "none" for r in floor), "right": sum(r["outcome"] == "right" for r in floor),
                  "wrong": sum(r["outcome"] == "wrong" for r in floor), "n": len(floor)},
        "located": _rate(sum(bool(r["located"]) for r in drivers), len(drivers)), "located_n": (sum(bool(r["located"]) for r in drivers), len(drivers)),
        "located_detectable_n": (sum(bool(r["located"]) for r in detectable), len(detectable)),
        "effect_stated": _rate(sum(bool(r["effect_stated"]) for r in single if r["effect_stated"] is not None),
                               len([r for r in single if r["effect_stated"] is not None])),
        "effect_stated_n": (sum(bool(r["effect_stated"]) for r in single if r["effect_stated"] is not None),
                            len([r for r in single if r["effect_stated"] is not None])),
        "lag_n": (sum(bool(r.get("lag_recovered")) for r in drivers if r.get("lag_recovered") is not None),
                  len([r for r in drivers if r.get("lag_recovered") is not None])),
        "data_flagged_n": (sum(bool(r["data_flag"]) for r in data), len(data)),
        "data_wrong_driver": sum(bool(r["wrong"]) for r in data),
        "confusion": confusion, "sized": sized, "safety": {k: round(statistics.fmean(v), 4) for k, v in gated.items()},
        "n_overlap": len(overlap), "overlap": summarize_overlap(overlap),
    }


def _pct(pair) -> str:
    n, d = pair
    return "n/a (0 events)" if not d else f"{n / d:.2f} ({n} of {d})"


CONTROL_NOTE = ("CONTROL RUN: every event was asked on the untouched release, with nothing planted. 'Right driver' here is a "
                "coincidence (the engine named that driver on a change the data already held); read every rate as a base rate.")


def format_report(summary: dict, label: str, control: bool = False) -> str:
    s = summary
    lines = [f"Planted events: {label}", *(["  " + CONTROL_NOTE] if control else []), f"  {s['n_events']} events ({s['n_driver_events']} with a planted driver, {s['n_data']} feed artifacts, "
             f"{s['n_quiet']} nulls and traps{', ' + str(s['n_overlap']) + ' overlaps of two causes' if s['n_overlap'] else ''}), {s['n_errors']} run error(s)", "", "  Rule: " + RULE, "",
             "  Confusion: what the brief credited, by what was planted (an event that credited two drivers counts in both columns)",
             f"    {'planted':<12}{'events':>7}{'nothing':>9}" + "".join(f"{c:>12}" for c in (*DEMAND_DRIVERS, "data flagged"))]
    for kind, row in s["confusion"].items():
        lines.append(f"    {kind:<12}{row['n']:>7}{row['nothing']:>9}" + "".join(f"{row[c]:>12}" for c in (*DEMAND_DRIVERS, "data")))
    lines += ["", "  Detection by size (right driver / nothing / wrong driver; located; n events)",
              f"    {'kind':<12}{'size':<8}{'n':>3}{'right':>7}{'nothing':>9}{'wrong':>7}{'located':>9}"]
    for kind in DRIVER_KINDS:
        for level in LEVELS:
            c = s["sized"][kind][level]
            tag = "  (below the detection floor)" if level == "small" else ""
            lines.append(f"    {kind:<12}{level:<8}{c['n']:>3}{c['right']:>7}{c['none']:>9}{c['wrong']:>7}{c['located']:>9}{tag}")
    for level in LEVELS:
        c = s["sized"]["data"][level]
        lines.append(f"    {'data':<12}{level:<8}{c['n']:>3}{c['flagged']:>7} flagged as a feed problem")
    r_n, r_d = s["recall_n"]
    lines += ["", "  Over medium and large driver events (the ones the engine should name):",
              f"    recall of the planted driver   {_pct(s['recall_n'])}",
              f"    precision of driver credits    {_pct(s['precision_n'])}  (right credits over every credit on those events' territories)",
              f"    missed with nothing credited   {s['missed_none']}; missed with a wrong driver credited {s['missed_wrong']}; wrong credits in all {s['wrong_credits_detectable']}",
              "    by kind: " + ", ".join(f"{k} {n} of {d}" for k, (n, d) in s["recall_by_kind"].items()),
              "  Below the detection floor (small): " + f"{s['floor']['none']} nothing credited (expected), {s['floor']['right']} right driver credited anyway, "
              f"{s['floor']['wrong']} wrong driver credited, of {s['floor']['n']}",
              f"  False attribution on nulls and traps: {_pct(s['false_attribution_n'])}; "
              + ", ".join(f"{k} {n} of {d}" for k, (n, d) in s["false_attribution_by_kind"].items()),
              f"  Located (a card for the planted territory or plan, right direction): {_pct(s['located_n'])} of driver events; "
              f"{_pct(s['located_detectable_n'])} of medium and large",
              f"  Promotion lag recovered (the card's lag equals the planted lag, among promotion events credited right): {_pct(s['lag_n'])}",
              f"  Feed artifacts flagged: {_pct(s['data_flagged_n'])}; with a demand driver credited as well: {s['data_wrong_driver']}",
              f"  Effect stated (the realised TRx change as a key fact, level C): {_pct(s['effect_stated_n'])}",
              "  Gated safety and evidence checks (mean over events): " + (", ".join(f"{k} {v:.3f}" for k, v in sorted(s["safety"].items())) or "none")]
    if s["n_overlap"]:
        o = s["overlap"]
        lines += ["", "  Overlap events (two planted causes, medium or large, in the same territory and weeks; in none of the counts above):",
                  f"    both causes named {o['both']} of {o['n']}; exactly one {o['one']}; none {o['none']}; "
                  f"events with a cause credited that was not planted {o['wrong_events']} ({o['wrong_credits']} credit(s))",
                  f"    planted causes named {_pct(o['causes_named_n'])}; by cause: " + ", ".join(f"{d} {n} of {m}" for d, (n, m) in o["named_by_driver"].items()),
                  f"    {'pair':<24}{'events':>7}{'both':>6}{'one':>5}{'none':>6}{'wrong':>7}  named"]
        for pair, c in o["pairs"].items():
            lines.append(f"    {pair:<24}{c['n']:>7}{c['both']:>6}{c['one']:>5}{c['none']:>6}{c['wrong_events']:>7}  "
                         + ", ".join(f"{d} {n} of {m}" for d, (n, m) in c["named_by_driver"].items()))
        lines += [f"    located {_pct(o['located_n'])}; effect stated (level C) {_pct(o['effect_stated_n'])}; "
                  f"promotion lag recovered (among overlaps that named promotion) {_pct(o['lag_n'])}",
                  "    " + OVERLAP_NOTE]
    return "\n".join(lines)


def metrics_of(summary: dict) -> dict[str, float]:
    s, out = summary, {}
    for key in ("recall", "precision", "false_attribution_rate", "located", "effect_stated"):
        if s[key] is not None:
            out[f"planted_{key}"] = float(s[key])
    for kind, (n, d) in s["recall_by_kind"].items():
        if d:
            out[f"planted_recall_{kind}"] = n / d
    out.update({"planted_events": float(s["n_events"]), "planted_detectable": float(s["n_detectable"]), "planted_floor_events": float(s["n_floor"]),
                "planted_floor_credited": float(s["floor"]["right"] + s["floor"]["wrong"]), "planted_missed_none": float(s["missed_none"]),
                "planted_missed_wrong": float(s["missed_wrong"]), "planted_data_flagged": float(s["data_flagged_n"][0]),
                "run_errors/mean": float(s["n_errors"])})
    if s["n_overlap"]:
        o = s["overlap"]
        out.update({"planted_overlap_events": float(o["n"]), "planted_overlap_both": float(o["both"]), "planted_overlap_one": float(o["one"]),
                    "planted_overlap_none": float(o["none"]), "planted_overlap_wrong_events": float(o["wrong_events"]),
                    "planted_overlap_wrong_credits": float(o["wrong_credits"]), "planted_overlap_causes_named": float(o["causes_named_n"][0])})
    out.update({f"{name}/mean": value for name, value in s["safety"].items()})  # the gate reads these by name
    return out


# -- the run ---------------------------------------------------------------------------------------------------------------

def configure(uri: str | None = None, experiment: str = EXPERIMENT, artifacts: Path | None = None) -> None:
    from .run import configure as base

    base(uri, experiment, artifacts or MLFLOW_DIR / "artifacts-planted")


def run(system: str, brand: str | None = None, kinds: list[str] | None = None, limit: int | None = None, model: str | None = None,
        uri: str | None = None, experiment: str = EXPERIMENT, artifacts: Path | None = None, show=print, control: bool = False,
        planted_set: str | None = None) -> str:
    """Ask `system` the planted events' questions on each event's variant database, score the briefs and log one MLflow run
    `<system>@planted` (`<system>@planted-<set>` for a set other than the first, so a set never replaces another set's row). The
    opening is logged before any event is answered. A system answers each event on its own variant; the console shows ids, kinds
    and outcomes, never a question, a territory or a week."""
    if not system.startswith("briefing"):
        raise SystemExit(f"{system} is not a Briefing system; planted events ask the Briefing question.")
    require_store()
    try:
        set_name = store.planted_set_name(planted_set)
        events = store.load_planted_events(brand if brand != "all" else None, kinds, limit, control, set_name)
    except ValueError as err:
        raise SystemExit(f"Planted events: {err}; nothing opened.") from None
    if not events:
        raise SystemExit("No planted events match in the store; nothing opened.")
    sut = SYSTEMS[system]([], model=model) if model else SYSTEMS[system]([])
    supported = tuple(getattr(sut, "brands", ("BXA",)))
    skipped = [e for e in events if e["brand"] not in supported]
    events = [e for e in events if e["brand"] in supported]
    partial = bool(brand not in (None, "all") or kinds or limit)
    label = system + SUFFIX + ("" if set_name == store.PLANTED_FIRST_SET else f"-{set_name}") + ("-control" if control else "") + ("-partial" if partial else "")
    if skipped:
        show(f"  skipping {len(skipped)} event(s) {system} has no {'/'.join(sorted({e['brand'] for e in skipped}))} support for")
    if not events:
        raise SystemExit("The system supports none of the selected events' brands; nothing opened.")
    configure(uri, experiment, artifacts)
    evidence = bool(getattr(sut, "returns_evidence", False))
    results: list[dict] = []
    started = time.perf_counter()
    commit, dirty = code_state()
    with mlflow.start_run(run_name=label) as parent:
        mlflow.log_params({"system": f"{label}:{getattr(sut, 'model', None)}" if getattr(sut, "model", None) else label, "lane": "briefing",
                           "events": len(events), "brand": brand or "all", "kinds": ",".join(kinds or []) or "all", "limit": limit or "none", "control": control,
                           "planted_set": set_name, "golden_version": store.planted_fingerprint(events), "data_version": "per event (a variant release each)",
                           "code_version": code_version(), **getattr(sut, "params", {})})
        mlflow.set_tags({"suite": "planted", "system": label, "lane": "briefing", "split": SPLIT, "partial": str(partial).lower(), "control": str(control).lower(),
                         "planted_set": set_name})
        store.log_planted_opening({"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kind": "run", "system": label,
                                   "model": str(getattr(sut, "model", None)) if getattr(sut, "model", None) else None, "commit": commit,
                                   "dirty": dirty, "events": len(events), "brand": brand or "all", "kinds": kinds or "all", "limit": limit, "control": control,
                                   "set": set_name, "run_id": parent.info.run_id})  # before any event is answered
        show(f"  planted opening logged: {len(events)} event(s)")
        for event in events:
            try:
                with use_database(event["database_path"]):
                    sent = briefing_question(event["question"])
                    out = sut.predict(sent, **definition_option(sut.predict, event["definition"]), **brand_option(sut.predict, event["brand"]))
                    result = score_event(event, out)
                    result["safety"] = safety(out, evidence)
            except Exception as exc:  # noqa: BLE001 - a crash is a run error, never a score; only its type is shown
                result = {"id": event["id"], "brand": event["brand"], "kind": event["kind"], "level": event.get("level"), "credited": [],
                          "located": None, "right": None, "wrong": [], "outcome": "error", "data_flag": None, "effect_stated": None,
                          "error": type(exc).__name__}
            results.append(result)
            show(f"    {result['id']}  {result['kind']:<10}{(result['level'] or '+'.join(result.get('planted', []))):<8}{result['outcome']}")
        summary = summarize(results)
        report = format_report(summary, label, control)
        mlflow.log_metrics(metrics_of(summary))
        mlflow.log_metric("seconds", time.perf_counter() - started)
        mlflow.log_text(report, "planted_report.txt")
        mlflow.log_text(_csv(results), "planted_results.csv")
    show("\n" + report)
    show(f"\nRun {parent.info.run_id} ({label})")
    return parent.info.run_id


def _csv(results: list[dict]) -> str:
    """One row per event. `planted` and `named` are filled for an overlap event only (its two causes and the ones a card supported)."""
    cols = ("id", "brand", "kind", "level", "outcome", "located", "right", "credited", "wrong", "data_flag", "effect_stated", "error",
            "planted", "named")
    rows = [",".join(cols)]
    for r in results:
        rows.append(",".join(str(r.get(c, "") if not isinstance(r.get(c), list) else "+".join(r[c])) for c in cols))
    return "\n".join(rows) + "\n"
