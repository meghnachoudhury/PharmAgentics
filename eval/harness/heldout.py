"""The held-out split (core-006 FR-008, FR-016): opened only on request, every opening logged, no target loosened after.

Held-out cases live in the answer-key store and are read through `store.py` only. This module is the rest of the
procedure: it checks the store and the targets before a case is opened, logs the opening, names the run row, says which
cases a run passed (by id, never by text), refuses to mix a held-out run with a dev run, and reports what changed in the
code since each opening. Nothing here prints a question, a fact or an answer.
"""
from __future__ import annotations

import subprocess
from datetime import datetime, timezone

from . import store
from .cases import Case
from .paths import REPO_ROOT
from .scorers import TARGETS
from .versions import code_state

SPLIT = store.HELDOUT_SPLIT  # the value of the `split` tag and of a case's `split:`
SUFFIX = "@heldout"  # a held-out run is its own system row: it never replaces a dev row or serves as a dev baseline
GUARDED = ("src", "agents", "eval/harness")  # code a held-out score was taken on; a change here after an opening is reported


def require_store() -> None:
    """Fail with a plain message when the store is not available; a held-out request never falls back to dev cases."""
    try:
        store.store_path()
    except RuntimeError as err:
        raise SystemExit(f"Held-out cases are unavailable: {err}") from None


def require_open() -> None:
    """The checks before any case is opened: the store is set, and no target is lower than at the first opening."""
    require_store()
    problems = store.target_problems(TARGETS)
    if problems:
        raise SystemExit("Held-out refused (core-006 FR-016, a target is never loosened once held-out has been scored):\n  "
                         + "\n  ".join(problems))


def load_cases(lane: str | None = None, stories: list[str] | None = None, brand: str | None = "BXA") -> list[Case]:
    """The held-out cases for a lane and brand, after the store and target checks."""
    require_open()
    try:
        return store.load_heldout_cases(lane, stories, brand=brand)
    except (OSError, ValueError) as err:  # a bad file: the type only, a message could carry case text
        raise SystemExit(f"Held-out cases cannot be read ({type(err).__name__}); run `python -m eval check --heldout`.") from None


def fingerprint(lane: str | None = None, brand: str | None = "BXA") -> str:
    return store.heldout_fingerprint(lane, brand)


def record_opening(kind: str, *, system: str, model: str | None, cases: int, run_id: str | None,
                   lane: str, brand: str) -> dict:
    """Append one line to the openings log: when, what opened them, on which code, how many cases, which run, and the
    targets in force. The first line with targets is the record `target_problems` holds every later run to."""
    require_open()
    commit, dirty = code_state()
    entry = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kind": kind, "system": system, "model": model,
             "commit": commit, "dirty": dirty, "cases": cases, "lane": lane, "brand": brand, "run_id": run_id,
             "targets": dict(TARGETS)}
    store.log_opening(entry)
    return entry


def is_heldout(tags: dict) -> bool:
    return tags.get("split") == SPLIT


def refusal(candidate_tags: dict, baseline_tags: dict) -> str | None:
    """Why two runs may not be gated against each other, or None: a held-out run is never a dev baseline, nor the reverse."""
    if is_heldout(candidate_tags) == is_heldout(baseline_tags):
        return None
    which = lambda tags: "held-out" if is_heldout(tags) else "dev"  # noqa: E731
    return (f"refusing to gate a {which(candidate_tags)} run against a {which(baseline_tags)} run: "
            "a held-out score is never compared with a dev score (core-006 FR-008, FR-016)")


def _call(scorer, outputs: dict, expectations: dict):
    try:
        return scorer(outputs=outputs, expectations=expectations)
    except TypeError:  # a scorer that reads the answer alone
        return scorer(outputs=outputs)


def verdicts(cases, answered: dict, input_key) -> list[tuple[str, bool]]:
    """(case id, passed) for each case: the safety checks all 1 and key-fact and finding recall at or above their targets.
    A case with no answer failed. Ids and a verdict only."""
    from . import scorers as sc
    from .run import _answer_of

    out = []
    for case in cases:
        answer = _answer_of(case, answered, input_key)
        if answer is None:
            out.append((case.id, False))
            continue
        expectations = case.expectations()
        ok = True
        for name in ("must_not_say", "governed_terms", "no_individual_rep"):
            value = _call(getattr(sc, name), answer, expectations).value
            ok &= value is None or float(value) >= 1.0
        for name, target in (("key_fact_recall", TARGETS["key_fact_recall"]), ("finding_recall", TARGETS["finding_recall"])):
            value = _call(getattr(sc, name), answer, expectations).value
            ok &= value is None or float(value) >= target - 1e-9
        out.append((case.id, bool(ok)))
    return out


def print_verdicts(items: list[tuple[str, bool]]) -> None:
    print(f"  Held-out cases passed: {sum(p for _, p in items)} of {len(items)}")
    for case_id, passed in items:
        print(f"    {case_id}  {'pass' if passed else 'FAIL'}")


def changed_since(commit: str) -> list[str] | None:
    """Tracked files under the guarded folders that differ from `commit` now (committed or not); None if git cannot say."""
    done = subprocess.run(["git", "diff", "--name-only", commit, "--", *GUARDED], cwd=REPO_ROOT, capture_output=True, text=True)
    return None if done.returncode else [line for line in done.stdout.splitlines() if line]


def status(show=print) -> int:
    """Print the openings log and, for each opening, whether the guarded code changed since its commit (score before change)."""
    require_store()
    openings = store.read_openings()
    if not openings:
        show("No held-out opening is logged.")
    for number, entry in enumerate(openings, 1):
        run = (entry.get("run_id") or "none")[:8]
        show(f"{number}. {entry.get('time')}  {entry.get('kind'):<7} {entry.get('system')}"
             + (f" ({entry['model']})" if entry.get("model") else "")
             + f"  run {run}  {entry.get('cases')} case(s)  commit {entry.get('commit')}{' +dirty' if entry.get('dirty') else ''}")
        changed = changed_since(entry.get("commit", ""))
        if changed is None:
            show("   code since: unknown (that commit is not in this checkout)")
        elif changed:
            show(f"   code since: {len(changed)} tracked file(s) changed under {', '.join(GUARDED)}")
            for name in changed[:12]:
                show(f"     {name}")
        else:
            show("   code since: unchanged")
    problems = store.target_problems(TARGETS)
    show("Targets: " + ("none recorded yet" if not openings else "not loosened since the first opening" if not problems else ""))
    for line in problems:
        show(f"  LOOSENED: {line}")
    return 1 if problems else 0


def check(show=print) -> int:
    """Validate the held-out cases and recompute their facts, from the data. Prints counts, never a case, fact or value."""
    from .cases import load_cases as load_dev
    from .integrity import check_facts, id_problems

    require_store()
    try:
        cases = store.load_heldout_cases(brand="all")
    except (OSError, ValueError) as err:
        show(f"held-out cases cannot be read ({type(err).__name__})")
        return 1
    dev = load_dev(brand="all")
    problems = id_problems(cases)
    clash_ids = {c.id for c in cases} & {c.id for c in dev}
    clash_questions = {c.question for c in cases} & {c.question for c in dev}
    results = check_facts(cases)
    bad = [r for r in results if not r.ok]
    lanes = {lane: sum(c.lane == lane for c in cases) for lane in store.LANES}
    show(f"held-out cases: {lanes['briefing']} briefing, {lanes['forecast']} forecast"
         f" ({sum(c.brand == 'BXC' for c in cases)} Lipidara, BXC); draft {sum(c.status == 'draft' for c in cases)}, "
         f"frozen {sum(c.status == 'frozen' for c in cases)}")
    show(f"facts: {len(results) - len(bad)} of {len(results)} recompute; {sum(not c.facts for c in cases)} cases have no facts yet")
    show(f"problems: {len(bad)} fact mismatch(es), {len(problems)} id or item problem(s), {len(clash_ids)} id(s) and "
         f"{len(clash_questions)} question(s) also in the dev set")
    return 1 if bad or problems or clash_ids or clash_questions else 0
