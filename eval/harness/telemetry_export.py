"""Export an aggregate snapshot of the golden-set runs for the hosted app's Telemetry view.

The image never holds eval/ or the MLflow store (.dockerignore), so the cloud app reads this snapshot instead:
src/pharmagentics/api/telemetry.json. It holds run-level scores, plus a per-case `cases` block (case id, story, persona label, scores and stuck/fallen
marks per scorer): no case text, no answers, no golden facts (core-011 FR-009). The API gives `cases` to analysts and
the test login only.
`deploy/gcp.py telemetry` (run by every `gcp.py app`) uploads a fresh copy to the state bucket, which the app prefers.
Runs often live in several worktrees' stores; `--store` (repeatable) reads them all and keeps the newest per system.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import mlflow
from mlflow.tracking import MlflowClient

from .insights import DEFAULT_STORE, build
from .paths import EXPERIMENT, tracking_uri
from .scorers import TARGETS, kind_of, unit_of

OUT = Path(__file__).resolve().parents[2] / "src" / "pharmagentics" / "api" / "telemetry.json"
JUDGE_HINTS = ("judge", "ragas", "faithfulness", "relevan")  # LLM judges are report-only (Evaluation Pack item 2)
CONTROLS = {"reference", "naive_llm"}
AGENT_SUFFIXES = ("_agent", "_lowcode")  # systems whose rows carry numbers_lost (insights.numbers_lost)
MAX_RUNS = 60
# Run-level scores logged without "/mean" (core-011 FR-019 to FR-021): the pooled recalls the targets are set on.
# The three key-fact levels (core-011 FR-022) are logged pooled too: C is `key_fact_recall_pooled`, the headline.
RUN_LEVEL = ("key_fact_recall_pooled", "key_fact_recall_visible_pooled", "key_fact_recall_anywhere_pooled",
             "finding_recall_pooled", "key_fact_target_met", "finding_target_met", "over_word_budget")
# What the run was scored with. 2026-12-08 is when the key-fact levels and the audited golden labels came in; before it a
# key fact counted wherever its number appeared and the labels were the unaudited ones. Read off the run itself: only a
# run scored with the levels logs the visible-level pooled recall.
SCORED_FROM = "2026-12-08"
SCORED_BEFORE = f"before-{SCORED_FROM}"
LEVELS_METRIC = "key_fact_recall_visible_pooled"
HOLDOUT = "holdout"


def scoring_version(metrics: dict) -> str | None:
    """SCORED_FROM for a run scored with the key-fact levels, SCORED_BEFORE for one with only the earlier headline, and
    None for a run that reports no key facts at all (a control with nothing to score)."""
    if LEVELS_METRIC in metrics:
        return SCORED_FROM
    return SCORED_BEFORE if "key_fact_recall_pooled" in metrics or "key_fact_recall" in metrics else None


def _run(r) -> dict:
    p, t = r.data.params, r.data.tags
    metrics = {k.removesuffix("/mean"): round(v, 4) for k, v in sorted(r.data.metrics.items())
               if k.endswith("/mean") or k in RUN_LEVEL}
    system = t.get("system", p.get("system", "?"))
    source = t.get("rescored_from") or p.get("rescored_from")
    split = t.get("split") or p.get("split")
    return {
        "run_id": r.info.run_id[:8],
        "started": datetime.fromtimestamp(r.info.start_time / 1000, timezone.utc).isoformat(timespec="minutes"),
        "minutes": round((r.info.end_time - r.info.start_time) / 60000, 1) if r.info.end_time else None,
        "system": system, "model": p.get("system", system).partition(":")[2] or None,
        "lane": t.get("lane", p.get("lane", "all")), "control": system.partition("@")[0] in CONTROLS,  # reference@BXC too
        "cases": int(p.get("cases", 0) or 0), "reruns": int(p.get("reruns", 1) or 1), "judge": p.get("judge", "off"),
        "code_version": p.get("code_version", "")[:12], "data_version": p.get("data_version", "")[:12],
        "metrics": {k: v for k, v in metrics.items() if not any(h in k.lower() for h in JUDGE_HINTS)},
        "judge_metrics": {k: v for k, v in metrics.items() if any(h in k.lower() for h in JUDGE_HINTS)},
        # A re-scored copy of an older run (same system row, later timestamp): the page shows it as that run's baseline
        # and never as the latest run of the system, which is the newest run that ran it.
        **({"rescored_from": source[:8], "baseline": True} if source else {}),
        **({"split": split} if split else {}),
        **({"scoring_version": v} if (v := scoring_version(metrics)) else {}),
    }


def is_baseline(run: dict) -> bool:
    return bool(run.get("baseline"))


def is_heldout(run: dict) -> bool:
    return run.get("split") == HOLDOUT


def cases_block(insights: dict, labels: dict[str, dict]) -> dict:
    """The per-case table from an insights dict. `labels` maps case id to {lane, story, persona}.

    One entry per (system, lane), from the latest run of each system. Only ids, labels, numbers and marks go in;
    a score that was not recorded is null, never 0.
    """
    stuck, fallen = defaultdict(set), defaultdict(dict)
    for e in insights.get("stuck", []):
        stuck[(e["system"], e["case"])].add(e["scorer"])
    for e in insights.get("fallen", []):
        fallen[(e["system"], e["case"])][e["scorer"]] = {"previous": e["previous"], "latest": e["latest"]}
    below = defaultdict(list)  # core-011 FR-018: counts only (no fact or finding IDs), split by the capability needed
    for e in insights.get("below_target", []):
        below[(e["system"], e["case"])].append({"scorer": e["scorer"], "score": e["score"], "target": e["target"],
                                                "needs": {k: len(v) for k, v in sorted(e["needs"].items())},
                                                "missed": len(e["missed"])})
    lost = defaultdict(dict)
    for e in insights.get("numbers_lost", []):
        lost[e["system"]][e["case"]] = e["lost"]
    entries = []
    for system, info in insights.get("systems", {}).items():
        if not info["runs"]:
            continue
        run, scorers = info["runs"][-1], info["scorers"]
        agent_system = system.partition(":")[0].endswith(AGENT_SUFFIXES)  # numbers_lost is a Briefing figure
        by_lane = defaultdict(list)
        for case_id, row in sorted(insights["matrix"].get(system, {}).items()):
            meta = labels.get(case_id)
            if meta is None:
                continue
            by_lane[meta["lane"]].append({
                "case": case_id, "story": meta["story"], "persona": meta["persona"],
                "scores": {k: (row[k][-1] if k in row else None) for k in scorers}
                          | ({"numbers_lost": lost[system].get(case_id)} if agent_system and meta["lane"] == "briefing" else {}),
                "stuck": sorted(stuck[(system, case_id)]),
                "fallen": [{"scorer": k, **v} for k, v in sorted(fallen[(system, case_id)].items())],
                **({"below": below[(system, case_id)]} if below.get((system, case_id)) else {}),
            })
        for lane, rows in sorted(by_lane.items()):
            used = [k for k in scorers if any(r["scores"][k] is not None for r in rows)]
            if agent_system and lane == "briefing":
                used.append("numbers_lost")
            entries.append({
                "system": system, "lane": lane, "control": system.partition(":")[0].partition("@")[0] in CONTROLS,
                "run_id": run["run_id"][:8], "started": run["started"], "golden_version": run["golden_version"],
                "scorers": used, "kinds": {k: kind_of(k) for k in used}, "units": {k: unit_of(k) for k in used},
                "report_only": [k for k in used if any(h in k.lower() for h in JUDGE_HINTS)],
                "rows": [{**r, "scores": {k: r["scores"][k] for k in used}} for r in rows]})
    return {"generated": insights.get("generated"), "targets": dict(TARGETS), "systems": entries}


def _labels() -> dict[str, dict]:
    from .cases import load_cases

    return {c.id: {"lane": c.lane, "story": c.story, "persona": c.persona} for c in load_cases()}


def _store_for(uri: str | None) -> Path | None:
    """The SQLite file behind a tracking uri, DEFAULT_STORE for None, and None for any other kind of store."""
    if uri is None:
        return DEFAULT_STORE
    return Path(uri.removeprefix("sqlite:///")) if uri.startswith("sqlite:///") else None


def _finished_runs(uri: str) -> list:
    client = MlflowClient(tracking_uri=uri)
    exp = client.get_experiment_by_name(EXPERIMENT)
    return [] if exp is None else client.search_runs(
        [exp.experiment_id], "tags.suite = 'golden' and attributes.status = 'FINISHED'",
        order_by=["attributes.start_time DESC"], max_results=500)


def export(out: Path = OUT, uri: str | None = None, insights: dict | None = None, stores: list[Path] | None = None,
           include_heldout: bool = False) -> dict:
    """Write the snapshot. `insights` is the dict `insights.build` returns; without it the per-case block is built from
    the SQLite store(s) behind `uri` and `stores` (the default local store when both are absent), and left out for any
    other kind of store. `stores` adds more SQLite stores; a run found in several is counted once. A held-out run (tag
    `split=holdout`) is left out unless `include_heldout`: the hosted app shows dev scores only (core-006 FR-008). With
    it, a held-out run is written with its run-level scores, `split` and case count, in `runs` and as the newest per
    system in `holdout`; it never gets a per-case row (insights skips it) and is never a "latest". A re-scored run carries
    `rescored_from` and `baseline`; it is in `runs` but never in `latest` or the per-case block."""
    missing = [str(s) for s in stores or [] if not Path(s).is_file()]
    if missing:  # MLflow would create an empty store at a mistyped path and the export would quietly lose its runs
        raise FileNotFoundError(f"No MLflow store at: {', '.join(missing)}")
    uris = [f"sqlite:///{Path(s).resolve().as_posix()}" for s in stores or []]
    if uri or not uris:
        uris.insert(0, uri or tracking_uri())
    mlflow.set_tracking_uri(uris[0])
    seen, runs = set(), []
    for u in uris:
        for r in _finished_runs(u):
            if r.info.run_id not in seen:
                seen.add(r.info.run_id)
                if r.data.tags.get("split") == "holdout" and not include_heldout:
                    continue
                if r.data.tags.get("split") == "planted":  # a planted-events run is never a golden-set score (core-012 FR-009)
                    continue
                runs.append(r)
    runs.sort(key=lambda r: r.info.start_time, reverse=True)
    parents = [_run(r) for r in runs if "mlflow.parentRunId" not in r.data.tags][:MAX_RUNS]
    latest: dict[str, dict] = {}
    held: dict[str, dict] = {}
    for r in parents:  # newest first, so the first per (system, lane) that ran the system is the latest
        if is_baseline(r):
            continue
        (held if is_heldout(r) else latest).setdefault(f"{r['system']}|{r['lane']}", r)
    snap = {"exported": datetime.now(timezone.utc).isoformat(timespec="minutes"), "source": "golden set (MLflow)",
            "note": "Scores from the golden questions. Scores from a model judge are shown for reference only.",
            "targets": dict(TARGETS), "latest": list(latest.values()), "runs": parents}
    if include_heldout:
        snap["holdout"] = list(held.values())
    sqlite = [p for p in (_store_for(u) for u in uris) if p is not None and p.exists()]
    if insights is None and sqlite:
        from .cases import load_cases

        cases = load_cases()
        insights = build(sqlite, [(c.id, c.question) for c in cases], stories={c.id: c.story for c in cases},
                         exclude_rescored=True)
    if insights is not None:
        snap["cases"] = cases_block(insights, _labels())
    try:  # the planted block is added by `add_planted` from its own experiment; a fresh export of the scores keeps it
        if "planted" in (old := json.loads(out.read_text(encoding="utf-8"))):
            snap["planted"] = old["planted"]
    except (OSError, ValueError):
        pass
    out.write_text(json.dumps(snap, indent=1) + "\n", encoding="utf-8")
    return snap


PLANTED_EXPERIMENT = "pharmagentics-planted"  # the name eval/harness/planted.py logs to; kept here so the export needs no store access
DRIVER_KINDS = ("promotion", "supply", "access", "competitor")
FIRST_PLANTED_SET = "set1"  # the name eval/harness/store.py gives the first set; a run logged before sets existed has no tag
KIND_ORDER = (*DRIVER_KINDS, "data", "null", "trap", "overlap")


def _planted_kinds(text: str) -> list[dict]:
    """Counts by planted kind from a run's `planted_results.csv`: no event id, territory, size or effect leaves the store.
    `expected` are the events the engine should name (medium and large for a driver kind, every feed fault, none for a
    null or a trap); `right` of those were named; `wrong` events credited a driver that was not planted; `small` sit
    inside the normal range, where no credit is the correct answer, and `small_credited` of them were credited anyway.
    An `overlap` row (two planted causes per event, core-012 FR-014) also carries `both`, `one` and `none`: the events where both,
    exactly one or neither planted cause was named. Its `expected` is every overlap event and its `right` equals `both`."""
    lines = [ln.split(",") for ln in text.strip().splitlines()]
    head, rows = lines[0], lines[1:]
    col = {name: i for i, name in enumerate(head)}
    out = []
    for kind in KIND_ORDER:
        mine = [r for r in rows if r[col["kind"]] == kind]
        if not mine:
            continue
        small = [r for r in mine if r[col["level"]] == "small" and kind in DRIVER_KINDS]
        expected = [r for r in mine if r not in small] if kind in DRIVER_KINDS or kind == "data" else []
        if kind == "overlap":
            n = lambda outcome: sum(r[col["outcome"]] == outcome for r in mine)  # noqa: E731
            out.append({"kind": kind, "events": len(mine), "expected": len(mine), "right": n("both"),
                        "wrong": sum(bool(r[col["wrong"]]) for r in mine), "small": 0, "small_credited": 0,
                        "credited": sum(bool(r[col["credited"]]) for r in mine), "both": n("both"), "one": n("one"), "none": n("none"),
                        "pairs": _planted_pairs(mine, col)})
            continue
        good = "flagged" if kind == "data" else "right"
        out.append({"kind": kind, "events": len(mine), "expected": len(expected),
                    "right": sum(r[col["outcome"]] == good for r in expected),
                    "wrong": sum(bool(r[col["wrong"]]) for r in mine),
                    "small": len(small), "small_credited": sum(bool(r[col["credited"]]) for r in small),
                    "credited": sum(bool(r[col["credited"]]) for r in mine)})
    return out


def _planted_pairs(rows: list[list[str]], col: dict[str, int]) -> list[dict]:
    """Overlap events by the pair of causes planted: how many named both, one or neither, and how often each of the two
    causes was the one named. Kinds and counts only."""
    if "planted" not in col or "named" not in col:
        return []
    pairs: dict[str, dict] = {}
    for r in rows:
        causes = sorted(r[col["planted"]].split("+"), key=lambda d: DRIVER_KINDS.index(d) if d in DRIVER_KINDS else 9)
        p = pairs.setdefault("+".join(causes), {"pair": "+".join(causes), "events": 0, "both": 0, "one": 0, "none": 0, "named": {c: 0 for c in causes}})
        p["events"] += 1
        p[r[col["outcome"]]] = p.get(r[col["outcome"]], 0) + 1
        for cause in filter(None, r[col["named"]].split("+")):
            if cause in p["named"]:
                p["named"][cause] += 1
    return list(pairs.values())


def planted_block(stores: list[Path], experiment: str = PLANTED_EXPERIMENT) -> list[dict]:
    """The newest full planted-events run of each system (core-012), as counts by kind. A partial run and a run with a
    run error are left out: neither is a result. The control run (the same questions on the untouched release) keeps its
    own row, and so does each planted set (`set`: the run's `planted_set` tag, the first set when a run has none; a later
    set's system name ends in its set). The run totals `right` and `expected` are single-cause driver events only; overlap
    events stay in their own `overlap` kind row. Nothing here names an event."""
    found: dict[str, dict] = {}
    for store in stores:
        uri = f"sqlite:///{Path(store).resolve().as_posix()}"
        client = MlflowClient(tracking_uri=uri)
        exp = client.get_experiment_by_name(experiment)
        if exp is None:
            continue
        for r in client.search_runs([exp.experiment_id], "attributes.status = 'FINISHED'", order_by=["attributes.start_time DESC"], max_results=200):
            t, m, p = r.data.tags, r.data.metrics, r.data.params
            system = t.get("system", "?")
            if t.get("partial") == "true" or m.get("run_errors/mean", 0) or system in found:
                continue
            mlflow.set_tracking_uri(uri)
            text = Path(mlflow.artifacts.download_artifacts(run_id=r.info.run_id, artifact_path="planted_results.csv")).read_text(encoding="utf-8")
            kinds = _planted_kinds(text)
            drivers = [k for k in kinds if k["kind"] in DRIVER_KINDS]
            found[system] = {
                "run_id": r.info.run_id[:8], "started": datetime.fromtimestamp(r.info.start_time / 1000, timezone.utc).isoformat(timespec="minutes"),
                "system": system, "model": p.get("system", system).partition(":")[2] or None, "lane": "briefing",
                "set": t.get("planted_set", FIRST_PLANTED_SET),
                "control": t.get("control") == "true", "events": sum(k["events"] for k in kinds), "kinds": kinds,
                "right": sum(k["right"] for k in drivers), "expected": sum(k["expected"] for k in drivers),
                "credited": sum(k["credited"] for k in kinds),
            }
    return sorted(found.values(), key=lambda r: (r["set"], r["control"], r["system"]))


def add_planted(out: Path = OUT, stores: list[Path] | None = None, experiment: str = PLANTED_EXPERIMENT) -> list[dict]:
    """Set the `planted` block of an existing snapshot and leave every other key as it is: planted runs live in their own
    experiment, often in another checkout's store, so they are added without rebuilding the golden-set scores."""
    snap = json.loads(out.read_text(encoding="utf-8"))
    snap["planted"] = planted_block(stores or [DEFAULT_STORE], experiment)
    out.write_text(json.dumps(snap, indent=1) + "\n", encoding="utf-8")
    return snap["planted"]


if __name__ == "__main__":
    import sys

    args = sys.argv[1:]
    given = None
    if "--insights" in args:  # an insights.json from `python -m eval insights`, instead of reading the local store
        i = args.index("--insights")
        given = json.loads(Path(args[i + 1]).read_text(encoding="utf-8"))
        del args[i:i + 2]
    target = Path(args[0]) if args else OUT
    s = export(target, insights=given)
    print(f"Wrote {target} ({len(s['runs'])} runs, {len(s['latest'])} system/lane pairs, "
          f"{len(s.get('cases', {}).get('systems', []))} per-case tables)")
