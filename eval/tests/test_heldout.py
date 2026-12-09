"""core-006 FR-008, FR-016 (T020): the held-out split. Every store here is a temp folder with two planted cases; nothing
reads the real store."""
import json
import os

import mlflow
import pytest
import yaml

from eval.harness import heldout, isolation, store
from eval.harness.cases import load_cases
from eval.harness.delta import delta
from eval.harness.envelope import AnswerEnvelope
from eval.harness.paths import DATABASE, GOLDEN_DIR
from eval.harness.rescore import rescore
from eval.harness.run import gate, run_suite
from eval.harness.scorers import TARGETS
from eval.harness.systems import SYSTEMS
from eval.harness import telemetry_export


def _dev_cases(n):
    return [c for c in load_cases("briefing") if c.intent == "brief" and not c.follow_up
            and len([f for f in c.facts if f.role == "must" and isinstance(f.value, (int, float))]) >= 2][:n]


DEV = _dev_cases(2)
QUESTIONS = ["Week of 2026-07-06: held-out probe about the planted case one?", "Week of 2026-07-06: held-out probe about case two?"]


class _Stub:
    """Answers every case with its must numbers in a visible section; remembers what it was asked and what the log held."""

    name = "stub_ho"
    uses_llm = False
    returns_evidence = False
    returns_trajectory = False
    brands = ("BXA",)
    SEEN: list = []
    LOG_AT_FIRST_ANSWER: list = []
    LOG: object = None

    def __init__(self, cases):
        self.by_question = {c.question: c for c in cases}

    def predict(self, question):
        if not _Stub.SEEN and _Stub.LOG is not None:
            _Stub.LOG_AT_FIRST_ANSWER.append(_Stub.LOG.read_text(encoding="utf8") if _Stub.LOG.exists() else "")
        _Stub.SEEN.append(question)
        facts = [f for f in self.by_question[question].facts if f.role == "must" and isinstance(f.value, (int, float))]
        text = " ".join(f"{abs(f.value)}" for f in facts)
        return AnswerEnvelope(system="stub_ho", answer=text, sections=[{"number": "1", "title": "t", "text": text}]).model_dump()


@pytest.fixture
def planted(monkeypatch, tmp_path):
    """A temp store holding two planted held-out cases; the variable names it."""
    root = tmp_path / "store"
    folder = root / "heldout" / "briefing"
    folder.mkdir(parents=True)
    for n, (case, question) in enumerate(zip(DEV, QUESTIONS), 1):
        data = yaml.safe_load((GOLDEN_DIR / "briefing" / f"{case.story}.yaml").read_text(encoding="utf8"))
        data.update(id=f"H-{n:03d}", question=question, split="holdout", story=f"H-{case.story}")
        (folder / f"H-{n:03d}.yaml").write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf8")
    monkeypatch.setenv(store.ENV_VAR, str(root))
    monkeypatch.setitem(SYSTEMS, "stub_ho", _Stub)
    _Stub.SEEN, _Stub.LOG_AT_FIRST_ANSWER, _Stub.LOG = [], [], root / "heldout" / "openings.log"
    return root


@pytest.fixture
def mlf(tmp_path):
    uri = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"
    return uri, tmp_path / "artifacts", mlflow.MlflowClient(uri)


def _run(mlf, heldout_flag=False, **kw):
    uri, artifacts, _ = mlf
    stories = None if heldout_flag else [c.story for c in DEV]
    return run_suite("stub_ho", "briefing", stories=stories, uri=uri, experiment="e", artifacts=artifacts, heldout=heldout_flag, **kw)


def test_a_default_run_never_reads_the_store(monkeypatch, planted, mlf):
    def forbidden(*args, **kwargs):
        raise AssertionError("a default run touched the store")

    for name in ("store_path", "load_heldout_cases", "read_openings", "log_opening", "heldout_files"):
        monkeypatch.setattr(store, name, forbidden)
    run_id = _run(mlf)
    run = mlf[2].get_run(run_id)
    assert run.data.tags["system"] == "stub_ho" and "split" not in run.data.tags  # a dev row, as it always was
    assert set(_Stub.SEEN) == {c.question for c in DEV}
    assert not (planted / "heldout" / "openings.log").exists()


def test_heldout_loads_only_the_store_cases_and_is_its_own_row(planted, mlf):
    run_id = _run(mlf, True)
    run = mlf[2].get_run(run_id)
    assert set(_Stub.SEEN) == set(QUESTIONS)  # the store's cases, none of the dev cases
    assert run.data.tags["system"] == "stub_ho@heldout" and run.data.tags["split"] == "holdout"
    assert run.data.params["split"] == "holdout" and run.data.params["cases"] == "2"
    assert run.data.params["golden_version"] == store.heldout_fingerprint(None) != "unavailable"
    assert run.data.metrics["numbers_match_golden/mean"] == 1.0


def test_the_opening_is_logged_before_the_first_case_is_answered(planted, mlf):
    run_id = _run(mlf, True)
    seen_first = [json.loads(line) for line in _Stub.LOG_AT_FIRST_ANSWER[0].splitlines()]
    assert len(seen_first) == 1  # on disk when the system was first asked
    entry = seen_first[0]
    assert entry["kind"] == "run" and entry["system"] == "stub_ho@heldout" and entry["cases"] == 2
    assert entry["run_id"] == run_id and entry["commit"] and isinstance(entry["dirty"], bool) and entry["time"]
    assert entry["targets"] == TARGETS
    assert len(store.read_openings()) == 1


def test_without_the_variable_a_heldout_request_fails_clearly(monkeypatch, planted, mlf):
    monkeypatch.delenv(store.ENV_VAR)
    with pytest.raises(SystemExit) as err:
        _run(mlf, True)
    assert "unavailable" in str(err.value) and store.ENV_VAR in str(err.value)
    assert _Stub.SEEN == []


def test_the_console_shows_metrics_and_case_ids_not_questions(planted, mlf, capsys):
    _run(mlf, True)
    out = capsys.readouterr().out
    assert "H-001" in out and "H-002" in out and "Held-out cases passed" in out
    assert not any(q in out for q in QUESTIONS)
    assert not any(c.reference_answer[:40] in out for c in DEV)


def test_a_heldout_run_is_never_gated_against_a_dev_run(planted, mlf):
    uri = mlf[0]
    dev, held, held2 = _run(mlf), _run(mlf, True), _run(mlf, True)
    assert gate(held, dev, uri) == 2 and gate(dev, held, uri) == 2
    assert gate(dev, dev, uri) == 0 and gate(held2, held, uri) == 0


def test_rescore_of_a_heldout_run_needs_the_flag_and_logs_an_opening(planted, mlf):
    uri, _, client = mlf
    dev, held = _run(mlf), _run(mlf, True)
    with pytest.raises(SystemExit) as err:
        rescore(held, uri, "e")
    assert "--heldout" in str(err.value)
    with pytest.raises(SystemExit):
        rescore(dev, uri, "e", heldout=True)  # and a dev run is refused with the flag
    before = len(store.read_openings())
    new = rescore(held, uri, "e", heldout=True)
    run = client.get_run(new)
    assert run.data.tags["split"] == "holdout" and run.data.tags["system"] == "stub_ho@heldout" and run.data.tags["rescored_from"] == held
    openings = store.read_openings()
    assert len(openings) == before + 1 and openings[-1]["kind"] == "rescore" and openings[-1]["cases"] == 2
    assert rescore(dev, uri, "e")  # a dev rescore is unchanged and logs no opening
    assert len(store.read_openings()) == before + 1


def test_delta_does_not_mix_a_heldout_run_with_a_dev_run(planted, mlf):
    uri = mlf[0]
    dev, held = _run(mlf), _run(mlf, True)
    with pytest.raises(SystemExit):
        delta(held, dev, uri, log=False, experiment="e")
    with pytest.raises(SystemExit):
        delta(held, held, uri, log=False, experiment="e")  # without --heldout


def test_a_target_loosened_after_the_first_opening_refuses_the_run(monkeypatch, planted, mlf, capsys):
    _run(mlf, True)
    assert store.target_problems(TARGETS) == []
    monkeypatch.setitem(TARGETS, "key_fact_recall", TARGETS["key_fact_recall"] - 0.05)
    assert any("key_fact_recall" in line for line in store.target_problems(TARGETS))
    asked = len(_Stub.SEEN)
    with pytest.raises(SystemExit) as err:
        _run(mlf, True)
    assert "FR-016" in str(err.value) and len(_Stub.SEEN) == asked
    assert heldout.status() == 1 and "LOOSENED" in capsys.readouterr().out
    monkeypatch.setitem(TARGETS, "key_fact_recall", TARGETS["key_fact_recall"] + 0.10)  # tightening is allowed
    assert store.target_problems(TARGETS) == []


def test_status_lists_openings_and_what_changed_since(monkeypatch, planted, mlf, capsys):
    _run(mlf, True)
    real = heldout.changed_since
    monkeypatch.setattr(heldout, "changed_since", lambda commit: ["src/pharmagentics/x.py"])
    assert heldout.status() == 0
    out = capsys.readouterr().out
    assert "stub_ho@heldout" in out and "1 tracked file(s) changed" in out and "src/pharmagentics/x.py" in out
    monkeypatch.setattr(heldout, "changed_since", lambda commit: [])
    heldout.status()
    assert "code since: unchanged" in capsys.readouterr().out
    assert real("0123456789abcdef0123456789abcdef01234567") is None  # a commit this checkout lacks


@pytest.mark.skipif(not DATABASE.exists(), reason="build it with: uv run python src/pharmagentics/data/load_duckdb.py")
def test_check_heldout_prints_counts_only(planted):
    lines: list[str] = []
    assert heldout.check(show=lines.append) == 0
    text = "\n".join(lines)
    assert lines[0].startswith("held-out cases: 2 briefing, 0 forecast")
    assert not any(q in text for q in QUESTIONS) and not any(c.reference_answer[:40] in text for c in DEV)
    assert len(lines) == 3  # three count lines, nothing else


def test_check_heldout_flags_a_clash_with_the_dev_set(planted):
    file = planted / "heldout" / "briefing" / "H-001.yaml"
    data = yaml.safe_load(file.read_text(encoding="utf8"))
    data["question"] = DEV[0].question  # a held-out case that is a dev question
    file.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf8")
    lines: list[str] = []
    if DATABASE.exists():
        assert heldout.check(show=lines.append) == 1
        assert "1 question(s) also in the dev set" in "\n".join(lines)


def test_a_case_in_the_store_must_say_split_holdout(planted):
    file = planted / "heldout" / "briefing" / "H-002.yaml"
    file.write_text(file.read_text(encoding="utf8").replace("split: holdout", "split: dev"), encoding="utf8")
    with pytest.raises(ValueError, match="split"):
        store.load_heldout_cases()


def test_a_heldout_run_stays_out_of_the_export_and_insights_unless_asked(planted, mlf, tmp_path):
    uri, _, _ = mlf
    mlflow.set_tracking_uri(uri)
    run_suite("stub_ho", "briefing", stories=[c.story for c in DEV], uri=uri, artifacts=tmp_path / "a")  # default experiment
    run_suite("stub_ho", "briefing", uri=uri, artifacts=tmp_path / "a", heldout=True)
    default = telemetry_export.export(out=tmp_path / "t.json", uri=uri)
    assert {r["system"] for r in default["runs"]} == {"stub_ho"}
    assert all("@heldout" not in s["system"] for s in default.get("cases", {}).get("systems", []))
    asked = telemetry_export.export(out=tmp_path / "t2.json", uri=uri, include_heldout=True)
    assert {r["system"] for r in asked["runs"]} == {"stub_ho", "stub_ho@heldout"}
    assert all("@heldout" not in s["system"] for s in asked.get("cases", {}).get("systems", []))  # run-level scores only


def test_the_isolation_scan_still_passes():
    files = isolation.repo_files()
    assert isolation.store_readers(files) == [] and isolation.ground_truth_files(files) == []
    assert isolation.agent_code_reading_eval(files) == []


@pytest.mark.skipif(not os.environ.get(store.ENV_VAR), reason="no store on this machine")
def test_targets_have_not_been_loosened_since_the_first_opening():
    """With a store present, a lowered TARGETS value fails here (FR-016); reads the openings log through store.py only."""
    assert store.target_problems(TARGETS) == []
