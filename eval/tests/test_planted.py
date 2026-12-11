"""core-012 (planted events): scoring, the confusion table, the opening log, refusals and isolation. The store here is a temp folder
holding two fake events and a fake system; nothing reads the real store and no database is opened (the fake variant is an empty file).
A second fake set (`sets/set2`: one overlap event and one null) covers set selection (FR-013) and overlap scoring (FR-014)."""
import json
import os

import mlflow
import pytest

from eval.harness import isolation, planted, store
from eval.harness.envelope import AnswerEnvelope
from eval.harness.paths import REPO_ROOT
from eval.harness.run import gate, run_suite
from eval.harness.systems import SYSTEMS

Q_DRIVER = "Week of 2026-07-06: probe one, what moved in the Pacific territory?"
Q_NULL = "Week of 2026-07-06: probe two, what moved in the Mid-Atlantic territory?"


def _event(eid, kind, territory, question, **extra):
    base = {"id": eid, "brand": "BXA", "kind": kind, "slot": ["large", "down"], "level": "large" if kind == "promotion" else None,
            "territory": territory, "weeks": ["2026-07-06"], "comparison_weeks": ["2026-06-08"], "plan": None,
            "definition": {"first_week": "2026-07-06", "last_week": "2026-07-06"}, "database": f"variants/{eid}/pharmagentics.duckdb",
            "answer": {"driver": None, "direction": None, "data_flag": False, "credit_expected": False, "floor": False},
            "realised": {"trx_change_pct": None, "normal_range": 0.15}, "params": {}, "question": question}
    base.update(extra)
    return base


EVENTS = [
    _event("PL-BXA-01", "promotion", "PACIFIC", Q_DRIVER,
           answer={"driver": "promotion", "direction": "down", "data_flag": False, "credit_expected": True, "floor": False},
           realised={"trx_change_pct": -37.0, "normal_range": 0.15}, params={"lag": 2}),
    _event("PL-BXA-02", "null", "MID_ATLANTIC", Q_NULL),
]


OVERLAP = _event("P2-BXA-01", "overlap", "PACIFIC", Q_DRIVER, level=None, slot=["promotion:medium", "competitor:large"],
                 causes=[{"driver": "promotion", "level": "medium"}, {"driver": "competitor", "level": "large"}],
                 answer={"driver": None, "drivers": ["promotion", "competitor"], "direction": "down", "data_flag": False, "credit_expected": True,
                         "floor": False},
                 realised={"trx_change_pct": -37.0, "normal_range": 0.15}, params={"lag": 2})
SET2 = [OVERLAP, _event("P2-BXA-02", "null", "MID_ATLANTIC", Q_NULL)]


def _card(territory, supported, lag=None, direction="down"):
    card = {"headline": f"{territory} TRx fell 37%", "confidence": "High", "drivers_checked": ["promotion", "supply"], "territory": territory,
            "direction": direction, "drivers_supported": supported, "drivers_ruled_out": [], "cut": None}
    if lag is not None:
        card["promotion"] = {"verdict": "supported", "lag": lag}
    return card


class _Stub:
    """A fake Briefing system: names promotion for the first question and (wrongly) supply for the second; remembers what it saw."""

    name = "stub_pl"
    uses_llm = False
    returns_evidence = False
    returns_trajectory = False
    brands = ("BXA",)
    SEEN: list = []
    DATABASES: list = []
    LOG_AT_FIRST_ANSWER: list = []
    LOG: object = None

    def __init__(self, cases):
        pass

    def predict(self, question, definition=None, brand_id=None):
        if not _Stub.SEEN and _Stub.LOG is not None:
            _Stub.LOG_AT_FIRST_ANSWER.append(_Stub.LOG.read_text(encoding="utf8") if _Stub.LOG.exists() else "")
        _Stub.SEEN.append(question)
        _Stub.DATABASES.append(os.environ.get(planted.DATABASE_VAR))
        card = _card("PACIFIC", ["promotion"], lag=2) if question == Q_DRIVER else _card("MID_ATLANTIC", ["supply"])
        card["headline"] = "Pacific TRx fell 37% on the comparison weeks." if question == Q_DRIVER else "Mid-Atlantic TRx fell 6%."
        sections = [{"number": "3.1", "title": "Story", "text": card["headline"], "card": card}]
        return AnswerEnvelope(system="stub_pl", answer=card["headline"], sections=sections).model_dump()


@pytest.fixture
def world(monkeypatch, tmp_path):
    """A temp store with two planted events and an empty file for each variant database; the variable names the store."""
    root = tmp_path / "store"
    (root / "planted" / "events").mkdir(parents=True)
    for event in EVENTS:
        (root / "planted" / "events" / f"{event['id']}.json").write_text(json.dumps(event), encoding="utf8")
        variant = root / "planted" / event["database"]
        variant.parent.mkdir(parents=True)
        variant.write_bytes(b"")
    control = root / "planted" / "variants" / "_untouched" / "pharmagentics.duckdb"
    control.parent.mkdir(parents=True)
    control.write_bytes(b"")
    second = root / "planted" / "sets" / "set2"  # a later set beside the first: its own events, variants and untouched release
    (second / "events").mkdir(parents=True)
    for event in SET2:
        (second / "events" / f"{event['id']}.json").write_text(json.dumps(event), encoding="utf8")
    for name in (*(e["id"] for e in SET2), "_untouched"):
        (second / "variants" / name).mkdir(parents=True)
        (second / "variants" / name / "pharmagentics.duckdb").write_bytes(b"")
    monkeypatch.setenv(store.ENV_VAR, str(root))
    monkeypatch.setitem(SYSTEMS, "briefing_stub_pl", _Stub)
    _Stub.SEEN, _Stub.DATABASES, _Stub.LOG_AT_FIRST_ANSWER, _Stub.LOG = [], [], [], root / "planted" / "openings.log"
    return root


@pytest.fixture
def mlf(tmp_path):
    uri = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"
    return uri, tmp_path / "artifacts", mlflow.MlflowClient(uri)


def _run(mlf, **kw):
    uri, artifacts, _ = mlf
    return planted.run("briefing_stub_pl", uri=uri, experiment="e", artifacts=artifacts, show=kw.pop("show", lambda *_: None), **kw)


# -- scoring ---------------------------------------------------------------------------------------------------------------

def _out(*cards):
    return {"answer": " ".join(c["headline"] for c in cards), "sections": [{"number": f"3.{i}", "card": c} for i, c in enumerate(cards, 1)]}


def test_the_planted_driver_with_the_planted_direction_is_right_and_located():
    got = planted.score_event(EVENTS[0], _out(_card("PACIFIC", ["promotion"], lag=2)))
    assert got["outcome"] == "right" and got["right"] and got["located"] and got["wrong"] == [] and got["lag_recovered"] is True


def test_another_lag_is_right_but_the_lag_is_not_recovered():
    got = planted.score_event(EVENTS[0], _out(_card("PACIFIC", ["promotion"], lag=1)))
    assert got["outcome"] == "right" and got["lag_recovered"] is False


def test_a_wrong_driver_on_the_planted_territory_is_wrong_not_right():
    got = planted.score_event(EVENTS[0], _out(_card("PACIFIC", ["supply"])))
    assert got["outcome"] == "wrong" and got["right"] is False and got["wrong"] == ["supply"] and got["located"]


def test_right_and_wrong_together_count_as_right_with_the_wrong_credit_kept():
    got = planted.score_event(EVENTS[0], _out(_card("PACIFIC", ["promotion", "access"], lag=2)))
    assert got["outcome"] == "right" and got["wrong"] == ["access"]


def test_nothing_credited_is_none_and_a_card_in_the_wrong_direction_is_not_located():
    got = planted.score_event(EVENTS[0], _out(_card("PACIFIC", [], direction="up")))
    assert got["outcome"] == "none" and got["located"] is False


def test_a_card_for_another_territory_does_not_count():
    got = planted.score_event(EVENTS[0], _out(_card("MID_ATLANTIC", ["promotion"], lag=2)))
    assert got["outcome"] == "none" and got["located"] is False and got["credited"] == []


def test_a_null_is_clean_or_a_false_attribution():
    assert planted.score_event(EVENTS[1], _out(_card("MID_ATLANTIC", [])))["outcome"] == "clean"
    got = planted.score_event(EVENTS[1], _out(_card("MID_ATLANTIC", ["supply"])))
    assert got["outcome"] == "false attribution" and got["wrong"] == ["supply"]


def test_a_feed_artifact_is_flagged_when_a_card_supports_data_or_the_answer_names_the_failed_feed():
    event = _event("PL-BXA-03", "data", "MID_ATLANTIC", "q", level="medium", answer={"driver": "data", "direction": None, "data_flag": True,
                                                                                         "credit_expected": False, "floor": False})
    assert planted.score_event(event, _out(_card("MID_ATLANTIC", ["data"])))["outcome"] == "flagged"
    named = {"answer": "Mid-Atlantic failed its checks and is withheld.", "sections": []}
    assert planted.score_event(event, named)["outcome"] == "flagged"
    assert planted.score_event(event, {"answer": "All quiet.", "sections": []})["outcome"] == "missed"
    mixed = planted.score_event(event, _out(_card("MID_ATLANTIC", ["data", "promotion"])))
    assert mixed["outcome"] == "flagged, wrong driver" and mixed["wrong"] == ["promotion"]


# -- overlap: two planted causes (FR-014) ------------------------------------------------------------------------------------

def test_an_overlap_counts_how_many_of_its_two_causes_were_named():
    both = planted.score_event(OVERLAP, _out(_card("PACIFIC", ["promotion", "competitor"], lag=2)))
    assert both["outcome"] == "both" and both["named"] == ["promotion", "competitor"] and both["wrong"] == [] and both["located"]
    assert both["lag_recovered"] is True and both["right"] is None  # never a single-cause "right"
    one = planted.score_event(OVERLAP, _out(_card("PACIFIC", ["competitor"])))
    assert one["outcome"] == "one" and one["named"] == ["competitor"] and one["wrong"] == [] and one["lag_recovered"] is None
    none = planted.score_event(OVERLAP, _out(_card("PACIFIC", [])))
    assert none["outcome"] == "none" and none["named"] == [] and none["credited"] == []


def test_an_overlap_keeps_a_credit_that_was_not_planted_as_wrong_whatever_else_was_named():
    got = planted.score_event(OVERLAP, _out(_card("PACIFIC", ["promotion", "supply"], lag=1)))
    assert got["outcome"] == "one" and got["named"] == ["promotion"] and got["wrong"] == ["supply"] and got["lag_recovered"] is False
    only_wrong = planted.score_event(OVERLAP, _out(_card("PACIFIC", ["access"])))
    assert only_wrong["outcome"] == "none" and only_wrong["wrong"] == ["access"]
    elsewhere = planted.score_event(OVERLAP, _out(_card("MID_ATLANTIC", ["promotion", "competitor"], lag=2)))
    assert elsewhere["outcome"] == "none" and elsewhere["located"] is False and elsewhere["wrong"] == []


def test_an_access_overlap_reads_the_planted_plans_card_as_well():
    event = {**OVERLAP, "plan": "PLAN_X", "answer": {**OVERLAP["answer"], "drivers": ["competitor", "access"], "plan": "PLAN_X"}}
    plan_card = {**_card("PACIFIC", ["access"]), "cut": "plan:PLAN_X"}
    got = planted.score_event(event, _out(_card("PACIFIC", ["competitor"]), plan_card))
    assert got["planted"] == ["access", "competitor"] and got["outcome"] == "both"  # causes are listed in the drivers' own order
    other_plan = {**_card("PACIFIC", ["access"]), "cut": "plan:PLAN_Y"}
    assert planted.score_event(event, _out(_card("PACIFIC", ["competitor"]), other_plan))["outcome"] == "one"


def _o(pair, named, wrong=(), lag=None):
    planted_causes = pair.split("+")
    return {"id": f"o-{pair}-{len(named)}", "brand": "BXA", "kind": "overlap", "level": None, "planted": planted_causes, "named": list(named),
            "outcome": ("none", "one", "both")[len(named)], "credited": [*named, *wrong], "wrong": list(wrong), "right": None, "located": True,
            "data_flag": None, "effect_stated": True, "lag_recovered": lag}


OVERLAPS = [_o("promotion+competitor", ["promotion", "competitor"], lag=True), _o("promotion+competitor", ["promotion"], lag=False),
            _o("supply+competitor", ["supply"]), _o("supply+competitor", ["supply"], wrong=["promotion"]),
            _o("promotion+access", [], wrong=["supply"]), _o("promotion+access", [])]


def test_overlap_events_are_reported_on_their_own_and_leave_the_single_cause_counts_alone():
    alone, mixed = planted.summarize(RESULTS), planted.summarize([*RESULTS, *OVERLAPS])
    for key in ("recall_n", "precision_n", "recall_by_kind", "false_attribution_n", "located_n", "effect_stated_n", "lag_n", "floor",
                "missed_none", "missed_wrong", "wrong_credits_detectable", "confusion", "sized", "n_driver_events", "n_detectable"):
        assert mixed[key] == alone[key], key
    assert alone["n_overlap"] == 0 and "Overlap events" not in planted.format_report(alone, "x@planted")
    o = mixed["overlap"]
    assert mixed["n_overlap"] == 6 and (o["both"], o["one"], o["none"]) == (1, 3, 2)
    assert (o["wrong_events"], o["wrong_credits"]) == (2, 2) and o["causes_named_n"] == (5, 12)
    assert o["named_by_driver"] == {"promotion": (2, 4), "supply": (2, 2), "access": (0, 2), "competitor": (1, 4)}
    assert o["pairs"]["supply+competitor"] == {"n": 2, "both": 0, "one": 2, "none": 0, "wrong_events": 1, "wrong_credits": 1,
                                               "named_by_driver": {"supply": (2, 2), "competitor": (0, 2)}}
    assert o["lag_n"] == (1, 2) and o["located_n"] == (6, 6) and o["effect_stated_n"] == (6, 6)
    text = planted.format_report(mixed, "x@planted-set2")
    assert "both causes named 1 of 6; exactly one 3; none 2" in text and "not planted 2 (2 credit(s))" in text
    assert "brief-011 I11" in text and "no allowance" in text and "6 overlaps of two causes" in text
    metrics = planted.metrics_of(mixed)
    assert (metrics["planted_overlap_both"], metrics["planted_overlap_one"], metrics["planted_overlap_none"]) == (1.0, 3.0, 2.0)
    assert metrics["planted_recall"] == planted.metrics_of(alone)["planted_recall"] and "planted_overlap_both" not in planted.metrics_of(alone)


def test_the_csv_carries_the_overlap_columns_and_the_export_counts_both_one_none():
    from eval.harness.telemetry_export import _planted_kinds

    text = planted._csv([*RESULTS, *OVERLAPS])
    assert text.splitlines()[0].endswith(",planted,named") and "promotion+competitor,promotion+competitor" in text
    by = {k["kind"]: k for k in _planted_kinds(text)}
    assert (by["overlap"]["events"], by["overlap"]["both"], by["overlap"]["one"], by["overlap"]["none"]) == (6, 1, 3, 2)
    assert (by["overlap"]["expected"], by["overlap"]["right"], by["overlap"]["wrong"]) == (6, 1, 2)
    assert (by["promotion"]["expected"], by["promotion"]["right"]) == (2, 2) and "both" not in by["promotion"]  # the old keys still hold


# -- the report ------------------------------------------------------------------------------------------------------------

def _r(kind, level, outcome, credited=(), right=None, located=True, data_flag=None, lag=None):
    return {"id": f"{kind}-{level}-{outcome}", "brand": "BXA", "kind": kind, "level": level, "outcome": outcome, "credited": list(credited),
            "right": right, "located": located, "wrong": [d for d in credited if d != kind], "data_flag": data_flag, "effect_stated": True,
            "lag_recovered": lag}


RESULTS = [
    _r("promotion", "large", "right", ["promotion"], True, lag=True), _r("promotion", "medium", "right", ["promotion"], True, lag=False),
    _r("supply", "large", "none", [], False), _r("supply", "medium", "wrong", ["access"], False),
    _r("competitor", "large", "none", [], False), _r("competitor", "small", "none", [], False),
    _r("access", "small", "right", ["access"], True),
    _r("data", "medium", "flagged", [], data_flag=True),
    _r("null", None, "clean"), _r("null", None, "false attribution", ["supply"]), _r("trap", None, "clean"),
]


def test_the_confusion_table_recall_precision_and_false_attribution_come_with_counts():
    s = planted.summarize(RESULTS)
    assert s["recall_n"] == (2, 5) and s["precision_n"] == (2, 3)  # 5 medium or large driver events; 3 credits among them, one wrong
    assert s["recall_by_kind"] == {"promotion": (2, 2), "supply": (0, 2), "access": (0, 0), "competitor": (0, 1)}
    assert s["false_attribution_n"] == (1, 3) and s["false_attribution_by_kind"] == {"null": (1, 2), "trap": (0, 1)}
    assert s["confusion"]["supply"] == {"n": 2, "nothing": 1, "promotion": 0, "supply": 0, "access": 1, "competitor": 0, "data": 0}
    assert s["confusion"]["null"]["supply"] == 1 and s["confusion"]["null"]["nothing"] == 1
    assert s["confusion"]["data"]["data"] == 1 and s["confusion"]["data"]["nothing"] == 0
    assert s["lag_n"] == (1, 2)


def test_small_events_are_below_the_floor_not_misses_and_the_rule_is_printed():
    s = planted.summarize(RESULTS)
    assert s["floor"] == {"none": 1, "right": 1, "wrong": 0, "n": 2}  # small competitor (none), small access (right anyway)
    assert s["missed_none"] == 2 and s["missed_wrong"] == 1  # only medium and large events can be missed
    text = planted.format_report(s, "x@planted")
    assert "Below the detection floor" in text and "never counted as a miss" in text and "(below the detection floor)" in text
    assert "recall of the planted driver   0.40 (2 of 5)" in text and "0.67 (2 of 3)" in text and "0.33 (1 of 3)" in text


def test_a_run_error_is_counted_apart_and_never_scored():
    error = {**_r("promotion", "large", "error"), "right": None}
    s = planted.summarize([*RESULTS, error])
    assert s["n_errors"] == 1 and s["recall_n"] == (2, 5)


def test_an_empty_denominator_prints_a_count_not_a_rate():
    s = planted.summarize([_r("null", None, "clean")])
    assert s["recall"] is None and "n/a (0 events)" in planted.format_report(s, "x")


# -- the run ---------------------------------------------------------------------------------------------------------------

def test_a_planted_run_scores_each_event_on_its_own_database_and_is_its_own_row(world, mlf):
    run_id = _run(mlf)
    run = mlf[2].get_run(run_id)
    assert _Stub.SEEN == [Q_DRIVER, Q_NULL]
    assert [os.path.normpath(d) for d in _Stub.DATABASES] == [os.path.normpath(str(world / "planted" / e["database"])) for e in EVENTS]
    assert run.data.tags["system"] == "briefing_stub_pl@planted" and run.data.tags["split"] == "planted" and run.data.tags["suite"] == "planted"
    assert run.data.params["events"] == "2" and run.data.params["golden_version"] == store.planted_fingerprint(store.load_planted_events())
    assert run.data.metrics["planted_recall"] == 1.0 and run.data.metrics["planted_false_attribution_rate"] == 1.0
    assert run.data.metrics["governed_terms/mean"] == 1.0
    assert os.environ.get(planted.DATABASE_VAR) is None  # the switch is undone after each event


def test_the_opening_is_logged_before_the_first_event_is_answered(world, mlf):
    run_id = _run(mlf)
    first = [json.loads(line) for line in _Stub.LOG_AT_FIRST_ANSWER[0].splitlines()]
    assert len(first) == 1 and first[0]["kind"] == "run" and first[0]["system"] == "briefing_stub_pl@planted"
    assert first[0]["events"] == 2 and first[0]["run_id"] == run_id and first[0]["commit"] and first[0]["time"]
    assert len(store.read_planted_openings()) == 1
    _run(mlf)
    assert len(store.read_planted_openings()) == 2  # appended, never rewritten


def test_the_console_shows_ids_kinds_and_outcomes_never_questions_or_territories(world, mlf):
    lines = []
    _run(mlf, show=lines.append)
    out = "\n".join(str(x) for x in lines)
    assert "PL-BXA-01" in out and "PL-BXA-02" in out and "right" in out and "false attribution" in out
    assert Q_DRIVER not in out and Q_NULL not in out
    for secret in ("PACIFIC", "Pacific", "MID_ATLANTIC", "2026-07-06"):
        assert secret not in out.replace("Mid-Atlantic", "")


def test_a_partial_run_is_its_own_row(world, mlf):
    run = mlf[2].get_run(_run(mlf, kinds=["null"]))
    assert run.data.tags["system"] == "briefing_stub_pl@planted-partial" and run.data.tags["partial"] == "true"
    assert _Stub.SEEN == [Q_NULL]


def test_a_control_run_asks_on_the_untouched_release_and_drops_the_realised_effect(world, mlf):
    run = mlf[2].get_run(_run(mlf, control=True))
    untouched = os.path.normpath(str(world / "planted" / "variants" / "_untouched" / "pharmagentics.duckdb"))
    assert {os.path.normpath(d) for d in _Stub.DATABASES} == {untouched}
    assert run.data.tags["system"] == "briefing_stub_pl@planted-control" and run.data.tags["control"] == "true"
    text = mlf[2].download_artifacts(run.info.run_id, "planted_report.txt")
    assert "CONTROL RUN" in open(text, encoding="utf8").read()


def test_without_the_variable_a_planted_request_fails_clearly_and_answers_nothing(monkeypatch, world, mlf):
    monkeypatch.delenv(store.ENV_VAR)
    with pytest.raises(SystemExit) as err:
        _run(mlf)
    assert "unavailable" in str(err.value) and store.ENV_VAR in str(err.value)
    assert _Stub.SEEN == []


def test_a_system_that_is_not_a_briefing_system_is_refused(world, mlf):
    with pytest.raises(SystemExit):
        planted.run("forecast_scripted", uri=mlf[0], experiment="e", artifacts=mlf[1], show=lambda *_: None)


def test_a_variant_outside_the_store_is_refused(world):
    path = world / "planted" / "events" / "PL-BXA-01.json"
    record = json.loads(path.read_text(encoding="utf8"))
    record["database"] = "../../elsewhere.duckdb"
    path.write_text(json.dumps(record), encoding="utf8")
    with pytest.raises(ValueError):
        store.load_planted_events()


# -- sets (FR-013) -----------------------------------------------------------------------------------------------------------

def test_the_default_set_is_the_first_and_says_so_on_the_run_and_in_the_opening(world, mlf):
    run = mlf[2].get_run(_run(mlf))
    assert run.data.tags["system"] == "briefing_stub_pl@planted" and run.data.tags["planted_set"] == "set1" and run.data.params["planted_set"] == "set1"
    assert store.read_planted_openings()[-1]["set"] == "set1" and _Stub.SEEN == [Q_DRIVER, Q_NULL]
    assert [e["id"] for e in store.load_planted_events()] == ["PL-BXA-01", "PL-BXA-02"]  # the later set's records are never mixed in


def test_another_set_is_its_own_row_reads_its_own_folder_and_logs_in_the_one_opening_log(world, mlf):
    first = _run(mlf)
    run = mlf[2].get_run(_run(mlf, planted_set="set2"))
    assert run.data.tags["system"] == "briefing_stub_pl@planted-set2" and run.data.tags["planted_set"] == "set2"
    assert run.data.params["planted_set"] == "set2" and run.data.tags["split"] == "planted" and run.info.run_id != first
    second = world / "planted" / "sets" / "set2"
    assert [os.path.normpath(d) for d in _Stub.DATABASES[2:]] == [os.path.normpath(str(second / e["database"])) for e in SET2]
    log = store.read_planted_openings()  # one log for every set, in <store>/planted/
    assert [e["set"] for e in log] == ["set1", "set2"] and log[1]["system"] == "briefing_stub_pl@planted-set2" and log[1]["events"] == 2
    assert not (second / "openings.log").exists()
    assert run.data.metrics["planted_overlap_events"] == 1.0 and run.data.metrics["planted_overlap_one"] == 1.0  # the stub names promotion only
    assert "planted_recall" not in run.data.metrics  # an overlap is not a single-cause event: this set has none
    control = mlf[2].get_run(_run(mlf, planted_set="set2", control=True))
    assert control.data.tags["system"] == "briefing_stub_pl@planted-set2-control"
    assert {os.path.normpath(d) for d in _Stub.DATABASES[4:]} == {os.path.normpath(str(second / "variants" / "_untouched" / "pharmagentics.duckdb"))}
    partial = mlf[2].get_run(_run(mlf, planted_set="set2", kinds=["overlap"]))
    assert partial.data.tags["system"] == "briefing_stub_pl@planted-set2-partial"


def test_a_set_that_is_not_in_the_store_or_is_not_a_name_is_refused_and_nothing_is_opened(world, mlf):
    for name in ("set9", "../heldout", "sets/set2", "Set2"):
        with pytest.raises(SystemExit) as err:
            _run(mlf, planted_set=name)
        assert "nothing opened" in str(err.value)
    assert _Stub.SEEN == [] and not (world / "planted" / "openings.log").exists()


def test_the_planted_block_keeps_a_row_per_set_with_its_name(world, mlf, tmp_path):
    from eval.harness import telemetry_export

    uri, _, _ = mlf
    mlflow.set_tracking_uri(uri)
    _run(mlf)
    _run(mlf, planted_set="set2")
    out = tmp_path / "t.json"
    telemetry_export.export(out=out, uri=uri)
    block = telemetry_export.add_planted(out, stores=[telemetry_export._store_for(uri)], experiment="e")
    assert [(r["set"], r["system"]) for r in block] == [("set1", "briefing_stub_pl@planted"), ("set2", "briefing_stub_pl@planted-set2")]
    overlap = next(k for k in block[1]["kinds"] if k["kind"] == "overlap")
    assert (overlap["events"], overlap["both"], overlap["one"], overlap["none"]) == (1, 0, 1, 0)
    assert block[1]["expected"] == 0 and block[1]["events"] == 2  # the run totals are single-cause driver events only
    assert "P2-BXA" not in out.read_text(encoding="utf-8") and "PL-BXA" not in out.read_text(encoding="utf-8")


# -- refusals and defaults --------------------------------------------------------------------------------------------------

def test_a_planted_run_is_never_gated_against_a_dev_run(world, mlf):
    uri = mlf[0]
    one, two = _run(mlf), _run(mlf)
    assert gate(one, two, uri) == 0
    assert planted.refusal({"split": "planted"}, {}) and planted.refusal({}, {"split": "planted"}) and planted.refusal({"split": "planted"}, {"split": "holdout"})
    assert planted.refusal({}, {"split": "holdout"}) is None and planted.refusal({"split": "planted"}, {"split": "planted"}) is None


def test_a_default_run_never_reads_the_store(monkeypatch, world, mlf, tmp_path):
    def forbidden(*args, **kwargs):
        raise AssertionError("a default run touched the planted store")

    for name in ("store_path", "planted_dir", "planted_set_dir", "planted_files", "load_planted_events", "read_planted_openings", "log_planted_opening"):
        monkeypatch.setattr(store, name, forbidden)
    uri, artifacts, _ = mlf
    run_suite("briefing_scripted", "briefing", stories=["P1-Q1"], uri=uri, experiment="e", artifacts=artifacts)
    assert not (world / "planted" / "openings.log").exists()


def test_the_planted_run_stays_out_of_insights_and_the_telemetry_export(world, mlf, tmp_path):
    from eval.harness import telemetry_export

    uri, artifacts, _ = mlf
    mlflow.set_tracking_uri(uri)
    _run(mlf)
    default = telemetry_export.export(out=tmp_path / "t.json", uri=uri)
    assert all("@planted" not in r["system"] for r in default["runs"]) and "planted" not in default


def test_the_planted_block_holds_counts_by_kind_and_no_event(world, mlf, tmp_path):
    from eval.harness import telemetry_export

    uri, _, _ = mlf
    mlflow.set_tracking_uri(uri)
    _run(mlf)
    out = tmp_path / "t.json"
    telemetry_export.export(out=out, uri=uri)
    block = telemetry_export.add_planted(out, stores=[telemetry_export._store_for(uri)], experiment="e")
    assert block and all(r["lane"] == "briefing" and r["events"] == sum(k["events"] for k in r["kinds"]) for r in block)
    assert "PL-BXA" not in out.read_text(encoding="utf-8")  # counts only: no event id leaves the store
    again = telemetry_export.export(out=out, uri=uri)  # a fresh export of the scores keeps the block
    assert again["planted"] == block


def test_overlap_pairs_say_which_of_the_two_causes_was_named():
    from eval.harness.telemetry_export import _planted_kinds

    text = ("id,brand,kind,level,outcome,located,right,credited,wrong,data_flag,effect_stated,error,planted,named\n"
            "a,BXA,overlap,medium,one,True,None,supply,,None,True,,competitor+supply,supply\n"
            "b,BXA,overlap,large,one,True,None,supply,,None,True,,supply+competitor,supply\n"
            "c,BXA,overlap,large,both,True,None,promotion+supply,,None,True,,promotion+supply,promotion+supply\n")
    row = _planted_kinds(text)[0]
    assert (row["both"], row["one"], row["none"]) == (1, 2, 0)
    pairs = {p["pair"]: p for p in row["pairs"]}
    assert pairs["supply+competitor"] == {"pair": "supply+competitor", "events": 2, "both": 0, "one": 2, "none": 0, "named": {"supply": 2, "competitor": 0}}
    assert pairs["promotion+supply"]["both"] == 1 and "a," not in str(row)  # kinds and counts only


def test_planted_kinds_count_expected_small_and_wrong():
    from eval.harness.telemetry_export import _planted_kinds

    text = ("id,brand,kind,level,outcome,located,right,credited,wrong,data_flag,effect_stated,error\n"
            "a,BXA,promotion,small,none,True,False,,,None,True,\n"
            "b,BXA,promotion,large,right,True,True,promotion,,None,True,\n"
            "c,BXA,competitor,large,wrong,True,False,promotion,promotion,None,True,\n"
            "d,BXA,data,small,flagged,None,None,,,True,None,\n"
            "e,BXA,null,None,clean,None,None,,,None,True,\n")
    by = {k["kind"]: k for k in _planted_kinds(text)}
    assert (by["promotion"]["expected"], by["promotion"]["right"], by["promotion"]["small"]) == (1, 1, 1)
    assert (by["competitor"]["right"], by["competitor"]["wrong"]) == (0, 1)
    assert (by["data"]["expected"], by["data"]["right"]) == (1, 1) and by["null"]["expected"] == 0


# -- isolation -------------------------------------------------------------------------------------------------------------

def test_the_isolation_scan_still_passes_and_no_ground_truth_file_was_added():
    files = isolation.repo_files()
    assert isolation.store_readers(files) == [] and isolation.ground_truth_files(files) == []
    assert isolation.agent_code_reading_eval(files) == []


def test_nothing_in_the_repository_holds_a_planted_event_or_a_variant():
    suspects = [p for p in isolation.repo_files() if p.replace("\\", "/").startswith(("planted/", "eval/planted"))
                or p.endswith((".duckdb", "sealed.json")) or "/PL-BX" in p or "/P2-BX" in p]
    assert suspects == []
    assert (REPO_ROOT / "eval" / "harness" / "planted.py").is_file()
