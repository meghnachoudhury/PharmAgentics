"""python -m eval {import-stories, check, run, rescore, delta, gate, planted, heldout-status, candidates, insights, export-telemetry, import-uat, ui}"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m eval", description="PharmAgentics golden-set evaluation.")
    sub = p.add_subparsers(dest="cmd", required=True)

    imp = sub.add_parser("import-stories", help="draft missing case files from the user stories (docs/planning/user-stories.md; "
                                               "--brand BXC reads docs/planning/user-stories-lipidara.md)")
    imp.add_argument("--force", action="store_true", help="overwrite existing case files (loses hand edits)")
    imp.add_argument("--brand", default="BXA", choices=["BXA", "BXC"],
                     help="BXC drafts the Lipidara cases (brand: BXC, story BXC-P1-Q1, ids continuing after the highest C-NNN); default BXA")

    chk = sub.add_parser("check", help="validate the golden set and recompute every fact from the data")
    chk.add_argument("--heldout", action="store_true",
                     help="check the held-out cases in the store instead; prints counts only, never a case or a value")

    run = sub.add_parser("run", help="score a system on the golden set and log it to MLflow")
    run.add_argument("--system", required=True, choices=["reference", "naive_llm", "briefing_scripted", "forecast_scripted",
                                                          "briefing_lowcode", "briefing_agent", "forecast_rules", "forecast_agent",
                                                          "forecast_investigator", "forecast_advised_all",
                                                          "forecast_advised_model"])
    run.add_argument("--lane", default="all", choices=["all", "briefing", "forecast"])
    run.add_argument("--reruns", type=int, default=1)
    run.add_argument("--stories", help="comma-separated story IDs, e.g. P1-Q2,CA-Q1 (BXC-P1-Q2 for Lipidara, with --brand BXC)")
    run.add_argument("--brand", default="BXA", choices=["BXA", "BXC", "all"],
                     help="which brand's cases to run (default BXA, so a run is what it was before Lipidara). A system that does "
                          "not support a brand skips those cases: recorded, never run, never scored. A BXC or mixed run is logged "
                          "as system@BXC / system@BXA+BXC; a mixed run adds per-brand pooled metrics (suffix _bxa, _bxc)")
    run.add_argument("--heldout", action="store_true",
                     help="run the held-out cases from the store (core-006 FR-008) as the row <system>@heldout. The opening is logged "
                          "first; the console shows run-level metrics and pass or fail per case id only. Without this flag the "
                          "store is never read")
    run.add_argument("--judge", nargs="?", const="default", default=None,
                     help="add LLM judges; optional model URI (default ollama:/gemma3:4b)")
    run.add_argument("--model", help="model for agent systems: ollama:<model> or gemini:<model> "
                                     "(default PHARMAGENTICS_AGENT_MODEL, else the local default)")

    gate = sub.add_parser("gate", help="fail if a candidate run regresses on gated checks")
    gate.add_argument("candidate")
    gate.add_argument("baseline")

    resc = sub.add_parser("rescore", help="score a stored run's answers again with the current golden set and scorers; calls no system")
    resc.add_argument("run", help="run ID (the parent run; a rerun's ID reads its parent)")
    resc.add_argument("--heldout", action="store_true", help="the run is a held-out run: read the held-out cases (logs an opening); "
                                                              "required for one, refused for a dev run")

    dl = sub.add_parser("delta", help="agent minus scripted on the checks a model can move, from two stored runs (core-011 FR-024)")
    dl.add_argument("agent", help="the agent run ID")
    dl.add_argument("scripted", help="the scripted run ID to compare with (same cases and brand)")
    dl.add_argument("--no-log", action="store_true", help="print only; do not log the delta on the agent run")
    dl.add_argument("--heldout", action="store_true", help="both runs are held-out runs (logs an opening); never mixed with a dev run")

    pl = sub.add_parser("planted", help="ask a Briefing engine the planted events' questions on each event's variant database (core-012)")
    pl.add_argument("--system", required=True, choices=["briefing_scripted", "briefing_agent", "briefing_lowcode"])
    pl.add_argument("--brand", default="all", choices=["all", "BXA", "BXC"], help="one brand's events (default all)")
    pl.add_argument("--kinds", help="comma-separated kinds: promotion,supply,access,competitor,data,null,trap,overlap (default all)")
    pl.add_argument("--set", dest="planted_set", help="the planted set to ask (default the first set); another set is its own row <system>@planted-<set>")
    pl.add_argument("--limit", type=int, help="the first N events by id (a partial run is its own row, never the full one)")
    pl.add_argument("--model", help="model for the agent system, e.g. anthropic:claude-haiku-5-5")
    pl.add_argument("--control", action="store_true", help="ask the same questions on the untouched release (nothing planted): the base rate of coincidental credits")

    sub.add_parser("heldout-status", help="print the held-out openings log and, per opening, whether code changed since (core-006 FR-008)")

    cand = sub.add_parser("candidates", help="draft golden-set candidates from UAT votes on answers (core-008)")
    cand.add_argument("--state-dir", type=Path, help="downloaded state folder (default: local/feedback-export, else local/state)")
    cand.add_argument("--force", action="store_true", help="overwrite existing drafts (loses hand edits)")

    imp2 = sub.add_parser("improve", help="propose lessons and cases from votes and saved threads (core-008 FR-019)")
    imp2.add_argument("--state-dir", type=Path, help="state folder to read and write (default: local/feedback-export, else local/state)")
    imp2.add_argument("--baseline", help="agent run to gate the candidate lessons against; without it no lesson is confident")
    imp2.add_argument("--model", help="drafting and reviewing model (default anthropic:claude-haiku-5-5)")
    prom = sub.add_parser("promote", help="write approved lessons and cases (core-008 FR-021); prints the git steps")
    prom.add_argument("--state-dir", type=Path, help="state folder holding review/proposals (default as for improve)")

    ins = sub.add_parser("insights", help="read the MLflow store(s) read-only: stuck, fallen, engine, spread (core-011 FR-008)")
    ins.add_argument("--store", action="append", type=Path, help="MLflow sqlite store (repeatable; default eval/mlflow/mlflow.db)")
    ins.add_argument("--system", help="only this system, e.g. briefing_scripted or briefing_agent")
    ins.add_argument("--last", type=int, default=5, help="runs per system to list (default 5)")
    ins.add_argument("--out", type=Path, help="output folder (default eval/mlflow/insights)")

    exp = sub.add_parser("export-telemetry", help="write the golden-set scores the hosted app shows (src/pharmagentics/api/telemetry.json)")
    exp.add_argument("--store", action="append", type=Path, help="MLflow sqlite store to read (repeatable; default eval/mlflow/mlflow.db)")
    exp.add_argument("--include-heldout", action="store_true",
                     help="also export held-out runs (run-level scores only). By default a held-out run is left out of the hosted app")
    exp.add_argument("--add-planted", action="store_true",
                     help="only set the planted-events block (counts by kind, core-012) of the existing snapshot, from the given stores; every other score is left as it is")
    uat = sub.add_parser("import-uat", help="log the hosted app's live use to MLflow (experiment pharmagentics-uat)")
    uat.add_argument("--state-dir", type=Path, help="downloaded state folder (default: local/uat-export)")

    drv = sub.add_parser("drivers", help="Forecast driver recovery on the draft probes, with a confusion matrix (fcst-001)")
    drv.add_argument("--system", required=True, choices=["forecast_rules", "forecast_investigator"])
    drv.add_argument("--model", help="model for forecast_investigator, e.g. ollama:qwen3:4b-instruct-2507-q4_K_M")

    sco = sub.add_parser("scopes", help="Forecast question reading on draft paraphrases: rules or a model (fcst-002)")
    sco.add_argument("--reader", required=True, choices=["rules", "model"])
    sco.add_argument("--model", help="model for --reader model, e.g. ollama:qwen3:4b-instruct-2507-q4_K_M")

    ui = sub.add_parser("ui", help="open the MLflow dashboard on eval/mlflow")
    ui.add_argument("--port", default="5000")

    args = p.parse_args(argv)

    if args.cmd == "import-stories":
        from .harness import importer
        written = importer.run(force=args.force, brand=args.brand)
        print(f"wrote {len(written)} case file(s): {', '.join(written) or 'none (all exist)'}")
        return 0

    if args.cmd == "check" and args.heldout:
        from .harness import heldout
        return heldout.check()

    if args.cmd == "planted":
        from .harness import planted
        kinds = [k.strip() for k in args.kinds.split(",")] if args.kinds else None
        planted.run(args.system, brand=args.brand, kinds=kinds, limit=args.limit, model=args.model, control=args.control,
                    planted_set=args.planted_set)
        return 0

    if args.cmd == "heldout-status":
        from .harness import heldout
        return heldout.status()

    if args.cmd == "check":
        from .harness.cases import load_cases
        from .harness.integrity import check_facts, id_problems
        cases = load_cases(brand="all")  # every brand: the check recomputes the Lipidara facts too
        problems = id_problems(cases)
        results = check_facts(cases)
        bad = [r for r in results if not r.ok]
        lanes = {lane: sum(c.lane == lane for c in cases) for lane in ("briefing", "forecast")}
        lipidara = sum(c.brand == "BXC" for c in cases)
        print(f"cases: {lanes['briefing']} briefing, {lanes['forecast']} forecast"
              + (f" ({lipidara} of them Lipidara, BXC)" if lipidara else "") + "; "
              f"draft {sum(c.status == 'draft' for c in cases)}, frozen {sum(c.status == 'frozen' for c in cases)}")
        print(f"facts: {len(results) - len(bad)} of {len(results)} recompute; "
              f"{sum(not c.facts for c in cases)} cases have no facts yet")
        from .harness.cases import fact_territory
        lost = [f"{c.id}:{f.id}" for c in cases for f in c.facts
                if f.role == "must" and isinstance(f.value, (int, float)) and fact_territory(f)[0] is None]
        if lost:  # core-011 FR-022: not anchored to a territory until the fact gets `territory:` in its case file
            print(f"must facts with no known territory (not checked for place): {len(lost)}: {', '.join(lost)}")
        for r in bad:
            print(f"  MISMATCH {r.case} {r.fact}: golden {r.expected!r}, data {r.actual!r}")
        for msg in problems:
            print(f"  {msg}")
        return 1 if bad or problems else 0

    if args.cmd == "run":
        from .harness.paths import DEFAULT_JUDGE
        from .harness.run import run_suite
        judge = DEFAULT_JUDGE if args.judge == "default" else args.judge
        stories = [s.strip() for s in args.stories.split(",")] if args.stories else None
        run_suite(args.system, args.lane, args.reruns, judge, stories, model=args.model, brand=args.brand, heldout=args.heldout)
        return 0

    if args.cmd == "improve":
        from .harness import improve
        made = improve.run(args.state_dir, baseline=args.baseline, model=args.model)
        for p in made:
            print(f"{p['id']} {p['kind']:<6} {'confident' if p['confident'] else 'flagged':<9} {p['source']}"
                  + (f"  ({'; '.join(p['reasons'])})" if p["reasons"] else ""))
        print(f"{len(made)} new proposal(s); review them on the Evaluation page (tester admin).")
        return 0

    if args.cmd == "promote":
        from .harness import promote
        out = promote.run(args.state_dir)
        print(f"lessons promoted: {len(out['lessons'])}; cases drafted: {len(out['cases'])}; skipped: {len(out['skipped'])}")
        for line in out.get("git", []):
            print("  " + line)
        return 0

    if args.cmd == "gate":
        from .harness.run import gate as run_gate
        return run_gate(args.candidate, args.baseline)

    if args.cmd == "rescore":
        from .harness.rescore import rescore
        rescore(args.run, heldout=args.heldout)
        return 0

    if args.cmd == "delta":
        from .harness.delta import delta
        delta(args.agent, args.scripted, log=not args.no_log, heldout=args.heldout)
        return 0

    if args.cmd == "candidates":
        from .harness import candidates
        written, kept, state_dir = candidates.run(args.state_dir, force=args.force)
        if state_dir is None:
            print("No votes found. Download them first: uv run python deploy/gcp.py feedback --project pharmagentics "
                  "--account <you>, or pass --state-dir.")
            return 1
        print(f"read votes from {state_dir}")
        print(f"wrote {len(written)} draft(s), kept {len(kept)} existing draft(s) in {candidates.CANDIDATES_DIR}")
        for path in written:
            print(f"  {path.relative_to(candidates.EVAL_DIR)}")
        print("A draft is not a case: review it, write its facts, give it an ID and move it into eval/golden/<lane>/.")
        return 0

    if args.cmd == "insights":
        from .harness.insights import run as insights_run
        try:
            insights_run(args.store, system=args.system, last=args.last, out=args.out)
        except FileNotFoundError as err:
            print(err)
            return 1
        return 0

    if args.cmd == "export-telemetry":
        from .harness import telemetry_export
        if args.add_planted:
            runs = telemetry_export.add_planted(stores=args.store)
            print(f"wrote the planted block of {telemetry_export.OUT} ({len(runs)} run(s): {', '.join(r['system'] for r in runs) or 'none'})")
            return 0
        snap = telemetry_export.export(stores=args.store, include_heldout=args.include_heldout)
        print(f"wrote {telemetry_export.OUT} ({len(snap['runs'])} runs, {len(snap['latest'])} system/lane pairs"
              + ("" if args.include_heldout else "; held-out runs left out") + ")")
        return 0

    if args.cmd == "import-uat":
        from .harness import uat_import
        run_id = uat_import.run(args.state_dir or uat_import.DEFAULT_DIR)
        if run_id is None:
            print("No downloaded state. Fetch it first: uv run python deploy/gcp.py uat --project pharmagentics "
                  "--account <you>, or pass --state-dir.")
            return 1
        print(f"logged run {run_id} to experiment {uat_import.EXPERIMENT}")
        return 0

    if args.cmd == "drivers":
        from .harness.drivers import run as drivers_run
        from pharmagentics.llm import model_spec

        from pharmagentics.llm import DEFAULT_AGENT_MODEL
        drivers_run(args.system, model_spec(args.model or DEFAULT_AGENT_MODEL) if args.system == "forecast_investigator" else None)
        return 0
    if args.cmd == "scopes":
        from .harness.scopes import run as scopes_run
        from pharmagentics.llm import model_spec

        from pharmagentics.llm import DEFAULT_AGENT_MODEL
        scopes_run(args.reader, model_spec(args.model or DEFAULT_AGENT_MODEL) if args.reader == "model" else None)
        return 0
    if args.cmd == "ui":
        from .harness.paths import MLFLOW_DIR, tracking_uri
        MLFLOW_DIR.mkdir(parents=True, exist_ok=True)
        print(f"MLflow dashboard: http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
        return subprocess.call([sys.executable, "-m", "mlflow", "ui", "--backend-store-uri", tracking_uri(),
                                "--port", args.port])
    return 2


if __name__ == "__main__":
    sys.exit(main())
