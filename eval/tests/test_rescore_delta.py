"""core-011 FR-023, FR-024: re-score a stored run without calling the system; agent minus scripted; the gate on pooled recall."""
import mlflow
import pytest

from eval.harness.cases import load_cases
from eval.harness.delta import DELTA_CHECKS, code_only_reason, compute, delta
from eval.harness.envelope import AnswerEnvelope
from eval.harness.rescore import has_sections, load_run, rescore
from eval.harness.run import _gate_pairs, gate, run_suite
from eval.harness.systems import SYSTEMS


def _with_facts(n):
    out = []
    for c in load_cases("briefing"):
        if len([f for f in c.facts if f.role == "must" and isinstance(f.value, (int, float))]) >= 2 and c.intent == "brief":
            out.append(c)
    return out[:n]


CASES = _with_facts(3)
STORIES = [c.story for c in CASES]


class _Memo:
    """Answers each case with its first must fact in the visible text and the rest in folded detail only; a case in
    `OUT` is answered by code alone (trajectory scope "out")."""

    name = "stub_memo"
    uses_llm = False
    returns_evidence = False
    returns_trajectory = True
    brands = ("BXA",)
    OUT: set = set()
    SEEN: list = []
    visible = 1

    def __init__(self, cases):
        self.by_question = {c.question: c for c in cases}

    def predict(self, question):
        _Memo.SEEN.append(question)
        facts = [f for f in self.by_question[question].facts if f.role == "must" and isinstance(f.value, (int, float))]
        shown = " ".join(f"{abs(f.value)}" for f in facts[:_Memo.visible])
        folded = " ".join(f"{abs(f.value)}" for f in facts[_Memo.visible:])
        trajectory = {"scope": "out"} if self.by_question[question].id in _Memo.OUT else {"tools": ["check_data"], "capped": None}
        return AnswerEnvelope(system="stub_memo", answer=shown + " " + folded,
                              sections=[{"number": "1", "title": "t", "text": shown, "detail": folded}],
                              trajectory=trajectory).model_dump()


class _Scripted(_Memo):
    name = "stub_scripted"

    def predict(self, question):
        facts = [f for f in self.by_question[question].facts if f.role == "must" and isinstance(f.value, (int, float))]
        text = " ".join(f"{abs(f.value)}" for f in facts)
        return AnswerEnvelope(system="stub_scripted", answer=text, sections=[{"number": "1", "title": "t", "text": text}]).model_dump()


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setitem(SYSTEMS, "stub_memo", _Memo)
    monkeypatch.setitem(SYSTEMS, "stub_scripted", _Scripted)
    _Memo.OUT, _Memo.SEEN, _Memo.visible = set(), [], 1
    uri = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"
    return uri, tmp_path / "artifacts", mlflow.MlflowClient(uri)


def _run(store, system, name="x"):
    uri, artifacts, _ = store
    return run_suite(system, "briefing", stories=STORIES, uri=uri, experiment="e", artifacts=artifacts)


def test_a_stored_run_is_read_back_and_matched_to_the_current_cases(store):
    run_id = _run(store, "stub_memo")
    stored = load_run(run_id, store[0], "e")
    assert stored.system == "stub_memo" and stored.unmatched == [] and len(stored.reruns) == 1
    assert {c.id for c in stored.reruns[0].cases} == {c.id for c in CASES}
    assert has_sections(stored) == (3, 3)


def test_rescore_calls_no_system_links_the_source_and_keeps_the_system_row(store):
    uri, _, client = store
    source = _run(store, "stub_memo")
    asked = len(_Memo.SEEN)
    new = rescore(source, uri, "e")
    assert len(_Memo.SEEN) == asked  # no system was called
    run = client.get_run(new)
    assert new != source and run.data.tags["rescored_from"] == source and run.data.tags["system"] == "stub_memo"
    assert run.data.params["system"] == "stub_memo" and run.data.params["rescored_from"] == source
    assert run.data.tags["mlflow.runName"] == client.get_run(source).data.tags["mlflow.runName"]
    old = client.get_run(source).data.metrics
    for key in ("key_fact_recall_pooled", "key_fact_recall_visible_pooled", "key_fact_recall_anywhere_pooled", "must_not_say/mean"):
        assert run.data.metrics[key] == pytest.approx(old[key])


def test_rescore_uses_the_golden_set_of_today_and_the_new_levels(store):
    """A source run made with the level-A headline only: the rescore adds B and C, and the headline is C."""
    uri, _, client = store
    source = _run(store, "stub_memo")
    new = client.get_run(rescore(source, uri, "e")).data.metrics
    a, b, c = (new[k] for k in ("key_fact_recall_anywhere_pooled", "key_fact_recall_visible_pooled", "key_fact_recall_pooled"))
    assert a > b >= c and a > 0  # detail-only facts do not count at B or C; a fact in the wrong place is out at C
    assert new["key_fact_fallback_cases"] == 0.0


def test_rescore_of_a_run_without_sections_scores_level_a_and_says_so(store, monkeypatch):
    uri, artifacts, client = store

    class Plain(_Memo):
        name = "stub_plain"

        def predict(self, question):
            facts = [f for f in self.by_question[question].facts if f.role == "must" and isinstance(f.value, (int, float))]
            return AnswerEnvelope(system="stub_plain", answer=" ".join(f"{abs(f.value)}" for f in facts)).model_dump()

    monkeypatch.setitem(SYSTEMS, "stub_plain", Plain)
    source = run_suite("stub_plain", "briefing", stories=STORIES, uri=uri, experiment="e", artifacts=artifacts)
    new = rescore(source, uri, "e")
    stored = load_run(new, uri, "e")
    assert has_sections(stored) == (0, 3)
    m = client.get_run(new).data.metrics
    assert m["key_fact_recall_pooled"] == m["key_fact_recall_anywhere_pooled"] == m["key_fact_recall_visible_pooled"] > 0
    assert m["key_fact_fallback_cases"] == 3.0
    assert "scored as level A" in client.get_run(new).data.tags["rescore_note"]


def test_a_rescored_run_gates_against_a_run_scored_the_same_way(store):
    uri, _, _ = store
    good = rescore(_run(store, "stub_scripted"), uri, "e")
    _Memo.visible = 1
    weaker = rescore(_run(store, "stub_memo"), uri, "e")
    assert gate(good, good, uri) == 0
    assert gate(weaker, good, uri) == 1  # key_fact_recall_pooled fell
    assert gate(good, weaker, uri) == 0


def test_the_gate_reads_both_runs_at_level_a_when_one_predates_the_levels():
    old = {"key_fact_recall_pooled": 0.9, "finding_recall_pooled": 0.9}
    new = {"key_fact_recall_pooled": 0.7, "key_fact_recall_anywhere_pooled": 0.95, "finding_recall_pooled": 0.9}
    pairs = {name: (note, was, now) for name, note, was, now in _gate_pairs(new, old)}
    assert pairs["key_fact_recall_pooled"][1:] == (0.9, 0.95) and "level A" in pairs["key_fact_recall_pooled"][0]
    both = {name: (was, now) for name, _, was, now in _gate_pairs(new, new)}
    assert both["key_fact_recall_pooled"] == (0.7, 0.7)
    assert {name: (was, now) for name, _, was, now in _gate_pairs({}, old)}["key_fact_recall_pooled"] == (0.9, None)


def test_delta_compares_on_the_same_cases_and_leaves_out_code_only_cases(store):
    uri, _, client = store
    scripted = _run(store, "stub_scripted")
    _Memo.OUT = {CASES[0].id}
    agent = _run(store, "stub_memo")
    text = delta(agent, scripted, uri, experiment="e")
    stored = compute(load_run(agent, uri, "e"), load_run(scripted, uri, "e"))
    assert stored["left_out"] == {CASES[0].id: "out of scope"} and stored["kept"] == sorted(c.id for c in CASES[1:])
    rows = {r["check"]: r for r in stored["rows"]}
    assert rows["key_fact_recall_anywhere"]["delta"] == 0.0  # the agent states every number somewhere, as the scripted run does
    assert rows["key_fact_recall"]["delta"] < 0 and rows["key_fact_recall"]["cases"] == 2
    assert set(rows) <= set(DELTA_CHECKS) and "numbers_traced" not in rows  # only the checks a model can move
    run = client.get_run(agent)
    assert run.data.tags["delta_scripted_run"] == scripted
    assert run.data.metrics["delta_vs_scripted/key_fact_recall"] == pytest.approx(rows["key_fact_recall"]["delta"])
    assert f"{CASES[0].id} (out of scope)" in text and "delta_vs_scripted.txt" in [a.path for a in client.list_artifacts(agent)]


def test_the_two_code_only_paths_are_read_from_the_trajectory():
    assert code_only_reason({"trajectory": {"scope": "out"}}) == "out of scope"
    assert code_only_reason({"trajectory": {"scope": "promotion_review"}}) == "Promotion review"
    assert code_only_reason({"trajectory": {"tools": [], "capped": None}}) is None and code_only_reason(None) is None
