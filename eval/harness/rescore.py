"""Re-score a stored run against the current golden set and scorers, without calling any system (core-011 FR-023).

A run's traces hold what each system was asked (`request`) and what it returned (`response`: the whole envelope, with
`sections` and `trajectory`). `load_run` reads them back and matches each to today's case by its question, so a case whose
facts, findings or must-say phrases changed since the run is scored on the new ones. `rescore` logs the result as a new run
of the same system (tag `rescored_from`), so `eval gate` can compare it with any run scored by the current scorers.

What a rescore cannot recover: judge scores (not re-run; carried over from the source run as they were), the stage and tool
spans of the original run (they stay on the source run), and a case the golden set no longer has a question for."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

import mlflow

from .cases import Case, golden_fingerprint, load_cases
from . import heldout as ho
from .heldout import is_heldout
from .paths import EXPERIMENT
from .run import aggregate_parent, configure, extra_metrics, holiday_of, input_key, print_summary
from .scorers import DETERMINISTIC, EVIDENCE, REPORT_ONLY, TRAJECTORY
from .versions import code_version, data_fingerprint


@dataclass
class Rerun:
    index: int
    run_id: str
    answered: dict = field(default_factory=dict)  # input key -> the system's envelope
    cases: list[Case] = field(default_factory=list)  # every case a trace exists for, answered or not
    crashed: int = 0
    metrics: dict = field(default_factory=dict)  # the source rerun's own metrics (run_errors, judge)


@dataclass
class StoredRun:
    run_id: str
    run_name: str
    params: dict
    metrics: dict
    lane: str
    system: str
    reruns: list[Rerun]
    unmatched: list[str]  # questions a trace holds that no current case asks


def _children(client, parent) -> list:
    kids = client.search_runs([parent.info.experiment_id], filter_string=f"tags.mlflow.parentRunId = '{parent.info.run_id}'",
                              order_by=["attributes.start_time ASC"])
    return kids or [parent]


def _case_for(cases: list[Case], inputs: dict) -> Case | None:
    """The case a stored request was asked for: same question, follow-up, section, comparison and brand; among several (a
    question two cases share) the one whose whole input matches, else the first."""
    brand = inputs.get("brand")
    key = input_key(inputs.get("question"), inputs.get("follow_up"), inputs.get("section"), inputs.get("comparison"), brand, holiday_of(inputs))
    hits = []
    for case in cases:
        ci = case.inputs()
        if input_key(ci["question"], ci["follow_up"], ci["section"], ci.get("comparison"), ci.get("brand"), holiday_of(ci)) == key:
            hits.append(case)
    if len(hits) > 1:
        exact = [c for c in hits if all(c.inputs().get(k) == v for k, v in inputs.items())]
        hits = exact or hits
    return hits[0] if hits else None


def load_run(run_id: str, uri: str | None = None, experiment: str = EXPERIMENT, heldout: bool = False,
             opening: str = "rescore") -> StoredRun:
    """A run's answers, read from its traces and matched to the current cases. A child (rerun) id reads its parent.

    A held-out run is read only with `heldout=True` and a dev run only without it, so the two never mix (core-006
    FR-008). The held-out cases come from the store, and reading them is logged as an opening of kind `opening`."""
    configure(uri, experiment)
    client = mlflow.MlflowClient()
    run = client.get_run(run_id)
    if run.data.tags.get("mlflow.parentRunId"):
        run = client.get_run(run.data.tags["mlflow.parentRunId"])
    lane = run.data.params.get("lane", "all")
    if run.data.tags.get("split") == "planted":
        raise SystemExit(f"{run.info.run_id[:12]} is a planted-events run: its answers belong to the planted events, not to the golden "
                         "set, so it cannot be re-scored here (core-012 FR-009).")
    if is_heldout(run.data.tags) != heldout:
        raise SystemExit(f"{run.info.run_id[:12]} is a {'held-out' if is_heldout(run.data.tags) else 'dev'} run; "
                         + ("pass --heldout to read it (the opening is logged)." if is_heldout(run.data.tags)
                            else "--heldout reads held-out runs only."))
    if heldout:
        brand = _brand_of(run.data.params)
        cases = ho.load_cases(None if lane == "all" else lane, brand=brand)
        ho.record_opening(opening, system=run.data.tags.get("system", ""), model=None, cases=len(cases), run_id=run.info.run_id,
                          lane=lane, brand=brand)
    else:
        cases = load_cases(None if lane == "all" else lane, brand="all")
    reruns: list[Rerun] = []
    unmatched: list[str] = []
    for i, child in enumerate(_children(client, run), 1):
        rerun = Rerun(i, child.info.run_id, metrics=dict(child.data.metrics))
        traces = mlflow.search_traces(run_id=child.info.run_id, return_type="list")
        for trace in sorted(traces, key=lambda t: t.info.timestamp_ms):
            try:
                inputs = json.loads(trace.data.request or "{}")
            except json.JSONDecodeError:
                continue
            if not isinstance(inputs, dict) or "question" not in inputs:
                continue
            case = _case_for(cases, inputs)
            if case is None:
                unmatched.append(str(inputs["question"])[:80])
                continue
            rerun.cases.append(case)
            try:
                out = json.loads(trace.data.response) if trace.data.response else None
            except json.JSONDecodeError:
                out = None
            if isinstance(out, dict):
                ci = case.inputs()
                rerun.answered[input_key(ci["question"], ci["follow_up"], ci["section"], ci.get("comparison"), ci.get("brand"), holiday_of(ci))] = out
            else:
                rerun.crashed += 1
        reruns.append(rerun)
    return StoredRun(run.info.run_id, run.data.tags.get("mlflow.runName", ""), dict(run.data.params), dict(run.data.metrics),
                     lane, run.data.tags.get("system") or run.data.params.get("system", ""), reruns, unmatched)


def scorers_for(source: StoredRun) -> list:
    """The scorers the source run used: evidence checks when it had evidence, trajectory checks when it had a trajectory."""
    return (DETERMINISTIC + REPORT_ONLY + (EVIDENCE if "claims_reconcile/mean" in source.metrics else [])
            + (TRAJECTORY if "tool_calls/mean" in source.metrics else []))


def has_sections(source: StoredRun) -> tuple[int, int]:
    """(answers with `sections`, answers) over every rerun: whether levels B and C can be scored from what was stored."""
    answers = [o for r in source.reruns for o in r.answered.values()]
    return sum(bool(o.get("sections")) for o in answers), len(answers)


def rescore(run_id: str, uri: str | None = None, experiment: str = EXPERIMENT, heldout: bool = False) -> str:
    """Score a stored run's answers again; log a new run of the same system tagged `rescored_from`. Returns its run ID.
    A held-out run needs `heldout=True` (`--heldout`): it reads the held-out cases, which logs an opening."""
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_WORKERS", "1")  # as `run`: parallel writes to the SQLite store lose traces
    os.environ.setdefault("MLFLOW_GENAI_EVAL_SKIP_TRACE_VALIDATION", "True")
    source = load_run(run_id, uri, experiment, heldout=heldout)
    with_sections, answers = has_sections(source)
    scorers = scorers_for(source)
    judged = {k: v for k, v in source.metrics.items() if k.startswith("judge_")}
    params = {**source.params, "rescored_from": source.run_id, "golden_version_source": source.params.get("golden_version", ""),
              "golden_version": (ho.fingerprint(None if source.lane == "all" else source.lane, _brand_of(source.params)) if heldout
                                 else golden_fingerprint(None if source.lane == "all" else source.lane, brand=_brand_of(source.params))),
              "data_version_source": source.params.get("data_version", ""), "data_version": data_fingerprint(),
              "code_version_source": source.params.get("code_version", ""), "code_version": code_version()}
    per_rerun: list[dict] = []
    with mlflow.start_run(run_name=source.run_name or f"{source.system} · {source.lane}") as parent:
        mlflow.log_params({k: v for k, v in params.items() if v != ""})
        mlflow.set_tags({"suite": "golden", "system": source.system, "lane": source.lane,
                         "rescored_from": source.run_id, "rescored": "true", **({"split": ho.SPLIT} if heldout else {})})
        if source.unmatched:
            mlflow.log_text("\n".join(source.unmatched), "rescore_unmatched.txt")
        for rerun in source.reruns:
            with mlflow.start_run(run_name=f"{source.run_name} · rerun {rerun.index} (rescored)", nested=True):
                mlflow.log_params({**{k: v for k, v in params.items() if v != ""}, "rerun": rerun.index})
                rows = []
                for case in rerun.cases:
                    ci = case.inputs()
                    out = rerun.answered.get(input_key(ci["question"], ci["follow_up"], ci["section"], ci.get("comparison"), ci.get("brand"), holiday_of(ci)))
                    if out is not None:
                        rows.append({"inputs": ci, "outputs": out,
                                     "expectations": {k: v for k, v in case.expectations().items() if v is not None}})
                result = mlflow.genai.evaluate(data=rows, scorers=scorers) if rows else None
                metrics = {k: float(v) for k, v in (result.metrics if result else {}).items() if isinstance(v, (int, float))}
                latency: dict[str, list[float]] = {"brief": [], "turn": []}
                for out in rerun.answered.values():
                    for kind, secs in ((out.get("latency") if isinstance(out, dict) else None) or {}).items():
                        if kind in latency and secs is not None:
                            latency[kind].append(float(secs))
                metrics.update(extra_metrics(rerun.cases, rerun.answered, input_key, latency))
                errors = rerun.metrics.get("run_errors/mean", float(rerun.crashed))  # a crash is not re-run; carry the count
                metrics["run_errors/mean"] = errors
                mlflow.log_metric("run_errors/mean", errors)
                for key, value in rerun.metrics.items():  # judges are not re-run: carried over as they were
                    if key.startswith("judge_"):
                        metrics[key] = value
                        mlflow.log_metric(key, value)
                per_rerun.append(metrics)
        spent = aggregate_parent(per_rerun)
        notes = [f"rescored from {source.run_id}", f"{with_sections} of {answers} stored answers have `sections` "
                 + ("(levels B and C scored on them)" if with_sections == answers else
                    "(the rest are scored as level A, as the rationale says)")]
        if source.unmatched:
            notes.append(f"{len(source.unmatched)} stored question(s) match no current case and are left out")
        if judged:
            notes.append("judge scores carried over, not re-run")
        mlflow.set_tag("rescore_note", "; ".join(notes))
    print_summary(parent.info.run_id, source.system, source.lane, len(source.reruns[0].cases) if source.reruns else 0, per_rerun, spent,
                  extra=notes)
    return parent.info.run_id


def _brand_of(params: dict) -> str:
    """The `brand` argument the source run was made with: its brand param (BXA, BXC or BXA+BXC), else BXA."""
    brands = str(params.get("brand", "BXA")).split("+")
    return brands[0] if len(brands) == 1 else "all"
