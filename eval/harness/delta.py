"""Agent minus scripted, on the checks only a model can move (core-011 FR-024).

The scripted engine writes the brief by code; the agent's model only adds judgment and wording. So the fair question is
how far the agent is from the scripted run on the same cases, on the checks the model can move: key-fact recall at each
level, golden numbers, findings, false drivers, must-say phrases, brevity and the safety wording checks. Both runs are
re-scored from their stored answers with the current scorers (as `rescore` does), so neither run's age matters.

A case where the agent's path is code-only is scored for correctness but left out of the delta: an out-of-scope question
(`trajectory.scope == "out"`: code answers with the scripted brief) and a Promotion review (`trajectory.scope ==
"promotion_review"`: code builds the review, the model writes nothing)."""
from __future__ import annotations

import statistics

import mlflow

from .paths import EXPERIMENT
from .rescore import StoredRun, load_run
from .run import configure, holiday_of, input_key, pooled_metrics
from . import scorers as sc

# The model-movable checks, in the order the report prints them. Each value is one per-case number (0 to 1, a count or a flag).
DELTA_CHECKS = ("key_fact_recall", "key_fact_recall_visible", "key_fact_recall_anywhere", "golden_number_recall", "numbers_match_golden",
                "finding_recall", "false_drivers", "must_say_recall", "must_not_say", "brief_words", "governed_terms",
                "no_individual_rep")
POOLED = ("key_fact_recall_pooled", "key_fact_recall_visible_pooled", "key_fact_recall_anywhere_pooled", "finding_recall_pooled")
CODE_ONLY = {"out": "out of scope", "promotion_review": "Promotion review"}  # trajectory.scope -> why the model had no part


def code_only_reason(out: dict | None) -> str | None:
    """Why the agent's path on this answer was code alone, or None. Read from the answer's own trajectory."""
    scope = ((out or {}).get("trajectory") or {}).get("scope")
    return CODE_ONLY.get(scope)


def _call(scorer, outputs: dict, expectations: dict):
    try:
        return scorer(outputs=outputs, expectations=expectations)
    except TypeError:  # a scorer that reads the answer alone
        return scorer(outputs=outputs)


def case_scores(out: dict, expectations: dict) -> dict[str, float | None]:
    """Each delta check's value on one answer; None where the case is not scored for it."""
    values: dict[str, float | None] = {}
    for name in DELTA_CHECKS:
        value = _call(getattr(sc, name), out, expectations).value
        values[name] = None if value is None else float(value)
    return values


def per_case(stored: StoredRun) -> dict[str, dict]:
    """case id -> {"scores": mean over reruns per check, "code_only": reason or None, "answers": one answer per rerun}."""
    found: dict[str, dict] = {}
    for rerun in stored.reruns:
        for case in rerun.cases:
            ci = case.inputs()
            out = rerun.answered.get(input_key(ci["question"], ci["follow_up"], ci["section"], ci.get("comparison"), ci.get("brand"), holiday_of(ci)))
            if out is None:
                continue
            slot = found.setdefault(case.id, {"case": case, "runs": [], "code_only": None, "answers": {}})
            slot["runs"].append(case_scores(out, case.expectations()))
            slot["answers"][rerun.index] = out
            slot["code_only"] = slot["code_only"] or code_only_reason(out)
    for slot in found.values():
        slot["scores"] = {name: (statistics.fmean(v) if (v := [r[name] for r in slot["runs"] if r[name] is not None]) else None)
                          for name in DELTA_CHECKS}
    return found


def _pooled(stored: StoredRun, keep: set[str]) -> dict[str, float]:
    """The pooled run metrics over the kept cases only, averaged over the run's reruns."""
    per = []
    for rerun in stored.reruns:
        cases = [c for c in rerun.cases if c.id in keep]
        per.append(pooled_metrics(cases, rerun.answered, input_key))
    return {k: statistics.fmean([m[k] for m in per if k in m]) for k in POOLED if any(k in m for m in per)}


def compute(agent: StoredRun, scripted: StoredRun) -> dict:
    """The delta, as data: per-check rows, pooled rows, and the cases left out (and why)."""
    a, s = per_case(agent), per_case(scripted)
    common = sorted(set(a) & set(s))
    left_out = {c: a[c]["code_only"] for c in common if a[c]["code_only"]}
    kept = [c for c in common if c not in left_out]
    rows = []
    for name in DELTA_CHECKS:
        pairs = [(a[c]["scores"][name], s[c]["scores"][name]) for c in kept
                 if a[c]["scores"][name] is not None and s[c]["scores"][name] is not None]
        if pairs:
            am, sm = statistics.fmean(p[0] for p in pairs), statistics.fmean(p[1] for p in pairs)
            rows.append({"check": name, "agent": am, "scripted": sm, "delta": am - sm, "cases": len(pairs)})
    pa, ps = _pooled(agent, set(kept)), _pooled(scripted, set(kept))
    pooled = [{"check": k, "agent": pa[k], "scripted": ps[k], "delta": pa[k] - ps[k]} for k in POOLED if k in pa and k in ps]
    return {"rows": rows, "pooled": pooled, "left_out": left_out, "kept": kept, "only_agent": sorted(set(a) - set(s)),
            "only_scripted": sorted(set(s) - set(a))}


def report(agent: StoredRun, scripted: StoredRun, result: dict) -> str:
    lines = [f"Agent {agent.run_id[:12]} ({agent.system}) minus scripted {scripted.run_id[:12]} ({scripted.system}), re-scored from "
             f"their stored answers with the current scorers.",
             f"{len(result['kept'])} cases in the delta; {len(result['left_out'])} left out because the agent's path was code only "
             "(still scored for correctness in the agent run): "
             + (", ".join(f"{c} ({why})" for c, why in result["left_out"].items()) or "none") + ".",
             "", f"{'check':<28}{'agent':>9}{'scripted':>10}{'delta':>9}{'cases':>7}"]
    for r in result["rows"]:
        lines.append(f"{r['check']:<28}{r['agent']:>9.3f}{r['scripted']:>10.3f}{r['delta']:>+9.3f}{r['cases']:>7}")
    lines += ["", f"{'pooled':<28}{'agent':>9}{'scripted':>10}{'delta':>9}"]
    for r in result["pooled"]:
        lines.append(f"{r['check']:<28}{r['agent']:>9.3f}{r['scripted']:>10.3f}{r['delta']:>+9.3f}")
    for key, text in (("only_agent", "answered only in the agent run"), ("only_scripted", "answered only in the scripted run")):
        if result[key]:
            lines.append(f"\nNot compared, {text}: {', '.join(result[key])}.")
    return "\n".join(lines)


def delta(agent_run: str, scripted_run: str, uri: str | None = None, log: bool = True, experiment: str = EXPERIMENT,
          heldout: bool = False) -> str:
    """Print the delta and log it on the agent run: metrics `delta_vs_scripted/<check>`, tag `delta_scripted_run` and the report as
    `delta_vs_scripted.txt`. Returns the report."""
    configure(uri, experiment)
    agent = load_run(agent_run, uri, experiment, heldout=heldout, opening="delta")  # both held-out or both dev, never mixed
    scripted = load_run(scripted_run, uri, experiment, heldout=heldout, opening="delta")
    if not agent.params.get("system", "").startswith("briefing_agent"):
        print(f"  note: {agent.run_id[:12]} is {agent.system or 'unnamed'}, not an agent run; the delta is still computed")
    result = compute(agent, scripted)
    text = report(agent, scripted, result)
    print(text)
    if log:
        client = mlflow.MlflowClient()
        for r in result["rows"]:
            client.log_metric(agent.run_id, f"delta_vs_scripted/{r['check']}", r["delta"])
        for r in result["pooled"]:
            client.log_metric(agent.run_id, f"delta_vs_scripted/{r['check']}", r["delta"])
        client.log_metric(agent.run_id, "delta_vs_scripted/cases", float(len(result["kept"])))
        client.set_tag(agent.run_id, "delta_scripted_run", scripted.run_id)
        client.log_text(agent.run_id, text, "delta_vs_scripted.txt")
    return text
