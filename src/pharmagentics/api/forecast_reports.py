"""Forecast reports (fcst-002). A report starts from a finished question run. Its contents are that run's pins: the
investigation itself, always, and the follow-ups the analyst pinned on the run page (more runs may be added). The
report is drafted from all pinned content and redrafted when the pins change; the model revises it on instruction
(code checks every version, and every pinned item must appear); the Brand Manager reviews a submitted version.

Stored as JSON documents under forecast_reports/ on the app's store, like the runs. Each version keeps a copy of
the findings it used, so an old version always renders the same. The working thread (runs, follow-ups) is never
part of what a leader sees; only the submitted report is (the Briefing lane's ADR 0002 makes the same split).
"""
from __future__ import annotations

import json
import logging
import re
import threading
import uuid

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from pharmagentics.tools.brands import FORECAST_BRANDS, PRODUCTS

from . import brand_access, forecast_review, forecast_store, rbac, store
from .store import _dump, backend, now

log = logging.getLogger("pharmagentics.forecast.reports")
router = APIRouter(prefix="/reports")
_LOCK = threading.RLock()
ID = re.compile(r"^r-[0-9a-f]{12}$")
EDITABLE = {forecast_store.NOT_SUBMITTED, forecast_store.RETURNED}


class NewReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str
    title: str | None = Field(default=None, max_length=120)


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    instruction: str | None = Field(default=None, max_length=500)


class Submit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipients: list[str] | None = Field(default=None, max_length=2)  # personas (BM, FM); none: the suggestion


class Flag(BaseModel):
    """One number a reviewer marks as wrong: its place in the version (from the view's `numbers`) and why."""
    model_config = ConfigDict(extra="forbid")
    key: str = Field(max_length=80, pattern=r"^[A-Za-z0-9 _:]+$")
    value: str = Field(max_length=40)
    note: str | None = Field(default=None, max_length=300)


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str = Field(pattern="^(approved|rejected|returned)$")
    note: str | None = Field(default=None, max_length=500)
    flags: list[Flag] = Field(default_factory=list, max_length=20)


# ---- store ------------------------------------------------------------------------------------------------------

def _key(rid: str) -> str:
    if not ID.match(rid):
        raise KeyError(rid)
    return f"forecast_reports/{rid}.json"


LOST_DRAFT = "Drafting stopped before it finished (the server restarted). Draft it again."


def _live_key(rid: str) -> str:
    return f"report/{rid}"


def get(rid: str) -> dict | None:
    """A report, with a draft lost to a restart marked as failed (and saved so), so the report is editable again."""
    try:
        text = backend().read(_key(rid))
    except KeyError:
        return None
    r = json.loads(text) if text else None
    if r and r["job"].get("status") == "drafting" and forecast_store.lost(_live_key(rid), r["job"].get("started_at")):
        with _LOCK:
            r = json.loads(backend().read(_key(rid)) or "null") or r
            if r["job"].get("status") == "drafting":
                r["job"] = {"status": "failed", "message": LOST_DRAFT}
                put(r)
    return r


def put(record: dict) -> dict:
    backend().write(_key(record["id"]), _dump(record))
    return record


def all_reports() -> list[dict]:
    out = []
    for key in backend().keys("forecast_reports/"):
        text = backend().read(key)
        if text:
            out.append(json.loads(text))
    return sorted(out, key=lambda r: r["created_at"], reverse=True)


# ---- helpers ----------------------------------------------------------------------------------------------------

def _engine():
    from .forecast import _agent

    _agent()
    from forecast_agent import report as engine

    return engine


def _model(r: dict) -> str | None:
    """The model a report is drafted and revised with: the engine of the question it starts from (Scripted: none)."""
    from .forecast import engine_model, run_engine

    run = forecast_store.get(r["runs"][0]) if r.get("runs") else None
    return engine_model(run_engine(run) if run else "scripted")[1]


def _record(rid: str, p) -> dict:
    """A report, if this account's grants cover the report's own brand; otherwise it does not exist (core-010)."""
    r = get(rid)
    if r is None or not brand_access.can_read(p, r):
        raise HTTPException(status_code=404, detail="No such report.")
    return r


def _editable(r: dict) -> None:
    if r["review_status"] not in EDITABLE:
        raise HTTPException(status_code=409, detail=f"A report that is {r['review_status']} cannot be changed.")
    if r["job"]["status"] == "drafting":
        raise HTTPException(status_code=409, detail="The report is being drafted; wait for it to finish.")


def _finding(fid: str, run_id: str, followup_id: str | None) -> dict:
    engine = _engine()
    run = forecast_store.get(run_id)
    if run is None or run.get("kind") != "question" or run.get("job_status") != "done":
        raise HTTPException(status_code=409, detail="Only a finished question run can be pinned.")
    report = run["result"]["report"]
    if report.get("out_of_scope"):
        raise HTTPException(status_code=409, detail="An out-of-scope answer has nothing to pin.")
    if not followup_id:
        return engine.finding_from_run(fid, run_id, report, trace=run["result"])
    f = next((x for x in run.get("followups", []) if x["id"] == followup_id), None)
    if f is None or f["status"] != "done":
        raise HTTPException(status_code=409, detail="Only a finished follow-up can be pinned.")
    if f["op"] == "rerun" and f.get("child_run_id"):
        child = forecast_store.get(f["child_run_id"])
        finding = engine.finding_from_run(fid, f["child_run_id"], child["result"]["report"],
                                          title=f"Rerun: {f['question']}" if not re.search(r"\d", f["question"]) else None,
                                          trace=child["result"])
        return {**finding, "kind": "rerun", "question": f["question"],
                "source": {"run_id": run_id, "followup_id": followup_id, "child_run_id": f["child_run_id"]}}
    if f["op"] == "weekly" and f.get("table"):
        return engine.finding_from_weekly(fid, run_id, f, report)
    if f["op"] == "explain":
        return engine.finding_from_explain(fid, run_id, f, report)
    if f["op"] == "drill" and f.get("splits"):
        return engine.finding_from_drill(fid, run_id, f, report)
    if f["op"] == "chart" and f.get("chart"):
        return engine.finding_from_chart(fid, run_id, f, report)
    raise HTTPException(status_code=409, detail="This follow-up has nothing to pin.")


def pins_of(run: dict) -> list[str]:
    """A run's pinned content: the investigation ("main") and the pinned follow-ups that are still done."""
    done = {f["id"] for f in run.get("followups", []) if f["status"] == "done"}
    return ["main"] + [p for p in run.get("pins", []) if p in done]


def collect(r: dict) -> tuple[list[dict], list[str]]:
    """The report's findings from its runs' current pins, with stable ids, and the pins' signature."""
    findings, keys = [], []
    for run_id in r["runs"]:
        run = forecast_store.get(run_id)
        if run is None or run.get("job_status") != "done":
            continue
        for key in pins_of(run):
            k = f"{run_id}|{key}"
            if k not in r["fids"]:
                r["fids"][k] = f"F{len(r['fids']) + 1}"
            try:
                findings.append(_finding(r["fids"][k], run_id, None if key == "main" else key))
                keys.append(k)
            except HTTPException:
                continue  # a pin with nothing to show (e.g. a help answer) is left out
    return findings, sorted(keys)


def _version(r: dict, template: str, author: str, by: str, instruction: str | None) -> None:
    engine = _engine()
    used = ({fid for fid, _ in engine.TOKEN.findall(template)} | set(engine.TABLE.findall(template))
            | {fid for fid, _ in engine.CHART.findall(template)} | set(engine.KPIS.findall(template))
            | {fid for fid, _ in engine.BLOCK.findall(template)})
    findings = {f["id"]: f for f in r["findings"] if f["id"] in used}
    r["versions"].append({"n": len(r["versions"]) + 1, "at": now(), "by": by, "author": author,
                          "instruction": instruction, "template": template, "findings": findings})
    r["current"] = len(r["versions"])
    r["stale"] = False


def _draft_job(rid: str, instruction: str | None, model: str | None, by: str) -> None:
    """Runs in a background thread: a new version from the model (checked), or the code draft."""
    with forecast_store.held(_live_key(rid)):
        _draft(rid, instruction, model, by)


def _draft(rid: str, instruction: str | None, model: str | None, by: str) -> None:
    """A report is about its own brand: the writer's prompt and every sentence code writes name it (core-010)."""
    engine = _engine()
    from forecast_agent import sql

    brand = brand_access.stored_brand(get(rid) or {})
    with sql.use_brand(brand if brand in FORECAST_BRANDS else FORECAST_BRANDS[0]):
        _draft_in_brand(engine, rid, instruction, model, by)


def _draft_in_brand(engine, rid: str, instruction: str | None, model: str | None, by: str) -> None:
    try:
        with _LOCK:
            r = get(rid)
            findings, signature = collect(r)
            put(r)
        current = (r["versions"][r["current"] - 1].get("prose") if r["current"] else None) or None
        if current and instruction is None and signature != r.get("signature"):
            instruction = ("The pinned findings changed. Update the prose to fit them; keep everything else as it is.")
        prose, refused = None, []
        if not findings:
            text, problems = None, ["nothing is pinned"]
        elif model:
            text, prose, refused = engine.model_draft(findings, model, instruction, current, r["title"])
            problems = engine.check(text, {f["id"]: f for f in findings})
            if problems:  # code's layout and prose are the safe floor
                prose = engine.code_prose(findings)
                text, refused = engine.layout(findings, prose, r["title"]), refused + problems
        else:
            prose = engine.code_prose(findings)
            text, problems = engine.layout(findings, prose, r["title"]), []
        with _LOCK:
            r = get(rid)
            r["findings"] = findings
            if text:
                _version(r, text, "model" if model and not problems else "code", by, instruction)
                r["versions"][-1]["prose"] = prose
                r["signature"] = signature
                r["job"] = {"status": "idle", "message": ("Some paragraphs kept code's wording: " + "; ".join(refused[:3]) + ".")
                            if refused else None}
            else:
                r["job"] = {"status": "failed", "message": "The change was not applied: " + "; ".join(problems[:4]) + "."}
            r["history"].append({"at": now(), "by": by, "action": "draft" if text else "draft_refused",
                                 "note": instruction})
            put(r)
    except Exception as exc:  # noqa: BLE001 - recorded on the report
        log.exception("forecast report draft failed")
        with _LOCK:
            r = get(rid)
            if r:
                r["job"] = {"status": "failed", "message": f"Drafting failed ({type(exc).__name__})."}
                put(r)


def _start_draft(r: dict, instruction: str | None, by: str) -> None:
    model = _model(r)
    if instruction and not model:
        raise HTTPException(status_code=409, detail="Revising by request needs the Agent engine; this report comes from a Scripted question.")
    r["job"] = {"status": "drafting", "message": None, "started_at": now(),
                "step": "The model is writing the prose for each section" if model else "Code is assembling the report"}
    put(r)
    forecast_store.hold(_live_key(r["id"]))
    threading.Thread(target=_draft_job, args=(r["id"], instruction, model, by), daemon=True,
                     name=f"forecast-report-{r['id']}").start()


def suggestion(r: dict) -> dict:
    """Who the report should go to, from the investigations it is built on (forecast_review.suggest)."""
    reports = [((forecast_store.get(x) or {}).get("result") or {}).get("report") or {} for x in r["runs"]]
    return forecast_review.suggest(reports)


def numbered(current: dict, analyst: bool) -> tuple[str, list[dict], dict, dict]:
    """A version's title, sections, passages and figure boxes, with every placed number (`numbers`: start, end, value
    and `key`, its place in this version, which a reviewer's flag names). The analyst's numbers also carry the finding
    and evidence item they came from; a leader's carry no evidence."""
    engine = _engine()
    template, findings = current["template"], current["findings"]

    def place(n: dict, key: str, fid: str, eid: str | None) -> dict:
        out = {"start": n["start"], "end": n["end"], "value": n["value"], "key": key}
        return {**out, "finding": fid, "evidence_id": eid} if analyst and eid else out

    title, secs = engine.cited_sections(template, findings)
    for i, sec in enumerate(secs):
        placed = []
        for n in sec["numbers"]:
            fid, fact = n["ref"].split(":")
            eid = (((findings.get(fid) or {}).get("trace") or {}).get("facts") or {}).get(fact)
            placed.append(place(n, f"s{i}:{n['start']}", fid, eid))
        sec["numbers"] = placed
    blocks = engine.blocks_used(template, findings)
    for ref, b in blocks.items():
        fid, bid = ref.split(" ")
        nums = (((findings.get(fid) or {}).get("trace") or {}).get("blocks") or {}).get(bid) or []
        b["numbers"] = [place(n, f"{fid} {bid}:{n['start']}", fid, n["evidence_id"]) for n in nums
                        if b["text"][n["start"]:n["end"]] == n["value"]]
    kpis = engine.kpis_used(template, findings)
    if analyst:
        for fid, k in kpis.items():
            facts = ((findings.get(fid) or {}).get("trace") or {}).get("facts") or {}
            k["evidence"] = {box: facts[box] for box in ("forecast", "actual", "miss") if box in facts}
    return title, secs, blocks, kpis


def _flag_keys(current: dict) -> dict[str, str]:
    """Every number a reviewer may flag in a version: its key and its value."""
    _, secs, blocks, _ = numbered(current, False)
    return {n["key"]: n["value"] for x in secs + list(blocks.values()) for n in x["numbers"]}


def view(r: dict, analyst: bool, role: rbac.Role | None = None) -> dict:
    """The analyst sees the contents (pinned items), versions and history; a leader sees the current version only."""
    engine = _engine()
    if analyst:
        findings, signature = collect(r)
        r["findings"], r["stale"] = findings, bool(r["current"]) and signature != r.get("signature")
    current = r["versions"][r["current"] - 1] if r["current"] else None
    title, secs, blocks, kpis = numbered(current, analyst) if current else (r["title"], [], {}, {})
    out = {"id": r["id"], "title": title, "review_status": r["review_status"], "review_note": r["review_note"],
           "reviewed_at": r["reviewed_at"], "submitted_at": r["submitted_at"], "version": r["current"],
           "sections": secs, "author": current["author"] if current else None,
           "charts": engine.charts_used(current["template"], current["findings"]) if current else {},
           "kpis": kpis, "blocks": blocks,
           "sources": [{"id": f["id"], "scope": f["scope"]} for f in (current["findings"].values() if current else [])],
           **forecast_review.view(r, role)}
    if not analyst:
        return out
    # Each pinned finding's evidence, for the drawer a number opens (analyst only; ids are per finding)
    out["traces"] = {fid: {k: f["trace"][k] for k in ("evidence", "data_version")}
                     for fid, f in (current["findings"].items() if current else []) if f.get("trace")}
    return {**out, "job": r["job"], "stale": r["stale"], "created_at": r["created_at"], "history": r["history"],
            "suggested": suggestion(r), "model": _model(r), "runs": [{"run_id": x, "question": ((forecast_store.get(x) or {}).get("request") or {}).get("question")}
                                        for x in r["runs"]],
            "findings": [{k: f[k] for k in ("id", "kind", "title", "scope", "question", "source")} for f in r["findings"]],
            "versions": [{k: v[k] for k in ("n", "at", "author", "instruction")} for v in r["versions"]]}


def _who(p: rbac.Principal, role: rbac.Role) -> dict:
    return {"user": rbac.pseudonym(p.sub), "role": role.name, "persona": role.persona, **p.tag()}


# ---- routes -----------------------------------------------------------------------------------------------------

def routes(Forecast) -> None:
    @router.post("")
    def create(payload: NewReport, response: Response, who=Forecast) -> dict:
        """A report from a finished question run: its pins are the contents. A run has one open report."""
        response.headers["Cache-Control"] = "no-store"
        p, role = who
        rbac.allow(role, "run")
        by = rbac.pseudonym(p.sub)
        with _LOCK:
            run = forecast_store.get(payload.run_id)
            if run is not None and not brand_access.can_read(p, run):
                raise HTTPException(status_code=404, detail="No such Forecast run.")
            if run is None or run.get("kind") != "question" or run.get("job_status") != "done":
                raise HTTPException(status_code=409, detail="A report starts from a finished question run.")
            if run["result"]["report"].get("abstained"):  # nothing was attributed (UAT review 2026-11-27, C-7)
                raise HTTPException(status_code=409, detail="This answer attributes nothing, so there is no report to "
                                    "write. Ask about weeks whose actuals are settled, then create the report.")
            existing = get(run["report_id"]) if run.get("report_id") else None
            if existing and existing["review_status"] in EDITABLE:
                return view(existing, True)
            scope = (run["result"]["report"].get("scope") or {})
            brand = brand_access.stored_brand(run)  # a report belongs to the brand of the run it starts from
            title = payload.title or (f"{PRODUCTS[brand]} forecast performance: {scope.get('territory_name', 'National')}, {scope.get('period', '')}"
                                      if scope.get("period") else f"{PRODUCTS[brand]} forecast performance")[:120]
            r = {"id": "r-" + uuid.uuid4().hex[:12], "brand_id": brand, "title": title.strip(), "created_at": now(), "created_by": by,
                 "runs": [payload.run_id], "fids": {}, "findings": [], "signature": None, "versions": [], "current": None,
                 "stale": False, "job": {"status": "idle", "message": None}, "review_status": forecast_store.NOT_SUBMITTED,
                 "submitted_by": None, "submitted_at": None, "reviewed_by": None, "reviewed_at": None, "review_note": None,
                 "history": [{"at": now(), "by": by, "action": "created", "note": None}]}
            put(r)
            forecast_store.update(payload.run_id, report_id=r["id"])
            _start_draft(r, None, by)
        store.record_event("forecast_report_created", **_who(p, role), report_id=r["id"])
        return view(get(r["id"]), True)

    @router.post("/{rid}/runs")
    def add_run(rid: str, payload: Source, response: Response, who=Forecast) -> dict:
        """Add another run's pinned content to the report."""
        response.headers["Cache-Control"] = "no-store"
        _p, role = who
        rbac.allow(role, "run")
        with _LOCK:
            r = _record(rid, who[0])
            _editable(r)
            run = forecast_store.get(payload.run_id)
            if run is not None and not brand_access.can_read(who[0], run):
                raise HTTPException(status_code=404, detail="No such Forecast run.")
            if run is None or run.get("kind") != "question" or run.get("job_status") != "done":
                raise HTTPException(status_code=409, detail="Only a finished question run can be added.")
            if brand_access.stored_brand(run) != brand_access.stored_brand(r):
                raise HTTPException(status_code=409, detail="A report covers one brand; this run is about another.")
            if payload.run_id not in r["runs"]:
                r["runs"].append(payload.run_id)
            put(r)
        return view(r, True)

    @router.delete("/{rid}/runs/{run_id}")
    def remove_run(rid: str, run_id: str, response: Response, who=Forecast) -> dict:
        response.headers["Cache-Control"] = "no-store"
        _p, role = who
        rbac.allow(role, "run")
        with _LOCK:
            r = _record(rid, who[0])
            _editable(r)
            if run_id == r["runs"][0]:
                raise HTTPException(status_code=409, detail="The run the report started from stays in it.")
            r["runs"] = [x for x in r["runs"] if x != run_id]
            put(r)
        return view(r, True)

    @router.get("")
    def list_reports(response: Response, who=Forecast) -> dict:
        response.headers["Cache-Control"] = "no-store"
        p, role = who
        rbac.allow(role, "read")
        # A leader lists only what was sent to them (forecast_review); the analyst lists every report.
        rows = [r for r in all_reports() if forecast_review.addressed_to(role, r) and brand_access.can_read(p, r)]
        return {"reports": [{"id": r["id"], "title": view(r, False)["title"], "review_status": r["review_status"],
                             "created_at": r["created_at"], "reviewed_at": r.get("reviewed_at"), "findings": len(r["findings"]),
                             "version": r["current"], **forecast_review.view(r, role)}
                            for r in rows]}

    @router.get("/{rid}")
    def open_report(rid: str, response: Response, view_as: str | None = None, who=Forecast) -> dict:
        response.headers["Cache-Control"] = "no-store"
        _p, role = who
        rbac.allow(role, "read")
        r = _record(rid, who[0])
        analyst = "run" in role.actions and view_as != "leadership"
        if not forecast_review.addressed_to(role, r):  # a leader opens only what was sent to them
            raise HTTPException(status_code=404, detail="No such report.")
        return view(r, analyst, role)

    @router.post("/{rid}/draft")
    def draft(rid: str, payload: Draft, response: Response, who=Forecast) -> dict:
        response.headers["Cache-Control"] = "no-store"
        p, role = who
        rbac.allow(role, "run")
        with _LOCK:
            r = _record(rid, who[0])
            _editable(r)
            instruction = " ".join((payload.instruction or "").split()) or None
            _start_draft(r, instruction, rbac.pseudonym(p.sub))
        return view(get(rid), True)

    @router.post("/{rid}/versions/{n}/restore")
    def restore(rid: str, n: int, response: Response, who=Forecast) -> dict:
        response.headers["Cache-Control"] = "no-store"
        p, role = who
        rbac.allow(role, "run")
        with _LOCK:
            r = _record(rid, who[0])
            _editable(r)
            if not 1 <= n <= len(r["versions"]):
                raise HTTPException(status_code=404, detail="No such version.")
            old = r["versions"][n - 1]
            r["versions"].append({**old, "n": len(r["versions"]) + 1, "at": now(), "by": rbac.pseudonym(p.sub),
                                  "author": old["author"], "instruction": "restored an earlier version"})
            r["current"] = len(r["versions"])
            put(r)
        return view(r, True)

    @router.post("/{rid}/submit")
    def submit(rid: str, response: Response, payload: Submit | None = None, who=Forecast) -> dict:
        """The analyst sends the report to the Brand Manager, the Forecasting Manager, or both (FR-024)."""
        response.headers["Cache-Control"] = "no-store"
        p, role = who
        rbac.allow(role, "run")
        with _LOCK:
            r = _record(rid, who[0])
            _editable(r)
            findings, signature = collect(r)
            if not r["current"] or signature != r.get("signature"):
                raise HTTPException(status_code=409, detail="The pinned content changed; let the report update before submitting.")
            to = forecast_review.chosen(payload.recipients if payload else None, suggestion(r)["recipients"])
            by = rbac.pseudonym(p.sub)
            forecast_review.start(r, to, by)
            names = " and ".join(forecast_review.REVIEWERS[x] for x in to)
            r["history"].append({"at": now(), "by": by, "action": "submitted", "note": f"version {r['current']}, to the {names}"})
            put(r)
        store.record_event("forecast_report_submitted", **_who(p, role), report_id=rid, recipients=to)
        return view(r, True)

    @router.post("/{rid}/review")
    def review(rid: str, decision: Review, response: Response, who=Forecast) -> dict:
        response.headers["Cache-Control"] = "no-store"
        p, role = who
        rbac.allow(role, "review")
        note = (decision.note or "").strip() or None
        if decision.decision in ("rejected", "returned") and not note:
            raise HTTPException(status_code=422, detail="A rejection or a return needs a note.")
        if decision.flags and decision.decision == "approved":
            raise HTTPException(status_code=422, detail="Flagged numbers go with a return or a rejection, not an approval.")
        with _LOCK:
            r = _record(rid, who[0])
            if not forecast_review.addressed_to(role, r):
                raise HTTPException(status_code=404, detail="No such report.")
            flags = None
            if decision.flags:
                known = _flag_keys(r["versions"][r["current"] - 1]) if r.get("current") else {}
                if any(known.get(f.key) != f.value for f in decision.flags) or len({f.key for f in decision.flags}) < len(decision.flags):
                    raise HTTPException(status_code=422, detail="A flagged number is not in this version of the report.")
                flags = [{"key": f.key, "value": f.value, "note": (f.note or "").strip() or None} for f in decision.flags]
            by = rbac.pseudonym(p.sub)
            forecast_review.decide(r, role, decision.decision, note, by, flags=flags)
            r["history"].append({"at": now(), "by": by, "role": role.label, "action": decision.decision, "note": note})
            put(r)
        store.record_event("forecast_report_reviewed", **_who(p, role), report_id=rid, decision=decision.decision,
                           outcome=r["review_status"], flags=len(decision.flags))
        return view(r, False, role)
