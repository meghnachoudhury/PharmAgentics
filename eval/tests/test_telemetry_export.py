"""The per-case block of the telemetry export: ids, labels, scores and marks only (core-011 FR-009)."""
import json

from eval.harness.scorers import kind_of
from eval.harness.telemetry_export import _labels, cases_block, export

LABELS = {
    "C-1": {"lane": "briefing", "story": "US-1", "persona": "P1 Commercial Analyst"},
    "C-2": {"lane": "briefing", "story": "US-2", "persona": "P1 Commercial Analyst"},
    "F-1": {"lane": "forecast", "story": "FE-1", "persona": "CA Commercial Analyst"},
}
INSIGHTS = {
    "generated": "2026-11-22T10:00:00+00:00",
    "systems": {
        "briefing_scripted": {"runs": [{"run_id": "aaaaaaaa11", "started": "2026-11-20T10:00+00:00", "golden_version": "g1"},
                                       {"run_id": "bbbbbbbb22", "started": "2026-11-21T10:00+00:00", "golden_version": "g1"}],
                              "scorers": ["claims_reconcile", "golden_number_recall", "ragas_faithfulness"]},
        "reference": {"runs": [{"run_id": "cccccccc33", "started": "2026-11-21T11:00+00:00", "golden_version": "g1"}],
                      "scorers": ["claims_reconcile"]},
    },
    "matrix": {
        "briefing_scripted": {"C-1": {"claims_reconcile": [1.0, 1.0], "golden_number_recall": [0.0, 0.0]},
                              "C-2": {"claims_reconcile": [1.0, 0.5], "golden_number_recall": [0.5, None]},
                              "ZZ-9": {"claims_reconcile": [1.0, 1.0]}},
        "reference": {"C-1": {"claims_reconcile": [1.0]}, "F-1": {"claims_reconcile": [1.0]}},
    },
    "stuck": [{"system": "briefing_scripted", "story": "US-1", "case": "C-1", "scorer": "golden_number_recall", "runs": 2}],
    "fallen": [{"system": "briefing_scripted", "story": "US-2", "case": "C-2", "scorer": "claims_reconcile",
                "previous": 1.0, "latest": 0.5, "drop": 0.5, "previous_run": "a", "latest_run": "b"}],
}


def _system(block, name, lane="briefing"):
    return next(s for s in block["systems"] if s["system"] == name and s["lane"] == lane)


def test_block_holds_latest_scores_and_marks_per_case():
    s = _system(cases_block(INSIGHTS, LABELS), "briefing_scripted")
    assert s["run_id"] == "bbbbbbbb" and not s["control"]
    assert s["scorers"] == ["claims_reconcile", "golden_number_recall"] and s["report_only"] == []
    c1, c2 = s["rows"]
    assert c1 == {"case": "C-1", "story": "US-1", "persona": "P1 Commercial Analyst",
                  "scores": {"claims_reconcile": 1.0, "golden_number_recall": 0.0},
                  "stuck": ["golden_number_recall"], "fallen": []}
    assert c2["scores"] == {"claims_reconcile": 0.5, "golden_number_recall": None}  # not scored stays null
    assert c2["fallen"] == [{"scorer": "claims_reconcile", "previous": 1.0, "latest": 0.5}]
    assert [r["case"] for r in s["rows"]] == ["C-1", "C-2"]  # a case with no golden label is left out


def test_controls_are_flagged_and_split_by_lane():
    block = cases_block(INSIGHTS, LABELS)
    assert _system(block, "reference")["control"] and _system(block, "reference", "forecast")["rows"][0]["case"] == "F-1"


def test_judge_scorers_are_marked_report_only():
    insights = {**INSIGHTS, "matrix": {"briefing_scripted": {"C-1": {"ragas_faithfulness": [0.9]}}}}
    s = _system(cases_block(insights, LABELS), "briefing_scripted")
    assert s["report_only"] == ["ragas_faithfulness"]


def test_block_carries_no_golden_text():
    block = cases_block(INSIGHTS, _labels() | LABELS)
    allowed_row = {"case", "story", "persona", "scores", "stuck", "fallen"}
    for s in block["systems"]:
        assert set(s) == {"system", "lane", "control", "run_id", "started", "golden_version", "scorers", "kinds", "units", "report_only", "rows"}
        assert all(set(r) == allowed_row for r in s["rows"])
    # Nothing from a real golden case beyond its id, story id and persona label reaches the block.
    from eval.harness.cases import load_cases

    text = json.dumps(block)
    for c in load_cases():
        assert c.question not in text and c.given not in text and c.story_text not in text


def test_export_writes_cases_when_insights_are_given(tmp_path, monkeypatch):
    monkeypatch.setattr("eval.harness.telemetry_export._labels", lambda: LABELS)
    out = tmp_path / "t.json"
    snap = export(out, uri=f"sqlite:///{(tmp_path / 'none.db').as_posix()}", insights=INSIGHTS)
    assert json.loads(out.read_text(encoding="utf-8"))["cases"] == snap["cases"]
    assert {s["system"] for s in snap["cases"]["systems"]} == {"briefing_scripted", "reference"}


def test_every_system_names_the_kind_of_each_column():
    for s in cases_block(INSIGHTS, LABELS)["systems"]:
        assert s["kinds"] == {k: kind_of(k) for k in s["scorers"]}
    s = _system(cases_block(INSIGHTS, LABELS), "briefing_scripted")
    assert s["kinds"] == {"claims_reconcile": "code", "golden_number_recall": "code"}
    assert "numbers_lost" not in s["scorers"]  # the scripted baseline is the reference, not an agent


def test_agent_systems_carry_numbers_lost_as_an_agent_column():
    insights = {
        **INSIGHTS,
        "systems": {**INSIGHTS["systems"],
                    "briefing_agent:m": {"runs": [{"run_id": "dddddddd44", "started": "2026-11-22T10:00+00:00", "golden_version": "g1"}],
                                         "scorers": ["key_fact_recall", "must_not_say"]}},
        "matrix": {**INSIGHTS["matrix"], "briefing_agent:m": {"C-1": {"key_fact_recall": [0.5], "must_not_say": [1.0]},
                                                               "C-2": {"must_not_say": [1.0]}}},
        "numbers_lost": [{"system": "briefing_agent:m", "case": "C-1", "scripted": 1.0, "agent": 0.5, "lost": 0.5}],
    }
    block = cases_block(insights, LABELS)
    s = _system(block, "briefing_agent:m")
    assert s["scorers"] == ["key_fact_recall", "must_not_say", "numbers_lost"]
    assert s["kinds"] == {"key_fact_recall": "code", "must_not_say": "safety", "numbers_lost": "agent"}
    c1, c2 = s["rows"]
    assert c1["scores"]["numbers_lost"] == 0.5
    assert c2["scores"]["numbers_lost"] is None  # not computable stays null
    assert "numbers_lost" not in _system(block, "briefing_scripted")["rows"][0]["scores"]


def test_every_system_names_the_unit_of_each_column():
    from eval.harness.scorers import unit_of

    insights = {**INSIGHTS, "systems": {"briefing_scripted": {**INSIGHTS["systems"]["briefing_scripted"],
                                                              "scorers": ["claims_reconcile", "false_drivers", "brief_words", "needed_revision"]}},
                "matrix": {"briefing_scripted": {"C-1": {"claims_reconcile": [1.0], "false_drivers": [1.0], "brief_words": [430.0],
                                                         "needed_revision": [0.0]}}}}
    s = _system(cases_block(insights, LABELS), "briefing_scripted")
    assert s["units"] == {"claims_reconcile": "share", "false_drivers": "count", "brief_words": "count", "needed_revision": "flag"}
    assert unit_of("judge_anything") == "share"


def test_export_builds_cases_from_the_store_behind_the_uri(tmp_path, monkeypatch):
    from eval.harness import telemetry_export as module

    seen = []
    monkeypatch.setattr(module, "build", lambda stores, pairs, **kw: seen.append(list(stores)) or INSIGHTS)
    monkeypatch.setattr(module, "_labels", lambda: LABELS)
    db = tmp_path / "other.db"
    snap = export(tmp_path / "t.json", uri=f"sqlite:///{db.as_posix()}")
    assert seen == [[db]] and "cases" in snap  # the store named by the uri, not the default one


def test_the_store_behind_a_uri():
    from eval.harness.insights import DEFAULT_STORE
    from eval.harness.telemetry_export import _store_for

    assert _store_for(None) == DEFAULT_STORE
    assert _store_for("sqlite:///C:/x/y.db").as_posix() == "C:/x/y.db"
    assert _store_for("http://mlflow.example") is None and _store_for("file:///x") is None


def test_run_carries_the_pooled_recalls_the_targets_use():
    """core-011 FR-019 to FR-021: the pooled recalls and target flags are logged without "/mean"; the snapshot keeps them."""
    from types import SimpleNamespace

    from eval.harness.telemetry_export import _run
    run = SimpleNamespace(
        info=SimpleNamespace(run_id="abcdef0123456789", start_time=0, end_time=60000),
        data=SimpleNamespace(params={"system": "briefing_scripted", "cases": "32"}, tags={"lane": "briefing"},
                             metrics={"key_fact_recall/mean": 0.95, "key_fact_recall_pooled": 1.0, "finding_recall_pooled": 0.9706,
                                      "key_fact_target_met": 1.0, "over_word_budget": 8.0, "some_other_total": 3.0}))
    m = _run(run)["metrics"]
    assert m["key_fact_recall"] == 0.95 and m["key_fact_recall_pooled"] == 1.0 and m["finding_recall_pooled"] == 0.9706
    assert m["key_fact_target_met"] == 1.0 and m["over_word_budget"] == 8.0
    assert "some_other_total" not in m  # only the named run-level scores, nothing else unaveraged


def test_a_mistyped_store_fails_instead_of_creating_an_empty_one(tmp_path):
    import pytest

    missing = tmp_path / "nope" / "mlflow.db"
    with pytest.raises(FileNotFoundError):
        export(tmp_path / "out.json", stores=[missing])
    assert not missing.exists()


# The run-level rules of the export (the Evaluation page reads them): a re-scored run is a baseline and never the
# latest; a held-out run has run-level scores only; a run says which scoring rule it was scored with.
LEVELS = {"key_fact_recall/mean": 0.9, "key_fact_recall_pooled": 0.85, "key_fact_recall_visible_pooled": 0.9,
          "key_fact_recall_anywhere_pooled": 1.0, "finding_recall_pooled": 1.0, "checks_unrun/mean": 0.0}
EARLIER = {"key_fact_recall/mean": 1.0, "key_fact_recall_pooled": 1.0, "finding_recall_pooled": 1.0}


def _log(uri, system, metrics, *, rescored_from=None, split=None, cases=24, parent=None):
    import mlflow

    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment("pharmagentics-golden")
    tags = {"suite": "golden", "system": system, "lane": "briefing"}
    tags |= {"rescored_from": rescored_from} if rescored_from else {}
    tags |= {"split": split} if split else {}
    with mlflow.start_run(tags=tags) as run:
        mlflow.log_params({"system": system, "lane": "briefing", "cases": cases})
        mlflow.log_metrics(metrics)
    return run.info.run_id[:8]


def _store(tmp_path):
    uri = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    ran = _log(uri, "briefing_scripted", EARLIER)
    ran2 = _log(uri, "briefing_scripted", LEVELS)
    again = _log(uri, "briefing_scripted", LEVELS, rescored_from=ran)  # newest of all, but it never ran the system
    held = _log(uri, "briefing_scripted@heldout", LEVELS, split="holdout", cases=8)
    return uri, {"earlier": ran, "newer": ran2, "rescored": again, "held": held}


def test_a_rescored_run_is_a_baseline_and_never_the_latest(tmp_path):
    uri, ids = _store(tmp_path)
    snap = export(tmp_path / "t.json", uri=uri, insights={"systems": {}})
    runs = {r["run_id"]: r for r in snap["runs"]}
    copy = runs[ids["rescored"]]
    assert copy["baseline"] is True and copy["rescored_from"] == ids["earlier"]
    assert "baseline" not in runs[ids["newer"]] and "rescored_from" not in runs[ids["newer"]]
    assert [r["run_id"] for r in snap["latest"]] == [ids["newer"]]  # newest run that ran the system, not the newest row


def test_a_held_out_run_is_left_out_unless_asked_and_has_run_level_scores_only(tmp_path):
    uri, ids = _store(tmp_path)
    plain = export(tmp_path / "a.json", uri=uri, insights={"systems": {}})
    assert ids["held"] not in {r["run_id"] for r in plain["runs"]} and "holdout" not in plain
    assert "heldout" not in (tmp_path / "a.json").read_text(encoding="utf-8")
    asked = export(tmp_path / "b.json", uri=uri, insights={"systems": {}}, include_heldout=True)
    held = next(r for r in asked["runs"] if r["run_id"] == ids["held"])
    assert held["split"] == "holdout" and held["cases"] == 8 and held["metrics"]["key_fact_recall_pooled"] == 0.85
    assert [r["run_id"] for r in asked["holdout"]] == [ids["held"]]
    assert ids["held"] not in {r["run_id"] for r in asked["latest"]}  # a held-out score is never a dev "latest"


def test_a_held_out_run_has_no_per_case_row(tmp_path, monkeypatch):
    """The per-case block comes from insights, which never reads a held-out run: with the store as it is, a held-out run
    in the store adds no row, question, fact or answer to the snapshot, whatever the flag."""
    from eval.harness import insights as module
    from eval.harness import telemetry_export as te

    uri, ids = _store(tmp_path)
    seen = []
    real = module._read_store
    monkeypatch.setattr(module, "_read_store", lambda path, exclude=False: seen.append(path) or real(path, exclude))
    monkeypatch.setattr(te, "_labels", lambda: {})
    monkeypatch.setattr(te, "build", lambda stores, pairs, **kw: module.build(stores, [], **kw))
    snap = export(tmp_path / "t.json", uri=uri, include_heldout=True)
    systems = {s["system"] for s in snap["cases"]["systems"]}
    assert not any("heldout" in s for s in systems) and seen
    assert ids["held"] not in {s["run_id"] for s in snap["cases"]["systems"]}


def test_insights_leave_out_rescored_runs_and_do_not_compare_across_scoring_rules(tmp_path):
    from eval.harness import insights as module

    uri, ids = _store(tmp_path)
    db = tmp_path / "m.db"
    kept = module._read_store(db, exclude_rescored=True)
    assert {p["run_id"][:8] for p in kept} == {ids["earlier"], ids["newer"]}
    assert {p["run_id"][:8] for p in module._read_store(db)} == {ids["earlier"], ids["newer"], ids["rescored"]}
    assert {p["run_id"][:8]: p["levels"] for p in kept} == {ids["earlier"]: False, ids["newer"]: True}


def test_a_run_says_which_scoring_rule_it_was_scored_with():
    from types import SimpleNamespace

    from eval.harness.telemetry_export import _run, scoring_version

    assert scoring_version(LEVELS) == "2026-12-08" and scoring_version({"key_fact_recall_pooled": 1.0}) == "before-2026-12-08"
    assert scoring_version({"claims_reconcile": 1.0}) is None  # a run with no key facts has no scoring rule to name
    run = SimpleNamespace(info=SimpleNamespace(run_id="abcdef0123456789", start_time=0, end_time=60000),
                          data=SimpleNamespace(params={"system": "briefing_agent", "cases": "24"}, tags={"lane": "briefing"},
                                               metrics={f"{k}": v for k, v in LEVELS.items()}))
    out = _run(run)
    assert out["scoring_version"] == "2026-12-08"
    run.data.tags["system"] = "reference@BXC"
    assert _run(run)["control"] is True  # a Lipidara control is a control too
    m = out["metrics"]
    assert m["key_fact_recall_visible_pooled"] == 0.9 and m["key_fact_recall_anywhere_pooled"] == 1.0 and m["checks_unrun"] == 0.0


def test_the_bundled_snapshot_has_no_case_text_for_held_out_runs():
    from pathlib import Path

    from eval.harness.telemetry_export import OUT

    snap = json.loads(Path(OUT).read_text(encoding="utf-8"))
    held = [r for r in snap["runs"] if r.get("split") == "holdout"]
    for r in held:
        assert set(r["metrics"]) and "cases" in r and isinstance(r["cases"], int)
    assert not any("heldout" in s["system"] for s in snap.get("cases", {}).get("systems", []))
    assert {r["run_id"] for r in snap.get("holdout", [])} <= {r["run_id"] for r in held}
    assert all(r.get("baseline") is None or r["rescored_from"] for r in snap["runs"])
    assert not any(r.get("baseline") for r in snap["latest"])
